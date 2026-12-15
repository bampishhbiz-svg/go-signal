"""Backtest ringkas: beli bila BUY, jual bila SELL / stop loss / take profit.
python backtest.py            (semua watchlist)
python backtest.py 1155.KL    (satu saham)
"""
import sys
import pandas as pd
import config as C
from data import fetch
from indicators import add_indicators
from signals import score


def backtest(df: pd.DataFrame):
    df = score(add_indicators(df)).dropna(subset=["ma_trend"])
    trades, entry, entry_date = [], None, None
    for dt, row in df.iterrows():
        px = row["Close"]
        if entry is None:
            if row["signal"] == "BUY":
                entry, entry_date = px, dt
            continue
        ret = px / entry - 1
        why = None
        if ret <= -C.STOP_LOSS_PCT:
            why = "stop loss"
        elif ret >= C.TAKE_PROFIT_PCT:
            why = "take profit"
        elif row["signal"] == "SELL":
            why = "signal SELL"
        if why:
            trades.append({"masuk": entry_date.date(), "keluar": dt.date(),
                           "pulangan": ret - 2 * C.FEE_PCT, "sebab": why})
            entry = None
    if entry is not None:
        ret = df["Close"].iloc[-1] / entry - 1
        trades.append({"masuk": entry_date.date(), "keluar": df.index[-1].date(),
                       "pulangan": ret - 2 * C.FEE_PCT, "sebab": "masih pegang"})
    t = pd.DataFrame(trades)
    bh = df["Close"].iloc[-1] / df["Close"].iloc[0] - 1
    if t.empty:
        return t, {"trade": 0, "menang%": 0, "jumlah%": 0, "buy&hold%": round(float(bh) * 100, 1)}
    total = (1 + t["pulangan"]).prod() - 1
    summary = {
        "trade": len(t),
        "menang%": round(float((t["pulangan"] > 0).mean()) * 100, 1),
        "purata%": round(float(t["pulangan"].mean()) * 100, 2),
        "jumlah%": round(float(total) * 100, 1),
        "buy&hold%": round(float(bh) * 100, 1),
    }
    return t, summary


if __name__ == "__main__":
    tickers = sys.argv[1:] or C.WATCHLIST
    rows = []
    for tk in tickers:
        df = fetch(tk, period="5y")
        if len(df) < C.MA_TREND + 20:
            print(f"[skip] {tk}: data tak cukup")
            continue
        trades, s = backtest(df)
        rows.append({"ticker": tk, **s})
        if len(tickers) == 1 and not trades.empty:
            print(trades.to_string(index=False))
    print(pd.DataFrame(rows).to_string(index=False))
