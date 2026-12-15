"""Scan harian: python scan.py   (atau: python scan.py AAPL 1155.KL)
Tambah --telegram untuk hantar hasil ke Telegram.
"""
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path
import pandas as pd
import config as C
from data import fetch
from indicators import add_indicators
from signals import score
from notify import format_signals, send_telegram
from universe import get_universe

DOCS = Path(__file__).parent / "docs"
NAMES = {}


def scan(tickers):
    rows = []
    for t in tickers:
        df = fetch(t)
        if len(df) < C.MA_TREND:
            print(f"[skip] {t}: data tak cukup ({len(df)} hari)")
            continue
        s = score(add_indicators(df))
        last = s.iloc[-1]
        rows.append({
            "ticker": t,
            "nama": NAMES.get(t, C.NAMES.get(t, t)),
            "tarikh": str(last.name.date()),
            "harga": round(float(last["Close"]), 3),
            "ubah%": round(float(last["Close"] / s["Close"].iloc[-2] - 1) * 100, 2),
            "signal": last["signal"],
            "skor": int(last["score"]),
            "rsi": round(float(last["rsi"]), 1),
            "sebab": last["reasons"],
            "sparkline": [round(float(x), 3) for x in s["Close"].tail(60)],
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values("skor", ascending=False)
    return out


def save_dashboard(res):
    DOCS.mkdir(exist_ok=True)
    payload = {"dikemaskini": datetime.now(timezone.utc).isoformat(timespec="minutes"),
               "saham": res.to_dict(orient="records")}
    (DOCS / "signals.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        tickers = args
    else:
        uni = get_universe()
        NAMES.update({u["ticker"]: u["nama"] for u in uni})
        tickers = [u["ticker"] for u in uni]
    res = scan(tickers)
    pd.set_option("display.width", 200, "display.max_colwidth", 80)
    if not res.empty:
        print(res.drop(columns=["sparkline"]).to_string(index=False))
    res.drop(columns=["sparkline"], errors="ignore").to_csv(f"signals_{date.today()}.csv", index=False)
    save_dashboard(res)
    if "--telegram" in sys.argv:
        send_telegram(format_signals(res, os.environ.get("DASHBOARD_URL", "")))
