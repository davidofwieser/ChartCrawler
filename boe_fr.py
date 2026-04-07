import time
import requests
from playwright.sync_api import sync_playwright
from tinydb import TinyDB
from datetime import date

# -------------------------------
# URLs
# -------------------------------

DAX_URL = "https://live.deutsche-boerse.com/aktien/realtime-quotes/DE0008469008"
NASDAQ_URL = "https://finance.yahoo.com/quote/%5EIXIC/"
DOW_URL = "https://finance.yahoo.com/quote/%5EDJI/"
BTC_URL = "https://finance.yahoo.com/quote/BTC-USD/"

# -------------------------------
# CONFIG
# -------------------------------

CHECK_INTERVAL = 0.5   # 🔥 öfter abfragen → mehr Daten
MEASURE_WINDOW = 60
REFRESH_INTERVAL = 300

db = TinyDB(f"stats_{date.today()}.json")

# -------------------------------
# HELPERS
# -------------------------------

def extract_row_data(row):
    cells = row.locator(".widget-table-cell")
    return [cells.nth(i).text_content().strip() for i in range(cells.count())]


def handle_cookie_boerse(page):
    try:
        page.locator("#cookie-hint-btn-decline").click(timeout=3000)
    except:
        pass


def handle_cookie_yahoo(page):
    try:
        page.wait_for_timeout(1500)
        buttons = ["Reject all", "Reject", "Ablehnen", "Decline", "Accept"]

        for b in buttons:
            btn = page.get_by_role("button", name=b)
            if btn.count() > 0:
                btn.first.click(timeout=3000)
                return
    except:
        pass


def get_btc_price(page):
    try:
        el = page.locator('[data-testid="qsp-price"]')
        text = el.first.text_content()
        return float(text.replace(",", ""))
    except:
        return None


def get_binance_btc():
    try:
        url = "https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT"
        r = requests.get(url, timeout=1)
        return float(r.json()["price"])
    except:
        return None



THRESHOLDS = {
    "BTC_BINANCE": 5,
    "BTC_YAHOO": 5,
    "NASDAQ": 1,
    "DOW": 1,
    # DAX → kein Filter!
}


# 🔥 zentrale Tracking-Funktion
def track_price(minute_data, symbol, old_price, new_price):
    if old_price is None or new_price is None:
        return

    # 🔥 individueller Threshold
    threshold = THRESHOLDS.get(symbol, 0)

    if abs(new_price - old_price) < threshold:
        return

    if symbol not in minute_data:
        minute_data[symbol] = {}

    if "price" not in minute_data[symbol]:
        minute_data[symbol]["price"] = {
            "start": old_price,
            "end": new_price,
            "min": new_price,
            "max": new_price,
            "changes": 0
        }

    data = minute_data[symbol]["price"]

    data["changes"] += 1
    data["end"] = new_price

    if new_price < data["min"]:
        data["min"] = new_price
    if new_price > data["max"]:
        data["max"] = new_price


