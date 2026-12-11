
import os
import json
import time
import urllib.request
import urllib.parse
from datetime import datetime, time as dt_time
from zoneinfo import ZoneInfo
from collections import defaultdict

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
# 2. 通用 Yahoo Finance API
# =====================================

def yahoo_request(symbol, params):

    encoded_symbol = urllib.parse.quote(symbol, safe="")

    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{encoded_symbol}?{urllib.parse.urlencode(params)}"
    )

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))

    chart = data.get("chart", {})
    results = chart.get("result")

    if not results:
        raise ValueError(f"Yahoo Finance 查無資料：{chart.get('error')}")

    return results[0]


# =====================================
# 3. Telegram 發送
# =====================================

def send_telegram(message):

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    data = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": message
    }).encode("utf-8")

    request = urllib.request.Request(url, data=data)

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))

    if not result.get("ok"):
        raise RuntimeError(f"Telegram 發送失敗：{result}")

    print("Telegram 發送成功")


# =====================================
# 4. 取得價格及技術指標
# =====================================

def get_stock_data(symbol):

    stock = yahoo_request(
        symbol,
        {
            "range": "6mo",
            "interval": "1d"
        }
    )

    meta = stock.get("meta", {})
    timestamps = stock.get("timestamp", [])

    quote = stock["indicators"]["quote"][0]
    closes = quote.get("close", [])

    today = datetime.now(TZ).date()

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

    price = meta.get("regularMarketPrice")

    previous_close = (
        meta.get("chartPreviousClose")
        or meta.get("previousClose")
    )

    if price is None or previous_close is None:
        raise ValueError("無法取得目前價格或前收盤價")

    price = float(price)
    previous_close = float(previous_close)

    change = price - previous_close
    change_pct = change / previous_close * 100

    ma5 = sum(completed_closes[-5:]) / 5
    ma20 = sum(completed_closes[-20:]) / 20
    ma60 = sum(completed_closes[-60:]) / 60

    # RSI 14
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
# 5. 盤中成交量異常判斷
# =====================================

def get_intraday_volume(symbol):

    now = datetime.now(TZ)
    today = now.date()

    stock = yahoo_request(
        symbol,
        {
            "range": "10d",
            "interval": "5m"
        }
    )

    timestamps = stock.get("timestamp", [])
    quote = stock["indicators"]["quote"][0]
    volumes = quote.get("volume", [])

    # 將成交量依照台灣日期分組
    daily_bars = defaultdict(list)

    for timestamp, volume in zip(timestamps, volumes):

        if volume is None:
            continue

        bar_time = datetime.fromtimestamp(
            timestamp, TZ
        )

        # 排除非交易時段
        if not (
            dt_time(9, 0) <= bar_time.time() <= dt_time(13, 30)
        ):
            continue

        # 排除尚未發生的時間
        if bar_time > now:
            continue

        daily_bars[bar_time.date()].append({
            "time": bar_time.time(),
            "volume": int(volume)
        })

    # 今天必須有盤中資料
    if today not in daily_bars:
        raise ValueError("目前沒有取得今日盤中成交量")

    today_bars = daily_bars[today]

    # 以今天最後一筆有效資料的時間作為比較截止點
    cutoff_time = max(
        bar["time"] for bar in today_bars
    )

    current_volume = sum(
        bar["volume"]
        for bar in today_bars
        if bar["time"] <= cutoff_time
    )

    # 找出過去交易日相同時段的累積成交量
    previous_dates = sorted(
        [
            date for date in daily_bars
            if date < today
        ],
        reverse=True
    )[:5]

    previous_volumes = []

    for date in previous_dates:

        bars = daily_bars[date]

        same_period_volume = sum(
            bar["volume"]
            for bar in bars
            if bar["time"] <= cutoff_time
        )

        if same_period_volume > 0:
            previous_volumes.append(same_period_volume)

    # 至少需要3個過去交易日才能比較
    if len(previous_volumes) < 3:
        raise ValueError("過去相同時段成交量資料不足")

    average_volume = (
        sum(previous_volumes) / len(previous_volumes)
    )

    if average_volume <= 0:
        raise ValueError("平均成交量資料異常")

    ratio = current_volume / average_volume

    if ratio >= 2:
        status = "成交量嚴重異常"
    elif ratio >= 1.5:
        status = "成交量放大"
    else:
        status = "量能正常"

    return {
        "current_volume": current_volume,
        "average_volume": average_volume,
        "ratio": ratio,
        "status": status,
        "cutoff_time": cutoff_time.strftime("%H:%M"),
        "sample_days": len(previous_volumes)
    }


