import time
import random
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


# ---------------------------------
# Konfiguration
# ---------------------------------

DOW_TICKERS = [
    "MMM" , "AXP", "AMGN", "AMZN", "AAPL", "BA", "CAT", "CVX", "CSCO", "KO",
    "DIS", "GS", "HD", "HON", "IBM", "JNJ", "JPM", "MCD", "MRK", "MSFT",
    "NKE", "NVDA", "PG", "CRM", "SHW", "TRV", "UNH", "VZ", "V", "WMT"
]

CHART_CONFIGS = [
    {"name": "1d_5m", "range": "1d", "interval": "5m"},
   # {"name": "5d_15m", "range": "5d", "interval": "15m"},
   # {"name": "1mo_1d", "range": "1mo", "interval": "1d"},
   # {"name": "6mo_1d", "range": "6mo", "interval": "1d"},
   # {"name": "1y", "range": "1y", "interval": "1d"},
   # {"name": "5y", "range": "5y", "interval": "1wk"},
   # {"name": "all", "range": "max", "interval": "1mo"},
]

TAB_IDS = {
  #  "1d": "tab-1d",
  #  "5d": "tab-5d",
  #  "1mo": "tab-1m",
  #  "6mo": "tab-6m",
  #  "ytd": "tab-YTD",
  #  "1y": "tab-1y",
  #  "5y": "tab-5y",
  #  "max": "tab-Max",
}

OUTPUT_DIR = Path("yahoo_finance_charts")

HEADLESS = False
VIEWPORT = {"width": 1600, "height": 1200}
DEVICE_SCALE_FACTOR = 2

MIN_SLEEP = 0.3
MAX_SLEEP = 0.8
JPEG_QUALITY = 50


# ---------------------------------
# Hilfsfunktionen
# ---------------------------------

def yahoo_chart_url(ticker: str, chart_range: str, interval: str) -> str:
    return (
        f"https://finance.yahoo.com/quote/{ticker}/chart/"
        f"?p={ticker}&range={chart_range}&interval={interval}"
    )


def safe_sleep():
    time.sleep(random.uniform(MIN_SLEEP, MAX_SLEEP))


def dismiss_common_popups(page):
    candidate_texts = [
        "Accept",
        "Accept all",
        "I agree",
        "Agree",
        "Alle akzeptieren",
        "Zustimmen",
    ]

    for text in candidate_texts:
        try:
            btn = page.get_by_role("button", name=text)
            if btn.count() > 0 and btn.first.is_visible():
                btn.first.click(timeout=2000)
                time.sleep(1.0)
                return
        except Exception:
            pass

    selectors = [
        "button[name='agree']",
        "[data-testid='consent-button']",
        "[aria-label='Close']",
        "button[title='Close']",
    ]

    for sel in selectors:
        try:
            loc = page.locator(sel)
            if loc.count() > 0 and loc.first.is_visible():
                loc.first.click(timeout=2000)
                time.sleep(0.8)
                return
        except Exception:
            pass


def click_range_tab(page, tab_id: str):
    btn = page.locator(f"button#{tab_id}")
    btn.wait_for(state="visible", timeout=10000)
    btn.scroll_into_view_if_needed()
    page.wait_for_timeout(500)

    try:
        btn.click(timeout=4000)
    except Exception:
        try:
            btn.click(force=True, timeout=4000)
        except Exception:
            btn.evaluate("(el) => el.click()")

    page.wait_for_function(
        f"""() => document.querySelector("button#{tab_id}")
        ?.getAttribute("aria-selected") === "true" """,
        timeout=10000,
    )
    page.wait_for_timeout(1800)


def set_interval_if_possible(page, chart_range: str):
    tab_id = TAB_IDS.get(chart_range.lower())
    if not tab_id:
        print(f"[WARN] Kein Tab-Mapping für Range: {chart_range}")
        return

    try:
        click_range_tab(page, tab_id)
        print(f"[INFO] Tab geklickt: {tab_id}")
    except Exception as e:
        print(f"[WARN] Tab-Klick fehlgeschlagen ({tab_id}): {e}")


