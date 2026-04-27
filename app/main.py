from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException

from .config import configure_logging, load_config
from .schemas import WhatsAppWebhookPayload
from .services.conversation_store import ConversationStore
from .services.dify_client import DifyClient
from .services.mini_green_client import MiniGreenApiClient

config = load_config()
configure_logging(config.log_level)

logger = logging.getLogger("mini-green-dify-bridge")

app = FastAPI(title="Mini Green Dify Bridge", version="1.0.0")

conversation_store = ConversationStore(
    path=config.conversation_store_path,
    processed_limit=config.processed_messages_limit,
)
dify_client = DifyClient(
    base_url=config.dify_base_url,
    api_key=config.dify_api_key,
    timeout_seconds=config.request_timeout_seconds,
    app_mode=config.dify_app_mode,
    text_input_key=config.dify_text_input_key,
    workflow_output_key=config.dify_workflow_output_key,
    include_metadata_inputs=config.dify_include_metadata_inputs,
    default_inputs=config.dify_inputs,
    logger=logging.getLogger("mini-green-dify-bridge.dify"),
)
mini_green_client = MiniGreenApiClient(
    base_url=config.mini_green_api_url,
    timeout_seconds=config.request_timeout_seconds,
    logger=logging.getLogger("mini-green-dify-bridge.mini-green-api"),
)


@app.on_event("startup")
async def startup_event() -> None:
    await conversation_store.initialize()
    logger.info("Mini Green Dify Bridge started")


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "difyConfigured": dify_client.is_configured(),
        "miniGreenApiUrl": config.mini_green_api_url,
    }


@app.post("/webhook/whatsapp")
async def whatsapp_webhook(payload: WhatsAppWebhookPayload) -> dict:
    if payload.event != "message.received":
        logger.info(
            "Ignoring webhook event=%s client_phone=%s",
            payload.event,
            payload.client_phone,
        )
        return {
            "success": True,
            "ignored": True,
            "reason": f"unsupported_event:{payload.event}",
        }

    text = payload.text.strip()
    if not text:
        logger.info(
            "Ignoring empty WhatsApp message client_phone=%s",
            payload.client_phone,
        )
        return {
            "success": True,
            "ignored": True,
            "reason": "empty_text",
        }

    if await conversation_store.has_processed_message(payload.message_id):
        logger.info(
            "Ignoring duplicate WhatsApp message client_phone=%s",
            payload.client_phone,
        )
        return {
            "success": True,
            "ignored": True,
            "reason": "duplicate_message",
        }

    try:
        logger.info(
            "Incoming WhatsApp webhook client_phone=%s",
            payload.client_phone,
        )

        conversation_id = await conversation_store.get_conversation_id(payload.chat_id)
        dify_result = await dify_client.generate_reply(
            chat_id=payload.chat_id,
            from_id=payload.from_id,
            client_phone=payload.client_phone,
            text=text,
            conversation_id=conversation_id,
        )

        if dify_result["conversation_id"]:
            await conversation_store.set_conversation_id(payload.chat_id, dify_result["conversation_id"])

        answer = str(dify_result["answer"] or "").strip()
        if not answer:
            await conversation_store.mark_processed_message(payload.message_id)
            logger.info(
                "Dify returned empty answer client_phone=%s mode=%s",
                payload.client_phone,
                dify_result.get("mode"),
            )
            return {
                "success": True,
                "ignored": True,
                "reason": "empty_answer",
                "conversationId": dify_result["conversation_id"],
            }

        logger.info(
            "Dify reply prepared client_phone=%s mode=%s",
            payload.client_phone,
            dify_result.get("mode"),
        )

        send_result = await mini_green_client.send_message(
            chat_id=payload.chat_id,
            text=answer,
            client_phone=payload.client_phone,
        )
        await conversation_store.mark_processed_message(payload.message_id)

        logger.info(
            "Processed WhatsApp message client_phone=%s",
            payload.client_phone,
        )

        return {
            "success": True,
            "chatId": payload.chat_id,
            "conversationId": dify_result["conversation_id"],
            "difyMessageId": dify_result["message_id"],
            "whatsAppMessageId": send_result.get("messageId"),
        }
    except Exception as error:
        logger.exception(
            "Failed to process WhatsApp webhook client_phone=%s",
            payload.client_phone,
        )
        raise HTTPException(status_code=500, detail=str(error)) from error