def track_value(minute_data, symbol, key, old_value, new_value,
                old_bid=None, new_bid=None,
                old_ask=None, new_ask=None):

    if old_value is None or new_value is None:
        return

    threshold = THRESHOLDS.get(symbol, 0)

    if abs(new_value - old_value) < threshold:
        return

    if symbol not in minute_data:
        minute_data[symbol] = {}

    if key not in minute_data[symbol]:
        minute_data[symbol][key] = {
            "start": old_value,
            "end": new_value,
            "min": new_value,
            "max": new_value,
            "changes": 0,

            # 🔥 bid/ask integriert
            "bid_start": old_bid,
            "bid_end": new_bid,
            "bid_min": new_bid,
            "bid_max": new_bid,

            "ask_start": old_ask,
            "ask_end": new_ask,
            "ask_min": new_ask,
            "ask_max": new_ask,

            "spread_min": None,
            "spread_max": None,
        }

    data = minute_data[symbol][key]

    data["changes"] += 1
    data["end"] = new_value

    if new_value < data["min"]:
        data["min"] = new_value
    if new_value > data["max"]:
        data["max"] = new_value

    # 🔥 BID
    if new_bid is not None:
        data["bid_end"] = new_bid
        if data["bid_min"] is None or new_bid < data["bid_min"]:
            data["bid_min"] = new_bid
        if data["bid_max"] is None or new_bid > data["bid_max"]:
            data["bid_max"] = new_bid

    # 🔥 ASK
    if new_ask is not None:
        data["ask_end"] = new_ask
        if data["ask_min"] is None or new_ask < data["ask_min"]:
            data["ask_min"] = new_ask
        if data["ask_max"] is None or new_ask > data["ask_max"]:
            data["ask_max"] = new_ask

    # 🔥 SPREAD
    if new_bid is not None and new_ask is not None:
        spread = new_ask - new_bid

        if data["spread_min"] is None or spread < data["spread_min"]:
            data["spread_min"] = spread
        if data["spread_max"] is None or spread > data["spread_max"]:
            data["spread_max"] = spread


# -------------------------------
# MAIN
# -------------------------------

