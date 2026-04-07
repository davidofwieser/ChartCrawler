import json
import pandas as pd
import streamlit as st
import plotly.express as px
from datetime import datetime

# ---------------------------
# LOAD DATA
# ---------------------------

with open("stats_2026-04-07.json") as f:
    raw = json.load(f)

records = list(raw["_default"].values())

# ---------------------------
# DATAFRAME
# ---------------------------

data = []

for r in records:
    ts = r["ts"]
    ticker = r["ticker"]

    dt = datetime.fromtimestamp(ts)
    minute = dt.strftime("%H:%M")

    spread = r.get("spread_max")

    data.append({
        "time": minute,
        "ticker": ticker,
        "changes": r["changes"],
        "spread": spread,
        "price_delta": r["price_end"] - r["price_start"]
    })

df = pd.DataFrame(data)

# ---------------------------
# AGGREGATION (pro minute)
# ---------------------------

df_changes = (
    df.groupby(["time", "ticker"])["changes"]
    .sum()
    .reset_index()
)

df_total = (
    df_changes.groupby("time")["changes"]
    .sum()
    .reset_index()
)

df_total["ticker"] = "TOTAL"

df_changes = pd.concat([df_changes, df_total])

df_spread = (
    df.groupby(["time", "ticker"])["spread"]
    .mean()
    .reset_index()
)

df_price = (
    df.groupby(["time", "ticker"])["price_delta"]
    .sum()
    .reset_index()
)

df_price_total = (
    df_price.groupby("time")["price_delta"]
    .sum()
    .reset_index()
)

df_price_total["ticker"] = "TOTAL"

df_price = pd.concat([df_price, df_price_total])

# ---------------------------
# UI
# ---------------------------

st.set_page_config(layout="wide")

st.title("📊 Market Activity Dashboard")

# ---------------------------
# FILTER
# ---------------------------

tickers = sorted(df["ticker"].unique())
tickers.append("TOTAL")

selected = st.multiselect(
    "Select Tickers",
    tickers,
    default=tickers[:5] + ["TOTAL"]
)

df_changes = df_changes[df_changes["ticker"].isin(selected)]
df_spread = df_spread[df_spread["ticker"].isin(selected)]

# ---------------------------
# CHANGES CHART
# ---------------------------

st.subheader("Changes per Minute")

fig1 = px.line(
    df_changes,
    x="time",
    y="changes",
    color="ticker"
)

# 🔥 TOTAL hervorheben
for trace in fig1.data:
    if trace.name == "TOTAL":
        trace.line.width = 4

st.plotly_chart(fig1, use_container_width=True)

# ---------------------------
# SPREAD CHART
# ---------------------------

st.subheader("Spread per Minute")

fig2 = px.line(
    df_spread,
    x="time",
    y="spread",
    color="ticker"
)

st.plotly_chart(fig2, use_container_width=True)


# ---------------------------
# PRICE CHART
# ---------------------------

st.subheader("Price Direction (Delta)")

fig3 = px.line(
    df_price,
    x="time",
    y="price_delta",
    color="ticker"
)

# TOTAL hervorheben
for trace in fig3.data:
    if trace.name == "TOTAL":
        trace.line.width = 4

st.plotly_chart(fig3, use_container_width=True)