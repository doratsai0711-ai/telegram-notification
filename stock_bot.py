
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

# ==================================================
# 基本設定
# ==================================================

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

TAIPEI = ZoneInfo("Asia/Taipei")

NORMAL_CHANGE = 2.0
EXTREME_CHANGE = 5.0

VOLUME_ALERT = 1.5
VOLUME_EXTREME = 2.0

STATE_FILE = "stock_alert_state.json"

# ==================================================
# 監控股票清單
# ==================================================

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

# ==================================================
# 個別價格警示
# None 代表尚未設定
# ==================================================

PRICE_ALERTS = {
    "0050.TW": {"target": None, "stop": None},
    "0056.TW": {"target": None, "stop": None},
    "2330.TW": {"target": None, "stop": None},
    "00713.TW": {"target": None, "stop": None},
    "00850.TW": {"target": None, "stop": None},
    "009816.TW": {"target": None, "stop": None},
    "00878.TW": {"target": None, "stop": None},
    "00919.TW": {"target": None, "stop": None},
    "00403A.TW": {"target": None, "stop": None},
    "009820.TW": {"target": None, "stop": None},
    "00981A.TW": {"target": None, "stop": None},
    "00687B.TWO": {"target": None, "stop": None},
    "00937B.TWO": {"target": None, "stop": None},
    "00881.TW": {"target": None, "stop": None},
}


# ==================================================
# 網路請求
# ==================================================

def get_json(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


# ==================================================
# Telegram 發送
# ==================================================

def send_telegram(message):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        raise RuntimeError(
            "缺少 TELEGRAM_BOT_TOKEN 或 TELEGRAM_CHAT_ID"
        )

    url = (
        f"https://api.telegram.org/bot"
        f"{TELEGRAM_BOT_TOKEN}/sendMessage"
    )

    data = urllib.parse.urlencode({
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
    }).encode("utf-8")

    request = urllib.request.Request(url, data=data)

    with urllib.request.urlopen(request, timeout=20) as response:
        result = json.loads(response.read().decode("utf-8"))

    if not result.get("ok"):
        raise RuntimeError(f"Telegram 發送失敗：{result}")

    return True


def send_long_message(message):
    max_length = 3500
    parts = []

    while len(message) > max_length:
        split_at = message.rfind("\n", 0, max_length)

        if split_at == -1:
            split_at = max_length

        parts.append(message[:split_at])
        message = message[split_at:].lstrip()

    if message:
        parts.append(message)

    for part in parts:
        send_telegram(part)


# ==================================================
# 技術指標
# ==================================================

def moving_average(values, period):
    if len(values) < period:
        return None

    return sum(values[-period:]) / period


def calculate_rsi(values, period=14):
    if len(values) <= period:
        return None

    changes = [
        values[i] - values[i - 1]
        for i in range(1, len(values))
    ]

    gains = [max(change, 0) for change in changes]
    losses = [max(-change, 0) for change in changes]

    average_gain = sum(gains[:period]) / period
    average_loss = sum(losses[:period]) / period

    for i in range(period, len(gains)):
        average_gain = (
            average_gain * (period - 1) + gains[i]
        ) / period

        average_loss = (
            average_loss * (period - 1) + losses[i]
        ) / period

    if average_loss == 0:
        return 100.0

    rs = average_gain / average_loss

    return 100 - (100 / (1 + rs))


def format_price(value):
    if value is None:
        return "無資料"

    return f"{value:,.2f}"


# ==================================================
# 取得每日股價及技術指標
# ==================================================

def get_daily_data(symbol):
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{symbol}?range=6mo&interval=1d"
    )

    data = get_json(url)
    result = data["chart"]["result"]

    if not result:
        raise RuntimeError("Yahoo Finance 沒有回傳資料")

    stock = result[0]
    meta = stock["meta"]
    quote = stock["indicators"]["quote"][0]

    closes = [
        float(value)
        for value in quote["close"]
        if value is not None
    ]

    if len(closes) < 60:
        raise RuntimeError("每日歷史資料不足")

    current_price = meta.get("regularMarketPrice")

    if current_price is None:
        current_price = closes[-1]

    current_price = float(current_price)

    previous_close = meta.get("chartPreviousClose")

    if previous_close is None:
        previous_close = meta.get("previousClose")

    if previous_close is None:
        previous_close = closes[-2]

    previous_close = float(previous_close)

    change = current_price - previous_close
    change_percent = change / previous_close * 100

    return {
        "price": current_price,
        "previous_close": previous_close,
        "change": change,
        "change_percent": change_percent,
        "ma5": moving_average(closes, 5),
        "ma20": moving_average(closes, 20),
        "ma60": moving_average(closes, 60),
        "rsi": calculate_rsi(closes, 14),
    }