def main():
    with sync_playwright() as p:

        browser_dax = p.chromium.launch(headless=False)
        browser_nasdaq = p.chromium.launch(headless=False)
        browser_dow = p.chromium.launch(headless=False)
        browser_btc = p.chromium.launch(headless=False)

        page_dax = browser_dax.new_page()
        page_nasdaq = browser_nasdaq.new_page()
        page_dow = browser_dow.new_page()
        page_btc = browser_btc.new_page()

        page_dax.goto(DAX_URL)
        handle_cookie_boerse(page_dax)
        page_dax.wait_for_selector("tr.widget-table-row")

        page_nasdaq.goto(NASDAQ_URL)
        handle_cookie_yahoo(page_nasdaq)

        page_dow.goto(DOW_URL)
        handle_cookie_yahoo(page_dow)

        page_btc.goto(BTC_URL)
        handle_cookie_yahoo(page_btc)

        # -------------------------------
        # STATE
        # -------------------------------

        last_state = {}
        minute_data = {}

        nasdaq_last = None
        dow_last = None
        btc_last = None
        binance_last = None

        window_start = time.time()
        refresh_start = time.time()

        # -------------------------------
        # LOOP
        # -------------------------------

        while True:
            loop_start = time.time()

            # REFRESH
            if time.time() - refresh_start >= REFRESH_INTERVAL:
                page_dax.goto(DAX_URL)
                handle_cookie_boerse(page_dax)
                page_dax.wait_for_selector("tr.widget-table-row")

                page_nasdaq.goto(NASDAQ_URL)
                handle_cookie_yahoo(page_nasdaq)

                page_dow.goto(DOW_URL)
                handle_cookie_yahoo(page_dow)

                page_btc.goto(BTC_URL)
                handle_cookie_yahoo(page_btc)

                refresh_start = time.time()

            # -------------------------------
            # DAX TRACKING
            # -------------------------------

            rows = page_dax.locator("tr.widget-table-row")

            for i in range(rows.count()):
                row = rows.nth(i)

                try:
                    ticker = row.locator("td").first.text_content().strip()
                except:
                    continue

                current_values = extract_row_data(row)

                if ticker not in last_state:
                    last_state[ticker] = current_values
                    continue

                old_values = last_state[ticker]

                # -------------------------------
                # 🔥 GELD / BRIEF TRACKING
                # -------------------------------
                try:
                    old_price = float(old_values[1].replace(",", "."))
                    new_price = float(current_values[1].replace(",", "."))

                    old_bid = float(old_values[5].replace(",", "."))
                    new_bid = float(current_values[5].replace(",", "."))

                    old_ask = float(old_values[6].replace(",", "."))
                    new_ask = float(current_values[6].replace(",", "."))

                    # 🔥 CHANGE DETECTION (das ist der Schlüssel!)
                    changed = (
                        old_price != new_price or
                        old_bid != new_bid or
                        old_ask != new_ask
                    )

                    if changed:
                        if ticker not in minute_data:
                            minute_data[ticker] = {}

                        if "price" not in minute_data[ticker]:
                            minute_data[ticker]["price"] = {
                                "start": old_price,
                                "end": new_price,
                                "min": new_price,
                                "max": new_price,
                                "changes": 0,

                                "bid_start": old_bid,
                                "bid_end": new_bid,
                                "bid_min": new_bid,
                                "bid_max": new_bid,

                                "ask_start": old_ask,
                                "ask_end": new_ask,
                                "ask_min": new_ask,
                                "ask_max": new_ask,

                                "spread_min": None,
                                "spread_max": None,
                            }

                        # 🔥 IMMER erhöhen wenn irgendwas geändert hat
                        minute_data[ticker]["price"]["changes"] += 1

                        # 🔥 jetzt normale Verarbeitung
                        track_value(
                            minute_data,
                            ticker,
                            "price",
                            old_price,
                            new_price,
                            old_bid=old_bid,
                            new_bid=new_bid,
                            old_ask=old_ask,
                            new_ask=new_ask
                        )

                except:
                    pass                

                last_state[ticker] = current_values

            # -------------------------------
            # YAHOO TRACKING
            # -------------------------------

            nasdaq_price = get_btc_price(page_nasdaq)
            dow_price = get_btc_price(page_dow)
            btc_price = get_btc_price(page_btc)

            track_price(minute_data, "NASDAQ", nasdaq_last, nasdaq_price)
            track_price(minute_data, "DOW", dow_last, dow_price)
            track_price(minute_data, "BTC_YAHOO", btc_last, btc_price)

            nasdaq_last = nasdaq_price
            dow_last = dow_price
            btc_last = btc_price

            # -------------------------------
            # 🔥 BINANCE TRACKING
            # -------------------------------

            binance_price = get_binance_btc()

            track_price(minute_data, "BTC_BINANCE", binance_last, binance_price)

            if binance_last is not None and binance_price != binance_last:
                print(f"🔥 BINANCE BTC: {binance_last} → {binance_price}")

            binance_last = binance_price

            # -------------------------------
            # MINUTE SAVE
            # -------------------------------

            if time.time() - window_start >= MEASURE_WINDOW:
                print("\n📊 Minuten-Auswertung:")

                ts = int(time.time())

                for ticker, data in minute_data.items():

                    price = data.get("price", {})

                    record = {
                        "ts": ts,
                        "ticker": ticker,

                        # PRICE
                        "price_start": price.get("start"),
                        "price_end": price.get("end"),
                        "price_min": price.get("min"),
                        "price_max": price.get("max"),

                        # BID
                        "bid_start": price.get("bid_start"),
                        "bid_end": price.get("bid_end"),
                        "bid_min": price.get("bid_min"),
                        "bid_max": price.get("bid_max"),

                        # ASK
                        "ask_start": price.get("ask_start"),
                        "ask_end": price.get("ask_end"),
                        "ask_min": price.get("ask_min"),
                        "ask_max": price.get("ask_max"),

                        # SPREAD
                        "spread_min": price.get("spread_min"),
                        "spread_max": price.get("spread_max"),

                        "changes": price.get("changes", 0)
                    }

                    db.insert(record)

                    # optional debug output
                    spread_range = None
                    if price.get("spread_min") is not None and price.get("spread_max") is not None:
                        spread_range = round(price["spread_max"] - price["spread_min"], 2)

                    print(f"{ticker:15} | Δ={record['changes']:3} | spread_range={spread_range}")

                minute_data = {}
                window_start = time.time()

            # Timing
            elapsed = time.time() - loop_start
            time.sleep(max(0, CHECK_INTERVAL - elapsed))


if __name__ == "__main__":
    main()