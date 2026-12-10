
import os
import requests

# =========================
# Telegram 設定
# =========================

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

TELEGRAM_URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

# =========================
# 新莊區天氣設定
# =========================

LATITUDE = 25.033
LONGITUDE = 121.450

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

THRESHOLD = 60


# =========================
# Telegram 傳送訊息
# =========================

def send_telegram(message):

    response = requests.post(
        TELEGRAM_URL,
        data={
            "chat_id": CHAT_ID,
            "text": message
        },
        timeout=20
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise Exception("Telegram 傳送失敗")

    print("Telegram 通知成功")


# =========================
# 取得新莊區天氣
# =========================

def get_weather():

    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "daily": "precipitation_probability_max",
        "timezone": "Asia/Taipei",
        "forecast_days": 2
    }

    response = requests.get(
        WEATHER_URL,
        params=params,
        timeout=20
    )

    response.raise_for_status()

    data = response.json()

    date = data["daily"]["time"][0]

    probability = data["daily"][
        "precipitation_probability_max"
    ][0]

    return date, probability


# =========================
# 判斷是否需要帶傘
# =========================

def weather_notification():

    date, probability = get_weather()

    if probability is None:
        print("目前沒有降雨機率資料")
        return

    print("日期：", date)
    print("降雨機率：", probability, "%")

    if probability > THRESHOLD:

        message = (
            "☔ 新莊區降雨提醒\n\n"
            f"日期：{date}\n"
            f"最高降雨機率：{probability}%\n\n"
            "明日出門記得攜帶雨具！"
        )

        send_telegram(message)

    else:

        print("降雨機率未超過 60%，不發送通知")


# =========================
# 主程式
# =========================

if __name__ == "__main__":

    weather_notification()