# ==================================================
# 取得盤中成交量
# 比較當日截至目前時間與過去交易日相同時間
# ==================================================

def get_intraday_volume(symbol):
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{symbol}?range=10d&interval=5m"
    )

    data = get_json(url)
    result = data["chart"]["result"]

    if not result:
        raise RuntimeError("沒有盤中成交量資料")

    stock = result[0]

    timestamps = stock.get("timestamp", [])
    volumes = stock["indicators"]["quote"][0].get("volume", [])

    daily_data = {}

    for timestamp, volume in zip(timestamps, volumes):
        if volume is None:
            continue

        local_time = datetime.fromtimestamp(
            timestamp, TAIPEI
        )

        date_key = local_time.strftime("%Y-%m-%d")
        time_key = local_time.strftime("%H:%M")

        daily_data.setdefault(date_key, []).append(
            (time_key, int(volume))
        )

    if len(daily_data) < 2:
        raise RuntimeError("盤中成交量歷史資料不足")

    sorted_dates = sorted(daily_data.keys())
    current_date = sorted_dates[-1]

    current_records = daily_data[current_date]

    if not current_records:
        raise RuntimeError("當日成交量資料不足")

    comparison_time = max(
        record[0] for record in current_records
    )

    current_volume = sum(
        volume
        for time_key, volume in current_records
        if time_key <= comparison_time
    )

    historical_volumes = []

    for date_key in sorted_dates[:-1][-5:]:
        total = sum(
            volume
            for time_key, volume in daily_data[date_key]
            if time_key <= comparison_time
        )

        if total > 0:
            historical_volumes.append(total)

    if len(historical_volumes) < 3:
        raise RuntimeError("可比較的歷史交易日少於3天")

    average_volume = (
        sum(historical_volumes) / len(historical_volumes)
    )

    ratio = current_volume / average_volume

    return {
        "current_volume": current_volume,
        "average_volume": average_volume,
        "ratio": ratio,
        "comparison_time": comparison_time,
        "sample_count": len(historical_volumes),
    }


# ==================================================
# 多空觀察判斷
# ==================================================

def get_signal(data):
    ma5 = data["ma5"]
    ma20 = data["ma20"]
    ma60 = data["ma60"]
    price = data["price"]
    rsi = data["rsi"]

    reasons = []

    if ma5 > ma20 > ma60 and price > ma20:
        signal = "偏多觀察"
        reasons.append("均線呈多頭排列")

    elif ma5 < ma20 < ma60 and price < ma20:
        signal = "偏空觀察"
        reasons.append("均線呈空頭排列")

    else:
        signal = "中性觀望"
        reasons.append("均線尚未形成明確方向")

    if rsi is not None:
        if rsi >= 70:
            reasons.append("RSI偏高，注意短線過熱")

        elif rsi <= 30:
            reasons.append("RSI偏低，留意可能超賣")

    if data["change_percent"] >= NORMAL_CHANGE:
        reasons.append("當日漲幅達一般警示門檻")

    elif data["change_percent"] <= -NORMAL_CHANGE:
        reasons.append("當日跌幅達一般警示門檻")

    return signal, reasons


# ==================================================
# 警示狀態讀取與保存
# ==================================================

