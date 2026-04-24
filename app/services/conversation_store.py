from __future__ import annotations

import asyncio
import json
from pathlib import Path


class ConversationStore:
    def __init__(self, path: Path, processed_limit: int = 1000) -> None:
        self.path = path
        self.processed_limit = processed_limit
        self._lock = asyncio.Lock()
        self._conversation_ids: dict[str, str] = {}
        self._processed_ids: list[str] = []
        self._processed_lookup: set[str] = set()

    async def initialize(self) -> None:
        async with self._lock:
            await asyncio.to_thread(self.path.parent.mkdir, parents=True, exist_ok=True)

            if not self.path.exists():
                await self._persist_locked()
                return

            raw_data = await asyncio.to_thread(self.path.read_text, encoding="utf-8")
            if not raw_data.strip():
                await self._persist_locked()
                return

            try:
                data = json.loads(raw_data)
            except json.JSONDecodeError:
                await self._persist_locked()
                return

            conversation_ids = data.get("conversation_ids", {})
            processed_ids = data.get("processed_message_ids", [])

            if isinstance(conversation_ids, dict):
                self._conversation_ids = {
                    str(chat_id): str(conversation_id)
                    for chat_id, conversation_id in conversation_ids.items()
                    if chat_id and conversation_id
                }

            if isinstance(processed_ids, list):
                normalized = [str(message_id) for message_id in processed_ids if message_id]
                self._processed_ids = normalized[-self.processed_limit :]
                self._processed_lookup = set(self._processed_ids)

    async def get_conversation_id(self, chat_id: str) -> str | None:
        async with self._lock:
            return self._conversation_ids.get(chat_id)

    async def set_conversation_id(self, chat_id: str, conversation_id: str) -> None:
        async with self._lock:
            self._conversation_ids[chat_id] = conversation_id
            await self._persist_locked()

    async def has_processed_message(self, message_id: str) -> bool:
        async with self._lock:
            return message_id in self._processed_lookup

    async def mark_processed_message(self, message_id: str) -> None:
        async with self._lock:
            if message_id in self._processed_lookup:
                return

            self._processed_ids.append(message_id)
            self._processed_lookup.add(message_id)

            if len(self._processed_ids) > self.processed_limit:
                overflow = len(self._processed_ids) - self.processed_limit
                stale_ids = self._processed_ids[:overflow]
                self._processed_ids = self._processed_ids[overflow:]
                for stale_id in stale_ids:
                    self._processed_lookup.discard(stale_id)

            await self._persist_locked()

    async def _persist_locked(self) -> None:
        payload = {
            "conversation_ids": self._conversation_ids,
            "processed_message_ids": self._processed_ids,
        }
        serialized = json.dumps(payload, ensure_ascii=True, indent=2)
        await asyncio.to_thread(self.path.write_text, serialized, encoding="utf-8")