def ensure_candle_chart(page):
    """
    Öffnet das Chart-Type-Menü und setzt den Typ auf 'candle', falls möglich.
    """
    try:
        menu_btn_candidates = [
            'button[aria-label="Chart Type"]',
            'button[title="Chart Type"]',
            'button[aria-haspopup="listbox"]',
        ]

        menu_btn = None
        for sel in menu_btn_candidates:
            loc = page.locator(sel)
            if loc.count() > 0 and loc.first.is_visible():
                menu_btn = loc.first
                break

        if menu_btn is None:
            print("[WARN] Chart-Type-Menübutton nicht gefunden")
            return

        menu_btn.scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        menu_btn.click(timeout=4000)

        candle_option = page.locator('[role="option"][data-value="candle"]')
        candle_option.wait_for(state="visible", timeout=5000)

        selected = candle_option.get_attribute("aria-selected")
        if selected == "true":
            print("[INFO] Candle ist bereits aktiv")
            try:
                page.keyboard.press("Escape")
            except Exception:
                pass
            page.wait_for_timeout(500)
            return

        try:
            candle_option.click(timeout=4000)
        except Exception:
            candle_option.evaluate("(el) => el.click()")

        page.wait_for_function(
            """() => {
                const el = document.querySelector('[role="option"][data-value="candle"]');
                return el && el.getAttribute('aria-selected') === 'true';
            }""",
            timeout=5000,
        )

        page.wait_for_timeout(1500)
        print("[INFO] Auf Candle umgeschaltet")

    except Exception as e:
        print(f"[WARN] Umschalten auf Candle fehlgeschlagen: {e}")


def get_chart_canvas(page):
    """
    Versucht das sichtbare Haupt-Canvas des Charts zu finden.
    """
    candidate_selectors = [
        '#interactive-2col-qsp-m canvas',
        '[data-testid="chart-container"] canvas',
        'canvas',
    ]

    for sel in candidate_selectors:
        try:
            loc = page.locator(sel)
            count = loc.count()
            for i in range(count):
                item = loc.nth(i)
                if not item.is_visible():
                    continue

                box = item.bounding_box()
                if not box:
                    continue

                # Nur sinnvolle Chart-Größe akzeptieren
                if box["width"] >= 500 and box["height"] >= 200:
                    return item
        except Exception:
            pass

    return None


def scroll_chart_into_view(page):
    try:
        canvas = get_chart_canvas(page)
        if canvas is None:
            print("[WARN] Kein Canvas zum Scrollen gefunden")
            return

        canvas.scroll_into_view_if_needed()
        page.wait_for_timeout(700)

        box = canvas.bounding_box()
        if not box:
            print("[WARN] Keine Bounding Box für Canvas gefunden")
            return

        # So scrollen, dass Controls + kompletter Chart gut sichtbar werden
        target_top = max(int(box["y"] - 180), 0)
        page.evaluate(f"window.scrollTo(0, {target_top});")
        page.wait_for_timeout(700)

        print(f"[INFO] Chart gescrollt auf y={box['y']}")

    except Exception as e:
        print(f"[WARN] Scroll fehlgeschlagen: {e}")