# =====================================
# 6. 技術訊號判斷
# =====================================

def analyze_stock(data):

    price = data["price"]
    ma5 = data["ma5"]
    ma20 = data["ma20"]
    ma60 = data["ma60"]
    rsi = data["rsi"]
    change_pct = data["change_pct"]

    reasons = []

    if ma5 > ma20 > ma60 and price > ma20:

        signal = "偏多觀察"
        reasons.append("均線呈多頭排列")

    elif ma5 < ma20 < ma60 and price < ma20:

        signal = "偏空觀察"
        reasons.append("均線呈空頭排列")

    else:

        signal = "中性觀望"
        reasons.append("均線方向尚未一致")

    if rsi >= 70:
        reasons.append("RSI 過熱")

    elif rsi <= 30:
        reasons.append("RSI 可能超賣")

    if change_pct >= 2:
        reasons.append("盤中漲幅達2%")

    elif change_pct <= -2:
        reasons.append("盤中跌幅達2%")

    return signal, reasons


# =====================================
# 7. 主程式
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
    volume_alert_count = 0

    for symbol, name in STOCKS.items():

        code = symbol.split(".")[0]

        try:

            data = get_stock_data(symbol)

            signal, reasons = analyze_stock(data)

            arrow = "🔺" if data["change"] >= 0 else "🔻"

            # 成交量獨立判斷，失敗不影響價格資料
            try:

                volume = get_intraday_volume(symbol)

                volume_text = (
                    f"盤中累積量："
                    f"{volume['current_volume']:,}\n"
                    f"同時段平均量："
                    f"{volume['average_volume']:,.0f}\n"
                    f"成交量倍率："
                    f"{volume['ratio']:.2f}倍\n"
                    f"量能判斷：{volume['status']}\n"
                    f"比較時間：截至 {volume['cutoff_time']}\n"
                    f"比較樣本：過去{volume['sample_days']}個交易日"
                )

                if volume["ratio"] >= 1.5:
                    volume_alert_count += 1

            except Exception as volume_error:

                volume_text = (
                    "成交量判斷：資料暫時無法取得\n"
                    f"原因：{str(volume_error)[:100]}"
                )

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
                f"原因：{'、'.join(reasons)}\n"
                f"{volume_text}"
            )

            success_count += 1

            print(f"{code} 行情取得成功")

        except Exception as e:

            message.append(
                f"\n【{name}（{code}）】\n"
                f"行情取得失敗：{str(e)[:100]}"
            )

            fail_count += 1

            print(f"{code} 行情取得失敗：{e}")

        time.sleep(0.5)

    message.append(
        "\n━━━━━━━━━━━━━━\n"
        f"行情成功：{success_count} 檔\n"
        f"行情失敗：{fail_count} 檔\n"
        f"成交量異常提醒：{volume_alert_count} 檔\n"
        "成交量比較採相同盤中時段，"
        "與過去最多5個交易日比較。\n"
        "以上為技術指標觀察，不構成投資建議。"
    )

    full_message = "\n".join(message)

    # Telegram 訊息分段發送
    max_length = 3500

    for start in range(0, len(full_message), max_length):

        send_telegram(
            full_message[start:start + max_length]
        )


if __name__ == "__main__":
    main()
