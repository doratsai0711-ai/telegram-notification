
import os
import requests
from datetime import datetime
from zoneinfo import ZoneInfo

# 讀取 GitHub Secrets
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

# 確認設定是否存在
if not TOKEN:
    raise ValueError("找不到 TELEGRAM_BOT_TOKEN，請檢查 GitHub Secrets")

if not CHAT_ID:
    raise ValueError("找不到 TELEGRAM_CHAT_ID，請檢查 GitHub Secrets")

# 建立通知內容
message = (
    "🎉 主動通知測試成功！\n"
    "這是我的 Telegram 作業。\n"
    "發送時間："
    + datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y/%m/%d %H:%M:%S")
)

# 發送 Telegram 訊息
url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

try:
    response = requests.post(
        url,
        json={
            "chat_id": CHAT_ID,
            "text": message
        },
        timeout=30
    )

    # 顯示診斷資訊
    print("HTTP 狀態碼：", response.status_code)
    print("Telegram 回覆：", response.text)

    response.raise_for_status()

    print("Telegram 通知發送成功！")

except requests.exceptions.RequestException as error:
    print("Telegram 發送失敗：", error)
    raise
