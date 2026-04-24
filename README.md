# Mini Green Dify Bridge

Небольшой backend-мост между `mini-green-api` и Dify.

Этот сервис принимает входящие webhook-сообщения от `mini-green-api`, отправляет текст в Dify через официальный API и отправляет ответ обратно в WhatsApp через `POST /api/send-message` у `mini-green-api`.

## Поток работы

```text
WhatsApp -> mini-green-api -> webhook -> mini-green-dify-bridge -> Dify -> mini-green-api -> WhatsApp
```

## Что делает сервис

- принимает webhook `message.received` от `mini-green-api`
- хранит `conversation_id` Dify отдельно для каждого `chatId`
- защищается от повторной обработки одного и того же `messageId`
- отправляет входящее сообщение в Dify через `POST /chat-messages`
- получает `answer` от Dify
- отправляет `answer` назад в WhatsApp через `mini-green-api`

## Стек

- Python 3.11+
- FastAPI
- httpx
- python-dotenv
- uvicorn

## Структура

```text
mini-green-dify-bridge/
  .env.example
  .gitignore
  requirements.txt
  README.md
  data/
    .gitkeep
  app/
    __init__.py
    config.py
    main.py
    schemas.py
    services/
      __init__.py
      conversation_store.py
      dify_client.py
      mini_green_client.py
```

## Установка

```bash
pip install -r requirements.txt
```

## Настройка

Создай `.env` на основе `.env.example`.

```env
PORT=8000
LOG_LEVEL=INFO
DIFY_BASE_URL=https://api.dify.ai/v1
DIFY_API_KEY=your_dify_api_key
DIFY_INPUTS_JSON={}
MINI_GREEN_API_URL=http://localhost:3000
REQUEST_TIMEOUT_SECONDS=60
CONVERSATION_STORE_PATH=./data/state.json
PROCESSED_MESSAGES_LIMIT=1000
```

### Переменные

- `PORT` - порт bridge-сервиса
- `DIFY_BASE_URL` - базовый URL Dify API, например `https://api.dify.ai/v1`
- `DIFY_API_KEY` - API ключ опубликованного Dify app
- `DIFY_INPUTS_JSON` - JSON-объект для переменных Dify app, если они нужны
- `MINI_GREEN_API_URL` - URL запущенного `mini-green-api`
- `REQUEST_TIMEOUT_SECONDS` - timeout для запросов в Dify и mini-green-api
- `CONVERSATION_STORE_PATH` - путь до файла, где сохраняются `conversation_id` и обработанные `messageId`
- `PROCESSED_MESSAGES_LIMIT` - сколько `messageId` хранить для антидублей

## Как получить Dify API Key

1. Открой своё приложение в Dify.
2. Опубликуй app, если он ещё не опубликован.
3. Перейди в API / Access / Service API.
4. Сгенерируй API key.
5. Вставь его в `DIFY_API_KEY`.

Официальная документация Dify по API:

- `POST /chat-messages`: https://docs.dify.ai/api-reference
- guide по API: https://docs.dify.ai/en/guides/application-publishing/developing-with-apis

## Запуск

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Как связать с mini-green-api

В `mini-green-api/.env` задай:

```env
WEBHOOK_URL=http://localhost:8000/webhook/whatsapp
```

Потом перезапусти `mini-green-api`.

## Endpoints

### `GET /health`

Проверка bridge-сервиса.

Пример ответа:

```json
{
  "status": "ok",
  "difyConfigured": true,
  "miniGreenApiUrl": "http://localhost:3000"
}
```

### `POST /webhook/whatsapp`

Этот endpoint вызывает `mini-green-api`.

Ожидаемый payload:

```json
{
  "event": "message.received",
  "chatId": "996555123456@c.us",
  "from": "996555123456@c.us",
  "text": "Привет",
  "messageId": "ABCD",
  "timestamp": "2026-04-24T12:34:56.000Z"
}
```

Если всё прошло успешно:

```json
{
  "success": true,
  "chatId": "996555123456@c.us",
  "conversationId": "dify-conversation-id",
  "difyMessageId": "dify-message-id",
  "whatsAppMessageId": "outgoing-whatsapp-message-id"
}
```

## Как проверить end-to-end

1. Запусти `mini-green-api`
2. Запусти `mini-green-dify-bridge`
3. Убедись, что в `mini-green-api/.env` задан `WEBHOOK_URL=http://localhost:8000/webhook/whatsapp`
4. Отправь сообщение в WhatsApp на подключенный номер
5. `mini-green-api` отправит webhook в bridge
6. bridge вызовет Dify
7. bridge вызовет `POST /api/send-message`
8. ответ придёт обратно в WhatsApp

## Ограничения

- это MVP
- conversation memory хранится в JSON-файле
- если Dify app ожидает специфические `inputs`, передай их через `DIFY_INPUTS_JSON`
- если нужен production, лучше добавить очередь, retry-политику и нормальное хранилище вместо JSON-файла
