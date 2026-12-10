
import os
import requests

# =====================================
# 1. Telegram 設定
# =====================================

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

if not TOKEN or not CHAT_ID:
    raise ValueError(
        "錯誤：找不到 TELEGRAM_BOT_TOKEN 或 TELEGRAM_CHAT_ID"
    )

TELEGRAM_URL = (
    f"https://api.telegram.org/bot{TOKEN}/sendMessage"
)


# =====================================
# 2. 新莊區天氣設定
# =====================================

LATITUDE = 25.033
LONGITUDE = 121.450

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

THRESHOLD = 60


# =====================================
# 3. Telegram 傳送訊息
# =====================================

def send_telegram(message):

    try:

        response = requests.post(
            TELEGRAM_URL,
            data={
                "chat_id": CHAT_ID,
                "text": message
            },
            timeout=20
        )

        print("Telegram HTTP 狀態碼：", response.status_code)
        print("Telegram 回覆內容：", response.text)

        response.raise_for_status()

        result = response.json()

        if not result.get("ok"):
            print("Telegram 傳送失敗：", result)
            return False

        print("Telegram 通知成功！")
        return True

    except requests.exceptions.RequestException as e:

        print("Telegram API 連線錯誤：", e)

        if e.response is not None:
            print("錯誤詳細內容：", e.response.text)

        return False


# =====================================
# 4. 取得新莊區天氣
# =====================================

def get_weather():

    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "daily": "precipitation_probability_max",
        "timezone": "Asia/Taipei",
        "forecast_days": 2
    }

    try:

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

    except requests.exceptions.RequestException as e:

        print("天氣 API 連線錯誤：", e)
        return None, None

    except (KeyError, IndexError, TypeError) as e:

        print("天氣資料格式錯誤：", e)
        return None, None


# =====================================
# 5. 降雨機率判斷
# =====================================

def weather_notification():

    date, probability = get_weather()

    if date is None or probability is None:

        print("無法取得完整天氣資料")
        return

    print("日期：", date)
    print("新莊區最高降雨機率：", probability, "%")

    if probability > THRESHOLD:

        message = (
            "☔ 新莊區降雨提醒\n\n"
            f"日期：{date}\n"
            f"最高降雨機率：{probability}%\n\n"
            "降雨機率超過60%，出門記得攜帶雨具！"
        )

        success = send_telegram(message)

        if success:
            print("帶傘通知已成功發送")

    else:

        print("降雨機率未超過60%，不發送通知")


# =====================================
# 6. 主程式
# =====================================

if __name__ == "__main__":

    print("開始執行天氣通知系統")

    weather_notification()

    print("天氣通知系統執行完畢")
