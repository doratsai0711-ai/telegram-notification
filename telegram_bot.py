import os
import requests

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]

# 確認 Bot 身分
me = requests.get(
    f"https://api.telegram.org/bot{TOKEN}/getMe"
).json()

print("Bot 身分：", me)

# 查看 Bot 收到的訊息
updates = requests.get(
    f"https://api.telegram.org/bot{TOKEN}/getUpdates"
).json()

print("收到的訊息：", updates)
