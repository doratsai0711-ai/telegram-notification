
import os
import json
import time
import urllib.request
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo

# =====================================
# 1. 基本設定
# =====================================

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

TZ = ZoneInfo("Asia/Taipei")

STOCKS = {
    "0050.TW": "元大台灣50",
    "0056.TW": "元大高股息",
    "2330.TW": "台積電",
    "00713.TW": "元大台灣高息低波",
    "00850.TW": "元大臺灣ESG永續",
    "009816.TW": "凱基台灣TOP50",
    "00878.TW": "國泰永續高股息",
    "00919.TW": "群益台灣精選高息",
    "00403A.TW": "主動統一升級50",
    "009820.TW": "元大納斯達克精選",
    "00981A.TW": "主動統一台股增長",
    "00687B.TWO": "國泰20年美債",
    "00937B.TWO": "群益ESG投等債20+",
    "00881.TW": "國泰台灣5G+",
}


# =====================================
# 2. Telegram 發送功能
# =====================================

def send_telegram(message):

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    data = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": message
    }).encode("utf-8")

    request = urllib.request.Request(url, data=data)

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(
                response.read().decode("utf-8")
            )

        if not result.get("ok"):
            raise RuntimeError(result)

        print("Telegram 發送成功")

    except Exception as e:
        print(f"Telegram 發送失敗：{e}")
        raise


# =====================================
# 3. 取得 Yahoo Finance 行情
# =====================================

def get_stock_data(symbol):

    encoded_symbol = urllib.parse.quote(symbol, safe="")

    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{encoded_symbol}?range=6mo&interval=1d"
    )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0"
        }
    )

    with urllib.request.urlopen(request, timeout=30) as response:

        data = json.loads(
            response.read().decode("utf-8")
        )

    chart = data.get("chart", {})
    results = chart.get("result")

    if not results:
        error = chart.get("error")
        raise ValueError(f"查無行情資料：{error}")

    stock = results[0]

    meta = stock.get("meta", {})
    timestamps = stock.get("timestamp", [])

    quote = stock["indicators"]["quote"][0]
    closes = quote.get("close", [])

    today = datetime.now(TZ).date()

    # 只使用已完成的日線資料計算技術指標
    completed_closes = []

    for timestamp, close in zip(timestamps, closes):

        if close is None:
            continue

        bar_date = datetime.fromtimestamp(
            timestamp, TZ
        ).date()

        if bar_date < today:
            completed_closes.append(float(close))

    if len(completed_closes) < 60:
        raise ValueError("歷史資料不足60個交易日")

    # 取得目前行情
    price = meta.get("regularMarketPrice")

    if price is None:
        raise ValueError("無法取得目前價格")

    previous_close = (
        meta.get("chartPreviousClose")
        or meta.get("previousClose")
    )

    if not previous_close:
        raise ValueError("無法取得前一交易日收盤價")

    price = float(price)
    previous_close = float(previous_close)

    change = price - previous_close
    change_pct = change / previous_close * 100

    # =================================
    # 均線計算
    # =================================

    ma5 = sum(completed_closes[-5:]) / 5

    ma20 = sum(completed_closes[-20:]) / 20

    ma60 = sum(completed_closes[-60:]) / 60

    # =================================
    # RSI 14 計算
    # =================================

    differences = [
        completed_closes[i] - completed_closes[i - 1]
        for i in range(1, len(completed_closes))
    ]

    recent = differences[-14:]

    gains = [x for x in recent if x > 0]

    losses = [-x for x in recent if x < 0]

    avg_gain = sum(gains) / 14

    avg_loss = sum(losses) / 14

    if avg_loss == 0:

        rsi = 100 if avg_gain > 0 else 50

    else:

        rs = avg_gain / avg_loss

        rsi = 100 - (100 / (1 + rs))

    return {
        "price": price,
        "change": change,
        "change_pct": change_pct,
        "ma5": ma5,
        "ma20": ma20,
        "ma60": ma60,
        "rsi": rsi
    }


# =====================================
# 4. 買賣訊號判斷
# =====================================

def analyze_stock(data):

    price = data["price"]

    ma5 = data["ma5"]

    ma20 = data["ma20"]

    ma60 = data["ma60"]

    rsi = data["rsi"]

    change_pct = data["change_pct"]

    reasons = []

    # 均線趨勢
    if ma5 > ma20 > ma60 and price > ma20:

        signal = "偏多觀察"

        reasons.append("均線呈多頭排列")

    elif ma5 < ma20 < ma60 and price < ma20:

        signal = "偏空觀察"

        reasons.append("均線呈空頭排列")

    else:

        signal = "中性觀望"

        reasons.append("均線方向尚未一致")

    # RSI 判斷
    if rsi >= 70:

        reasons.append("RSI 過熱")

    elif rsi <= 30:

        reasons.append("RSI 可能超賣")

    # 漲跌幅判斷
    if change_pct >= 2:

        reasons.append("盤中漲幅達2%")

    elif change_pct <= -2:

        reasons.append("盤中跌幅達2%")

    return signal, reasons


# =====================================
# 5. 主程式
# =====================================

def main():

    now = datetime.now(TZ)

    message = [
        "台股盤中觀察通知",
        f"日期：{now.strftime('%Y/%m/%d')}",
        f"時間：{now.strftime('%H:%M')}",
        "━━━━━━━━━━━━━━"
    ]

    success_count = 0

    fail_count = 0

    for symbol, name in STOCKS.items():

        try:

            data = get_stock_data(symbol)

            signal, reasons = analyze_stock(data)

            arrow = "🔺" if data["change"] >= 0 else "🔻"

            code = symbol.split(".")[0]

            message.append(
                f"\n【{name}（{code}）】\n"
                f"價格：{data['price']:.2f}\n"
                f"漲跌：{arrow} "
                f"{data['change']:+.2f} "
                f"（{data['change_pct']:+.2f}%）\n"
                f"MA5：{data['ma5']:.2f}｜"
                f"MA20：{data['ma20']:.2f}｜"
                f"MA60：{data['ma60']:.2f}\n"
                f"RSI(14)：{data['rsi']:.1f}\n"
                f"訊號：{signal}\n"
                f"原因：{'、'.join(reasons)}"
            )

            success_count += 1

            print(f"{code} 行情取得成功")

        except Exception as e:

            code = symbol.split(".")[0]

            message.append(
                f"\n【{name}（{code}）】\n"
                f"行情取得失敗：{str(e)[:100]}"
            )

            fail_count += 1

            print(f"{code} 行情取得失敗：{e}")

        time.sleep(0.4)

    # =================================
    # 6. 結果統計與發送
    # =================================

    message.append(
        "\n━━━━━━━━━━━━━━\n"
        f"成功：{success_count} 檔\n"
        f"失敗：{fail_count} 檔\n"
        "以上為技術指標觀察，不構成投資建議。"
    )

    full_message = "\n".join(message)

    # Telegram 單則訊息分段發送
    max_length = 3500

    for start in range(0, len(full_message), max_length):

        send_telegram(
            full_message[start:start + max_length]
        )


if __name__ == "__main__":
    main()
