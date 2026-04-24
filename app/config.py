import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _parse_positive_int(value: str | None, fallback: int) -> int:
    try:
        parsed = int(value or "")
    except ValueError:
        return fallback

    return parsed if parsed > 0 else fallback


def _parse_json_object(raw_value: str | None) -> dict:
    if not raw_value:
        return {}

    try:
        parsed = json.loads(raw_value)
    except json.JSONDecodeError as error:
        raise ValueError("DIFY_INPUTS_JSON must be a valid JSON object") from error

    if not isinstance(parsed, dict):
        raise ValueError("DIFY_INPUTS_JSON must be a JSON object")

    return parsed


def _parse_bool(value: str | None, fallback: bool) -> bool:
    if value is None:
        return fallback

    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False

    return fallback


@dataclass(frozen=True)
class Config:
    port: int
    log_level: str
    dify_base_url: str
    dify_api_key: str
    dify_app_mode: str
    dify_text_input_key: str
    dify_workflow_output_key: str
    dify_include_metadata_inputs: bool
    dify_inputs: dict
    mini_green_api_url: str
    request_timeout_seconds: int
    conversation_store_path: Path
    processed_messages_limit: int


def load_config() -> Config:
    return Config(
        port=_parse_positive_int(os.getenv("PORT"), 8000),
        log_level=(os.getenv("LOG_LEVEL") or "INFO").upper(),
        dify_base_url=(os.getenv("DIFY_BASE_URL") or "https://api.dify.ai/v1").rstrip("/"),
        dify_api_key=(os.getenv("DIFY_API_KEY") or "").strip(),
        dify_app_mode=(os.getenv("DIFY_APP_MODE") or "auto").strip().lower(),
        dify_text_input_key=(os.getenv("DIFY_TEXT_INPUT_KEY") or "").strip(),
        dify_workflow_output_key=(os.getenv("DIFY_WORKFLOW_OUTPUT_KEY") or "").strip(),
        dify_include_metadata_inputs=_parse_bool(os.getenv("DIFY_INCLUDE_METADATA_INPUTS"), True),
        dify_inputs=_parse_json_object(os.getenv("DIFY_INPUTS_JSON")),
        mini_green_api_url=(os.getenv("MINI_GREEN_API_URL") or "http://localhost:3000").rstrip("/"),
        request_timeout_seconds=_parse_positive_int(os.getenv("REQUEST_TIMEOUT_SECONDS"), 60),
        conversation_store_path=(PROJECT_ROOT / (os.getenv("CONVERSATION_STORE_PATH") or "./data/state.json")).resolve(),
        processed_messages_limit=_parse_positive_int(os.getenv("PROCESSED_MESSAGES_LIMIT"), 1000),
    )


def configure_logging(log_level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
