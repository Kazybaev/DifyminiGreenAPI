from __future__ import annotations

import json
import logging

import httpx


class DifyClient:
    CHAT_APP_MODES = {"chat", "advanced-chat", "agent-chat"}
    COMPLETION_APP_MODES = {"completion"}
    WORKFLOW_APP_MODES = {"workflow"}

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout_seconds: int,
        app_mode: str,
        text_input_key: str,
        workflow_output_key: str,
        include_metadata_inputs: bool,
        default_inputs: dict,
        logger: logging.Logger,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.app_mode = app_mode
        self.text_input_key = text_input_key
        self.workflow_output_key = workflow_output_key
        self.include_metadata_inputs = include_metadata_inputs
        self.default_inputs = default_inputs
        self.logger = logger
        self._detected_app_mode: str | None = None
        self._input_variables: list[str] = []
        self._metadata_loaded = False

    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def _request(
        self,
        *,
        method: str,
        path: str,
        json_payload: dict | None = None,
    ) -> httpx.Response:
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            return await client.request(
                method,
                f"{self.base_url}{path}",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=json_payload,
            )

    async def _load_app_metadata(self) -> None:
        if self._metadata_loaded or not self.is_configured():
            return

        info_response = await self._request(method="GET", path="/info")
        if info_response.status_code >= 400:
            raise RuntimeError(f"Dify app info request failed with status {info_response.status_code}")

        info_data = info_response.json()
        self._detected_app_mode = str(info_data.get("mode") or "").strip().lower() or None
        self.logger.info("Detected Dify app mode: %s", self._detected_app_mode)

        parameters_response = await self._request(method="GET", path="/parameters")
        if parameters_response.status_code < 400:
            parameters_data = parameters_response.json()
            self._input_variables = self._extract_input_variables(parameters_data)
            if self._input_variables:
                self.logger.info("Detected Dify input variables: %s", ", ".join(self._input_variables))
        else:
            self.logger.warning(
                "Dify parameters request failed with status %s",
                parameters_response.status_code,
            )

        self._metadata_loaded = True

    @staticmethod
    def _extract_input_variables(parameters_data: dict) -> list[str]:
        variables: list[str] = []
        for item in parameters_data.get("user_input_form", []) or []:
            if not isinstance(item, dict):
                continue

            for _, config in item.items():
                if not isinstance(config, dict):
                    continue

                variable = config.get("variable")
                if variable:
                    variables.append(str(variable))

        return variables

    async def _resolve_app_mode(self) -> str:
        await self._load_app_metadata()

        if self.app_mode and self.app_mode != "auto":
            return self.app_mode

        if self._detected_app_mode:
            return self._detected_app_mode

        return "chat"

    def _resolve_text_input_key(self) -> str:
        if self.text_input_key:
            return self.text_input_key

        preferred_keys = ["query", "text", "message", "input", "prompt", "question", "content"]
        for key in preferred_keys:
            if key in self._input_variables:
                return key

        if len(self._input_variables) == 1:
            return self._input_variables[0]

        return "text"

    def _build_inputs(self, *, chat_id: str, from_id: str, text: str, include_text: bool) -> dict:
        inputs = dict(self.default_inputs)

        if self.include_metadata_inputs:
            inputs.setdefault("chat_id", chat_id)
            inputs.setdefault("from", from_id)

        if include_text:
            inputs[self._resolve_text_input_key()] = text

        return inputs

    def _extract_workflow_answer(self, outputs: dict | None) -> str:
        outputs = outputs or {}
        if not isinstance(outputs, dict):
            return str(outputs)

        if self.workflow_output_key:
            value = outputs.get(self.workflow_output_key)
            if value is not None:
                return str(value)

        preferred_keys = ["result", "answer", "text", "output", "reply"]
        for key in preferred_keys:
            if key in outputs and outputs[key] is not None:
                return str(outputs[key])

        string_values = [value for value in outputs.values() if isinstance(value, str) and value.strip()]
        if string_values:
            return string_values[0]

        if len(outputs) == 1:
            first_value = next(iter(outputs.values()))
            return str(first_value)

        return json.dumps(outputs, ensure_ascii=False)

    async def generate_reply(
        self,
        *,
        chat_id: str,
        from_id: str,
        client_phone: str | None,
        text: str,
        conversation_id: str | None,
    ) -> dict:
        if not self.is_configured():
            raise RuntimeError("DIFY_API_KEY is not configured")

        app_mode = await self._resolve_app_mode()

        if app_mode in self.CHAT_APP_MODES:
            payload = {
                "inputs": self._build_inputs(
                    chat_id=chat_id,
                    from_id=from_id,
                    text=text,
                    include_text=False,
                ),
                "query": text,
                "response_mode": "blocking",
                "user": chat_id,
            }
            if conversation_id:
                payload["conversation_id"] = conversation_id

            response = await self._request(method="POST", path="/chat-messages", json_payload=payload)
            if response.status_code >= 400:
                self.logger.error(
                    "Dify chat request failed: client_phone=%s status=%s",
                    client_phone,
                    response.status_code,
                )
                raise RuntimeError(f"Dify chat request failed with status {response.status_code}")

            data = response.json()
            return {
                "answer": str(data.get("answer") or "").strip(),
                "conversation_id": data.get("conversation_id"),
                "message_id": data.get("message_id") or data.get("id"),
                "raw": data,
                "mode": app_mode,
            }

        if app_mode in self.COMPLETION_APP_MODES:
            payload = {
                "inputs": self._build_inputs(
                    chat_id=chat_id,
                    from_id=from_id,
                    text=text,
                    include_text=True,
                ),
                "response_mode": "blocking",
                "user": chat_id,
            }

            response = await self._request(method="POST", path="/completion-messages", json_payload=payload)
            if response.status_code >= 400:
                self.logger.error(
                    "Dify completion request failed: client_phone=%s status=%s",
                    client_phone,
                    response.status_code,
                )
                raise RuntimeError(f"Dify completion request failed with status {response.status_code}")

            data = response.json()
            return {
                "answer": str(data.get("answer") or "").strip(),
                "conversation_id": None,
                "message_id": data.get("message_id") or data.get("id"),
                "raw": data,
                "mode": app_mode,
            }

        if app_mode in self.WORKFLOW_APP_MODES:
            payload = {
                "inputs": self._build_inputs(
                    chat_id=chat_id,
                    from_id=from_id,
                    text=text,
                    include_text=True,
                ),
                "response_mode": "blocking",
                "user": chat_id,
            }

            response = await self._request(method="POST", path="/workflows/run", json_payload=payload)
            if response.status_code >= 400:
                self.logger.error(
                    "Dify workflow request failed: client_phone=%s status=%s",
                    client_phone,
                    response.status_code,
                )
                raise RuntimeError(f"Dify workflow request failed with status {response.status_code}")

            data = response.json()
            workflow_data = data.get("data") or {}
            outputs = workflow_data.get("outputs") if isinstance(workflow_data, dict) else {}

            return {
                "answer": self._extract_workflow_answer(outputs).strip(),
                "conversation_id": None,
                "message_id": data.get("workflow_run_id") or workflow_data.get("id"),
                "raw": data,
                "mode": app_mode,
            }

        raise RuntimeError(f"Unsupported Dify app mode: {app_mode}")
