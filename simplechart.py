import json
from datetime import datetime
from collections import defaultdict

import matplotlib.pyplot as plt

# ---------------------------
# LOAD DATA
# ---------------------------

with open("stats_2026-04-07.json") as f:
    raw = json.load(f)

records = list(raw["_default"].values())

# ---------------------------
# 1-MIN DATA
# ---------------------------

data_1m = defaultdict(lambda: defaultdict(int))
data_spread_1m = defaultdict(lambda: defaultdict(float))  # 🔥 NEU

for r in records:
    ts = r["ts"]
    ticker = r["ticker"]
    changes = r["changes"]

    dt = datetime.fromtimestamp(ts)
    minute = dt.strftime("%H:%M")

    data_1m[ticker][minute] += changes

    # 🔥 SPREAD hinzufügen
    spread = r.get("spread_max")
    if spread is not None:
        data_spread_1m[ticker][minute] = spread

all_minutes_1m = sorted({
    m for ticker_data in data_1m.values() for m in ticker_data
})

# ---------------------------
# 10-MIN DATA
# ---------------------------

data_10m = defaultdict(lambda: defaultdict(int))

for r in records:
    ts = r["ts"]
    ticker = r["ticker"]
    changes = r["changes"]

    dt = datetime.fromtimestamp(ts)

    # 🔥 auf 10-Minuten runden
    minute_block = (dt.minute // 10) * 10
    bucket = dt.replace(minute=minute_block, second=0)
    key = bucket.strftime("%H:%M")

    data_10m[ticker][key] += changes

all_minutes_10m = sorted({
    m for ticker_data in data_10m.values() for m in ticker_data
})

# ---------------------------
# PLOT
# ---------------------------

fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(12, 10), sharex=True)

# ---------------------------
# TOP: 1 MIN (CHANGES)
# ---------------------------

for ticker, ticker_data in data_1m.items():
    y = [ticker_data.get(m, 0) for m in all_minutes_1m]
    ax1.plot(all_minutes_1m, y, label=ticker)

ax1.set_title("Market Activity per Minute")
ax1.set_ylabel("Changes")
ax1.tick_params(axis="x", rotation=45)

# ---------------------------
# MIDDLE: 10 MIN (CHANGES)
# ---------------------------
"""
for ticker, ticker_data in data_10m.items():
    y = [ticker_data.get(m, 0) for m in all_minutes_10m]
    ax2.plot(all_minutes_10m, y, label=ticker)

ax2.set_title("Market Activity per 10 Minutes")
ax2.set_ylabel("Changes")
ax2.tick_params(axis="x", rotation=45)
"""
# ---------------------------
# BOTTOM: SPREAD
# ---------------------------

for ticker, ticker_data in data_spread_1m.items():
    y = [ticker_data.get(m, None) for m in all_minutes_1m]
    ax3.plot(all_minutes_1m, y, label=ticker)

ax3.set_title("Spread per Minute")
ax3.set_xlabel("Time")
ax3.set_ylabel("Spread")
ax3.tick_params(axis="x", rotation=45)

# ---------------------------
# LEGEND (nur einmal, rechts außen)
# ---------------------------

ax1.legend(loc="upper left", fontsize=8)

plt.subplots_adjust(
    left=0.05,
    right=0.98,
    top=0.95,
    bottom=0.08,
    hspace=0.3
)

# 🔥 Fenster maximieren
mng = plt.get_current_fig_manager()
mng.window.state("zoomed")

plt.show()