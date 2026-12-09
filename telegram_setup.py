import requests
import getpass

token = input("Paste your NEW Telegram Bot Token: ").strip()

response = requests.get(
    f"https://api.telegram.org/bot{token}/getUpdates",
    timeout=30
)

data = response.json()

if not data.get("ok"):
    print("Telegram API error:", data.get("description"))

elif not data["result"]:
    print("No messages found. Send /start to your bot again.")

else:
    for update in data["result"]:
        message = update.get("message", {})
        chat = message.get("chat", {})

        if chat.get("id"):
            print("Your Chat ID:", chat["id"])
