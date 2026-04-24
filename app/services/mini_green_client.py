from __future__ import annotations

import logging

import httpx


class MiniGreenApiClient:
    def __init__(self, *, base_url: str, timeout_seconds: int, logger: logging.Logger) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.logger = logger

    async def send_message(self, *, chat_id: str, text: str) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}/api/send-message",
                json={
                    "chatId": chat_id,
                    "message": text,
                },
            )

        if response.status_code >= 400:
            response_text = response.text
            self.logger.error(
                "Mini Green API send-message failed: status=%s body=%s",
                response.status_code,
                response_text,
            )
            raise RuntimeError(f"mini-green-api send-message failed with status {response.status_code}")

        return response.json()