def get_chart_clip(page):
    """
    Liefert den relevanten Screenshot-Bereich:
    - Tabs
    - Candle / Controls
    - komplette Chartfläche
    - Preisachse rechts
    """
    try:
        tab_candidates = [
            "button#tab-1y",
            "button#tab-5y",
            "button#tab-Max",
            "button#tab-1d",
        ]

        tab_anchor = None
        for sel in tab_candidates:
            loc = page.locator(sel)
            if loc.count() > 0 and loc.first.is_visible():
                tab_anchor = loc.first
                break

        if tab_anchor is None:
            raise Exception("Kein Range-Tab sichtbar")

        tab_box = tab_anchor.bounding_box()
        if not tab_box:
            raise Exception("Range-Tab hat keine Bounding Box")

        candle_btn = page.locator("button:has-text('Candle')").first
        candle_box = None
        try:
            if candle_btn.count() > 0 and candle_btn.is_visible():
                candle_box = candle_btn.bounding_box()
        except Exception:
            candle_box = None

        canvas = get_chart_canvas(page)
        if canvas is None:
            raise Exception("Kein Chart-Canvas gefunden")

        canvas_box = canvas.bounding_box()
        if not canvas_box:
            raise Exception("Canvas hat keine Bounding Box")

        # obere Kante
        top_anchor_y = tab_box["y"]
        if candle_box:
            top_anchor_y = min(top_anchor_y, candle_box["y"])

        # linke Kante: etwas vor den Tabs
        x = max(min(tab_box["x"], canvas_box["x"]) - 20, 0)

        # obere Kante: etwas über Controls
        y = max(top_anchor_y - 30, 0)

        # rechte Kante: Preisachse komplett mitnehmen
        right = canvas_box["x"] + canvas_box["width"] + 40

        # untere Kante: leicht unter Chart
        bottom = canvas_box["y"] + canvas_box["height"] + 25

        clip = {
            "x": x,
            "y": y,
            "width": right - x,
            "height": bottom - y,
        }

        print(f"[INFO] Clip berechnet: {clip}")
        return clip

    except Exception as e:
        print(f"[WARN] get_chart_clip failed: {e}")
        return None


def capture_chart(page, ticker: str, config_name: str, output_path: Path):
    dismiss_common_popups(page)
    page.wait_for_timeout(1200)

    try:
        clip = get_chart_clip(page)
        if clip is None:
            raise Exception("Kein Clip berechnet")

        page.screenshot(
            path=str(output_path),
            clip=clip,
            type="jpeg",
            quality=JPEG_QUALITY
        )
        print(f"[OK] {ticker} - {config_name} -> {output_path}")

    except Exception as e:
        fallback = output_path.with_name(output_path.stem + "_fallback.jpg")
        page.screenshot(
            path=str(fallback),
            full_page=False,
            type="jpeg",
            quality=80
        )
        print(f"[WARN] Chart-Screenshot fehlgeschlagen ({e}), Fallback viewport: {fallback}")


# ---------------------------------
# Hauptprogramm
# ---------------------------------

def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=HEADLESS,
            slow_mo=20
        )

        context = browser.new_context(
            viewport=VIEWPORT,
            locale="en-US",
            device_scale_factor=DEVICE_SCALE_FACTOR
        )

        page = context.new_page()

        page.set_extra_http_headers({
            "Accept-Language": "en-US,en;q=0.9"
        })

        for ticker in DOW_TICKERS:
            ticker_dir = OUTPUT_DIR / ticker
            ticker_dir.mkdir(parents=True, exist_ok=True)

            for cfg in CHART_CONFIGS:
                url = yahoo_chart_url(ticker, cfg["range"], cfg["interval"])
                output_path = ticker_dir / f"{ticker}_{cfg['name']}.jpg"

                try:
                    print(f"[INFO] Öffne {url}")
                    page.goto(url, wait_until="domcontentloaded", timeout=45000)

                    dismiss_common_popups(page)
                    page.wait_for_timeout(2000)

                    try:
                        page.wait_for_load_state("networkidle", timeout=1000)
                    except Exception:
                        pass

                    ensure_candle_chart(page)
                    set_interval_if_possible(page, cfg["range"])
                    ensure_candle_chart(page)

                    scroll_chart_into_view(page)
                    capture_chart(page, ticker, cfg["name"], output_path)

                except PlaywrightTimeoutError:
                    print(f"[ERROR] Timeout bei {ticker} / {cfg['name']}")
                except Exception as e:
                    print(f"[ERROR] {ticker} / {cfg['name']}: {e}")

                safe_sleep()

        context.close()
        browser.close()


if __name__ == "__main__":
    main()