import os
import requests

token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
if not token:
    raise SystemExit("Set TELEGRAM_BOT_TOKEN in your terminal environment first.")

response = requests.get(
    f"https://api.telegram.org/bot{token}/getUpdates",
    timeout=20,
)
response.raise_for_status()
data = response.json()
if not data.get("ok"):
    raise SystemExit(f"Telegram API error: {data}")

updates = data.get("result", [])
if not updates:
    raise SystemExit("No updates found. Open your bot in Telegram, press Start, then run this script again.")

for update in updates:
    message = update.get("message") or update.get("edited_message")
    if message and message.get("chat"):
        chat = message["chat"]
        print("Chat ID:", chat["id"])
        print("Chat type:", chat.get("type"))