def load_state():
    if not os.path.exists(STATE_FILE):
        return {}

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError):
        return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as file:
        json.dump(
            state,
            file,
            ensure_ascii=False,
            indent=2
        )


def check_event(
    state,
    key,
    condition,
    reset_condition,
    message,
    alerts
):
    active = state.get(key, False)

    if condition and not active:
        alerts.append(message)
        state[key] = True

    elif reset_condition:
        state[key] = False


# ==================================================
# 漲跌幅及個別價格警示
# ==================================================

def check_price_alerts(symbol, name, data, state):
    alerts = []

    change_percent = data["change_percent"]
    price = data["price"]

    check_event(
        state,
        f"{symbol}_up_2",
        change_percent >= NORMAL_CHANGE,
        change_percent < NORMAL_CHANGE,
        f"一般漲幅警示：上漲 {change_percent:+.2f}%",
        alerts
    )

    check_event(
        state,
        f"{symbol}_down_2",
        change_percent <= -NORMAL_CHANGE,
        change_percent > -NORMAL_CHANGE,
        f"一般跌幅警示：下跌 {change_percent:.2f}%",
        alerts
    )

    check_event(
        state,
        f"{symbol}_up_5",
        change_percent >= EXTREME_CHANGE,
        change_percent < EXTREME_CHANGE,
        f"大幅上漲警示：上漲 {change_percent:+.2f}%",
        alerts
    )

    check_event(
        state,
        f"{symbol}_down_5",
        change_percent <= -EXTREME_CHANGE,
        change_percent > -EXTREME_CHANGE,
        f"大幅下跌警示：下跌 {change_percent:.2f}%",
        alerts
    )

    settings = PRICE_ALERTS.get(
        symbol,
        {"target": None, "stop": None}
    )

    target = settings.get("target")
    stop = settings.get("stop")

    if target is not None:
        check_event(
            state,
            f"{symbol}_target",
            price >= target,
            price < target,
            f"已達目標價：{format_price(price)} ≥ {format_price(target)}",
            alerts
        )

    if stop is not None:
        check_event(
            state,
            f"{symbol}_stop",
            price <= stop,
            price > stop,
            f"已達下跌警戒價：{format_price(price)} ≤ {format_price(stop)}",
            alerts
        )

    return alerts


# ==================================================
# 每日市場總覽：漲跌幅、成交量、重點觀察排行
# ==================================================

