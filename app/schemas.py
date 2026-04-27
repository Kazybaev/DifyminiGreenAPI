from pydantic import BaseModel, ConfigDict, model_validator


class WhatsAppWebhookPayload(BaseModel):
    event: str
    chatId: str
    from_: str
    clientPhone: str | None = None
    text: str = ""
    messageId: str
    timestamp: str

    model_config = ConfigDict(extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def normalize_input(cls, data):
        if not isinstance(data, dict):
            return data

        normalized = dict(data)
        if "from" in normalized and "from_" not in normalized:
            normalized["from_"] = normalized.pop("from")

        return normalized

    @property
    def chat_id(self) -> str:
        return self.chatId

    @property
    def from_id(self) -> str:
        return self.from_

    @property
    def client_phone(self) -> str | None:
        if self.clientPhone:
            return self.clientPhone

        source = self.from_ or self.chatId
        if source.endswith("@lid"):
            return None

        if "@" not in source:
            digits = "".join(ch for ch in source if ch.isdigit())
            return digits or None

        local_part = source.split("@", 1)[0]
        digits = "".join(ch for ch in local_part if ch.isdigit())
        return digits or None

    @property
    def message_id(self) -> str:
        return self.messageId
