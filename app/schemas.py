from pydantic import BaseModel, ConfigDict, model_validator


class WhatsAppWebhookPayload(BaseModel):
    event: str
    chatId: str
    from_: str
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
    def message_id(self) -> str:
        return self.messageId