def build_market_summary(results):
    lines = [
        "【每日市場總覽】",
        f"監控成功：{len(results)} / {len(STOCKS)} 檔",
        "排行依目前取得的行情資料計算。",
        "",
    ]

    if not results:
        lines.append("目前沒有可供排行的行情資料。")
        return "\n".join(lines)

    # 漲幅前三名
    gainers = sorted(
        results,
        key=lambda item: item["data"]["change_percent"],
        reverse=True
    )[:3]

    lines.append("【漲幅前三名】")

    for index, item in enumerate(gainers, start=1):
        data = item["data"]

        lines.append(
            f"{index}. {item['name']} "
            f"({item['symbol']})："
            f"{data['change_percent']:+.2f}%"
        )

    lines.append("")

    # 跌幅前三名
    losers = sorted(
        results,
        key=lambda item: item["data"]["change_percent"]
    )[:3]

    lines.append("【跌幅前三名】")

    for index, item in enumerate(losers, start=1):
        data = item["data"]

        lines.append(
            f"{index}. {item['name']} "
            f"({item['symbol']})："
            f"{data['change_percent']:+.2f}%"
        )

    lines.append("")

    # 成交量異常排行
    volume_items = [
        item for item in results
        if item["volume"] is not None
        and item["volume"]["ratio"] >= VOLUME_ALERT
    ]

    volume_items.sort(
        key=lambda item: item["volume"]["ratio"],
        reverse=True
    )

    lines.append("【成交量異常排行】")

    if volume_items:
        for index, item in enumerate(volume_items, start=1):
            ratio = item["volume"]["ratio"]

            if ratio >= VOLUME_EXTREME:
                status = "嚴重放大"
            else:
                status = "明顯放大"

            lines.append(
                f"{index}. {item['name']} "
                f"({item['symbol']})："
                f"{ratio:.2f}倍｜{status}"
            )
    else:
        lines.append("目前沒有標的達到 1.5 倍成交量警示。")

    lines.append("")

    # 重點觀察清單
    observations = []

    for item in results:
        data = item["data"]
        volume = item["volume"]
        signal = item["signal"]

        reasons = []

        if abs(data["change_percent"]) >= NORMAL_CHANGE:
            reasons.append(
                f"漲跌幅 {data['change_percent']:+.2f}%"
            )

        if volume and volume["ratio"] >= VOLUME_ALERT:
            reasons.append(
                f"成交量 {volume['ratio']:.2f}倍"
            )

        if data["rsi"] is not None:
            if data["rsi"] >= 70:
                reasons.append("RSI偏高")

            elif data["rsi"] <= 30:
                reasons.append("RSI偏低")

        if signal == "偏多觀察":
            reasons.append("均線偏多")

        elif signal == "偏空觀察":
            reasons.append("均線偏空")

        if reasons:
            observations.append({
                "name": item["name"],
                "symbol": item["symbol"],
                "reasons": reasons,
                "score": len(reasons),
            })

    observations.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    lines.append("【重點觀察清單】")

    if observations:
        for item in observations[:8]:
            lines.append(
                f"・{item['name']} ({item['symbol']})"
            )

            for reason in item["reasons"]:
                lines.append(f"  - {reason}")

    else:
        lines.append("目前沒有符合重點觀察條件的標的。")

    lines.append("")
    lines.append(
        "提醒：排行與觀察清單僅供行情追蹤，"
        "不代表買進或賣出建議。"
    )

    return "\n".join(lines)


# ==================================================
# 每檔股票訊息
# ==================================================

def build_stock_message(symbol, name, data, volume_data):
    signal, reasons = get_signal(data)

    change_percent = data["change_percent"]

    if change_percent >= EXTREME_CHANGE:
        movement = "大幅上漲警示"

    elif change_percent <= -EXTREME_CHANGE:
        movement = "大幅下跌警示"

    elif change_percent >= NORMAL_CHANGE:
        movement = "一般上漲警示"

    elif change_percent <= -NORMAL_CHANGE:
        movement = "一般下跌警示"

    else:
        movement = "漲跌幅正常"

    if volume_data:
        ratio = volume_data["ratio"]

        if ratio >= VOLUME_EXTREME:
            volume_status = "成交量嚴重異常"

        elif ratio >= VOLUME_ALERT:
            volume_status = "成交量放大"

        else:
            volume_status = "量能正常"

        volume_text = (
            f"{volume_status}\n"
            f"目前累計量：{volume_data['current_volume']:,}\n"
            f"過去同時段平均：{volume_data['average_volume']:,.0f}\n"
            f"成交量倍率：{ratio:.2f}倍\n"
            f"比較時間：{volume_data['comparison_time']}\n"
            f"比較天數：{volume_data['sample_count']}天"
        )

    else:
        volume_text = "成交量資料暫時無法比較"

    rsi_text = (
        f"{data['rsi']:.2f}"
        if data["rsi"] is not None
        else "無資料"
    )

    reasons_text = "\n".join(
        f"・{reason}" for reason in reasons
    )

    settings = PRICE_ALERTS.get(
        symbol,
        {"target": None, "stop": None}
    )

    target_text = (
        format_price(settings["target"])
        if settings["target"] is not None
        else "未設定"
    )

    stop_text = (
        format_price(settings["stop"])
        if settings["stop"] is not None
        else "未設定"
    )

    return (
        f"【{name}（{symbol}）】\n"
        f"目前價格：{format_price(data['price'])}\n"
        f"前一收盤：{format_price(data['previous_close'])}\n"
        f"漲跌：{data['change']:+.2f} "
        f"（{change_percent:+.2f}%）\n"
        f"漲跌幅狀態：{movement}\n"
        f"MA5：{format_price(data['ma5'])}\n"
        f"MA20：{format_price(data['ma20'])}\n"
        f"MA60：{format_price(data['ma60'])}\n"
        f"RSI(14)：{rsi_text}\n"
        f"觀察訊號：{signal}\n"
        f"判斷原因：\n{reasons_text}\n"
        f"目標價：{target_text}\n"
        f"下跌警戒價：{stop_text}\n"
        f"盤中成交量：\n{volume_text}"
    )


# ==================================================
# 主程式
# ==================================================

def main():
    state = load_state()

    report_time = datetime.now(TAIPEI).strftime(
        "%Y-%m-%d %H:%M"
    )

    messages = [
        "台股每日監控通知",
        f"更新時間：{report_time}",
        "一般漲跌幅警示：±2%",
        "大幅漲跌幅警示：±5%",
        "成交量警示：1.5倍／2倍",
        "------------------------------",
    ]

    triggered_alerts = []
    successful_results = []

    success_count = 0
    error_count = 0

    for symbol, name in STOCKS.items():
        try:
            daily_data = get_daily_data(symbol)

            try:
                volume_data = get_intraday_volume(symbol)

            except Exception as error:
                print(
                    f"{symbol} 成交量資料取得失敗：{error}"
                )
                volume_data = None

            signal, reasons = get_signal(daily_data)

            successful_results.append({
                "symbol": symbol,
                "name": name,
                "data": daily_data,
                "volume": volume_data,
                "signal": signal,
                "reasons": reasons,
            })

            messages.append(
                build_stock_message(
                    symbol,
                    name,
                    daily_data,
                    volume_data
                )
            )

            new_alerts = check_price_alerts(
                symbol,
                name,
                daily_data,
                state
            )

            for alert in new_alerts:
                triggered_alerts.append(
                    f"【{name}（{symbol}）】\n"
                    f"目前價格："
                    f"{format_price(daily_data['price'])}\n"
                    f"{alert}"
                )

            # 成交量 1.5 倍警示
            if volume_data:
                ratio = volume_data["ratio"]

                check_event(
                    state,
                    f"{symbol}_volume_15",
                    ratio >= VOLUME_ALERT,
                    ratio < VOLUME_ALERT,
                    f"成交量放大：{ratio:.2f}倍",
                    triggered_alerts
                )

                # 成交量 2 倍警示
                check_event(
                    state,
                    f"{symbol}_volume_20",
                    ratio >= VOLUME_EXTREME,
                    ratio < VOLUME_EXTREME,
                    f"成交量嚴重異常：{ratio:.2f}倍",
                    triggered_alerts
                )

            success_count += 1

        except Exception as error:
            error_count += 1

            print(f"{symbol} 資料取得失敗：{error}")

            messages.append(
                f"【{name}（{symbol}）】\n"
                f"資料取得失敗：{error}"
            )

        time.sleep(0.5)

    # 插入每日市場總覽
    market_summary = build_market_summary(
        successful_results
    )

    messages.insert(
        5,
        market_summary
    )

    messages.append("------------------------------")
    messages.append(
        f"成功：{success_count}檔｜失敗：{error_count}檔"
    )

    # 傳送每日完整報告
    send_long_message("\n\n".join(messages))

    # 傳送新觸發的警示
    if triggered_alerts:
        alert_message = (
            "台股異常警示通知\n"
            f"更新時間：{report_time}\n"
            "------------------------------\n\n"
            + "\n\n".join(triggered_alerts)
        )

        send_long_message(alert_message)

    # 保存警示狀態
    save_state(state)

    print("台股通知執行完成")
    print(f"成功：{success_count}檔")
    print(f"失敗：{error_count}檔")
    print(f"新增警示：{len(triggered_alerts)}則")


if __name__ == "__main__":
    main()
