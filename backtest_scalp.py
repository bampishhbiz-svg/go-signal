"""Backtest logik scalp 5m (60 hari terakhir) - banding sistem LAMA vs BARU.
python backtest_scalp.py            -> docs/data/backtest.json

Andaian:
- Signal dinilai pada tutup candle 5m, masuk pada OPEN candle seterusnya.
- Cut loss / target dari ATR (sama macam live). Kalau candle sama kena dua-dua, dikira RUGI (konservatif).
- Keluar paksa pada tutup market (tiada pegang semalaman).
- Tiada kos broker/slippage. Universe = senarai saham hari ini (ada bias survivorship).
"""
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

import config as C
from indicators import add_indicators
from signals import score
from rules import evaluate
from universe import get_universe

OUT = Path(__file__).parent / "docs" / "data" / "backtest.json"
MOOD = ["SPY", "QQQ", "IWM"]
COOLDOWN_BARS = 6


def dl(tickers, interval, period):
    df = yf.download(tickers, period=period, interval=interval, group_by="ticker",
                     auto_adjust=True, progress=False, threads=True, prepost=False)
    out = {}
    for t in tickers:
        try:
            d = df[t][["Open", "High", "Low", "Close", "Volume"]].dropna()
        except KeyError:
            continue
        if len(d):
            if d.index.tz is None:
                d = d.tz_localize("UTC")
            out[t] = d.tz_convert("America/New_York")
    return out


def trend_up(d, minutes):
    """Bool siri 'trend naik' yang hanya diketahui selepas candle tutup (elak lookahead)."""
    s = add_indicators(d)
    up = (s["Close"] > s["ma_slow"]) | (s["ma_fast"] > s["ma_slow"])
    up.index = up.index + pd.Timedelta(minutes=minutes)
    return up.rename("up").to_frame()


def prep(t, d5, d15, d60, dd, mood_s):
    s = score(add_indicators(d5))
    day = s.index.date
    tp = (s["High"] + s["Low"] + s["Close"]) / 3
    s["vwap"] = (tp * s["Volume"]).groupby(day).cumsum() / s["Volume"].groupby(day).cumsum().replace(0, np.nan)
    s["hod"] = s["High"].groupby(day).cummax()
    s["cumvol"] = s["Volume"].groupby(day).cumsum()
    # daily: prev close & purata volume 20 hari SEBELUM hari ini
    dd = dd.copy()
    dd["prev_close"] = dd["Close"].shift(1)
    dd["avg_vol"] = dd["Volume"].shift(1).rolling(20).mean()
    dmap = {i.date(): (r.prev_close, r.avg_vol) for i, r in dd.iterrows()}
    s["prev_close"] = [dmap.get(x, (np.nan, np.nan))[0] for x in day]
    s["avg_vol"] = [dmap.get(x, (np.nan, np.nan))[1] for x in day]
    open_t = s.index.normalize() + pd.Timedelta(hours=9, minutes=30)
    s["mins_open"] = (s.index - open_t).total_seconds() / 60 + 5  # pada tutup candle
    frac = np.clip(s["mins_open"] / 390, 0.05, 1.0)
    s["rvol"] = s["cumvol"] / (s["avg_vol"] * frac)
    s["chg_day"] = (s["Close"] / s["prev_close"] - 1) * 100
    s = s.sort_index()
    for name, src, mins in (("up_15m", d15, 15), ("up_1h", d60, 60)):
        if src is None or len(src) < 60:
            s[name] = False
            continue
        u = trend_up(src, mins).sort_index()
        s = pd.merge_asof(s, u, left_index=True, right_index=True, direction="backward").rename(columns={"up": name})
        s[name] = s[name].fillna(False).astype(bool)
    s = pd.merge_asof(s, mood_s.rename("mood").to_frame().sort_index(), left_index=True, right_index=True,
                      direction="backward")
    return s


def simulate(t, s, strict, skip=None, target_r=None):
    tr_mult = C.TARGET_R if target_r is None else target_r
    trades, i, n = [], 0, len(s)
    idx = s.index
    days = idx.date
    cool_until = -1
    while i < n - 1:
        r = s.iloc[i]
        if i <= cool_until or np.isnan(r["atr"]) or np.isnan(r["ma_slow"]) or np.isnan(r["prev_close"]):
            i += 1
            continue
        x = {"price": r["Close"], "vwap": None if np.isnan(r["vwap"]) else r["vwap"], "ma_fast": r["ma_fast"],
             "ma_slow": r["ma_slow"], "rsi": r["rsi"], "macd_hist": r["macd_hist"], "atr": r["atr"],
             "rvol": r["rvol"], "chg_day": r["chg_day"], "hod": r["hod"], "signal": r["signal"],
             "up_15m": bool(r["up_15m"]), "up_1h": bool(r["up_1h"]), "mins_open": r["mins_open"],
             "mood": 0 if np.isnan(r["mood"]) else r["mood"]}
        ok, conf, why, lv = evaluate(x, strict=strict, skip=skip)
        if not ok or days[i + 1] != days[i]:
            i += 1
            continue
        # masuk pada open candle seterusnya
        j = i + 1
        entry = s["Open"].iloc[j]
        risk = lv["risk"]
        stop, target = entry - risk, entry + tr_mult * risk
        res, k = None, j
        while k < n and days[k] == days[i]:
            lo, hi = s["Low"].iloc[k], s["High"].iloc[k]
            if lo <= stop:
                fill = min(stop, s["Open"].iloc[k]) if k > j else stop
                res = ((fill - entry) / risk, "CL")
                break
            if hi >= target:
                res = (tr_mult, "TP")
                break
            k += 1
        if res is None:
            k = min(k, n) - 1
            res = ((s["Close"].iloc[k] - entry) / risk, "EOD")
        base_why = evaluate(x, strict=True, skip=set())[2] if not strict else []
        trades.append({"ticker": t, "masa": str(idx[i]), "entry": round(entry, 4), "R": round(res[0], 3),
                       "keluar": res[1], "sekatan_baru": base_why})
        cool_until = k + COOLDOWN_BARS
        i = k + 1
    return trades


def stats(tr):
    if not tr:
        return {"trade": 0}
    R = np.array([t["R"] for t in tr])
    wins = R > 0
    days = len({t["masa"][:10] for t in tr})
    return {
        "trade": int(len(R)), "hari": days, "trade_sehari": round(len(R) / max(days, 1), 1),
        "menang%": round(float(wins.mean() * 100), 1),
        "purata_R": round(float(R.mean()), 3),
        "jumlah_R": round(float(R.sum()), 1),
        "TP%": round(sum(t["keluar"] == "TP" for t in tr) / len(tr) * 100, 1),
        "CL%": round(sum(t["keluar"] == "CL" for t in tr) / len(tr) * 100, 1),
        "EOD%": round(sum(t["keluar"] == "EOD" for t in tr) / len(tr) * 100, 1),
        "profit_factor": round(float(R[wins].sum() / max(-R[~wins].sum(), 1e-9)), 2),
        "max_rugi_berturut": int(max((len(list(g)) for k, g in __import__("itertools").groupby(wins) if not k), default=0)),
    }


def main():
    tickers = [u["ticker"] for u in get_universe()]
    if len(sys.argv) > 1:
        tickers = sys.argv[1:]
    print(f"[bt] {len(tickers)} saham")
    d5 = dl(tickers + MOOD, "5m", "60d")
    d15 = dl(tickers, "15m", "60d")
    d60 = dl(tickers, "1h", "730d")
    dd = dl(tickers + MOOD, "1d", "1y")

    # mood: purata % ubah SPY/QQQ/IWM berbanding tutup semalam, pada setiap candle 5m
    parts = []
    for m in MOOD:
        if m in d5 and m in dd:
            pc = dd[m]["Close"].shift(1)
            pcm = {i.date(): v for i, v in pc.items()}
            x = d5[m]["Close"]
            parts.append((x / pd.Series([pcm.get(i.date(), np.nan) for i in x.index], index=x.index) - 1) * 100)
    mood_s = pd.concat(parts, axis=1).mean(axis=1) if parts else pd.Series(dtype=float)

    prepped = {}
    for t in tickers:
        if t not in d5 or t not in dd:
            continue
        try:
            prepped[t] = prep(t, d5[t], d15.get(t), d60.get(t), dd[t], mood_s)
        except Exception as e:
            print(f"[bt] {t}: {e}")

    def run(strict, skip=None, target_r=None):
        out = []
        for t, s in prepped.items():
            out += simulate(t, s, strict, skip=skip, target_r=target_r)
        return out

    lama = run(False, skip=set())
    baru = run(True, skip=set())
    base = stats(baru)
    # ablation: matikan satu penapis setiap kali
    ablasi = []
    for k in C.RULE_KEYS:
        st = stats(run(True, skip={k}))
        ablasi.append({"tanpa": k, **st, "beza_R": round(st.get("purata_R", 0) - base.get("purata_R", 0), 3)})
    drop = [a["tanpa"] for a in ablasi if a["beza_R"] > 0.01 and a.get("trade", 0) >= 30]
    tuned = run(True, skip=set(drop))
    varian = {f"TP {r}R": stats(run(True, skip=set(drop), target_r=r)) for r in (1.5, 2.0, 3.0)}
    print("[bt] cadangan matikan:", drop)

    # kesan setiap penapis: trade LAMA yang akan disekat oleh penapis X, berapa purata R dia?
    impact = defaultdict(list)
    for tr in lama:
        for w in tr["sekatan_baru"]:
            key = w.split("(")[0].split(" hari ni")[0].strip()
            key = "Dekat high hari" if key.startswith("Terlalu dekat high") else key
            key = "Dah naik banyak hari ni" if key.startswith("Dah naik") else key
            key = "RSI terlalu tinggi" if key.startswith("RSI") else key
            key = "Market lemah" if key.startswith("Market lemah") else key
            key = "Syarat tak cukup" if key.startswith("Cuma") else key
            impact[key].append(tr["R"])
    kesan = sorted([{"penapis": k, "trade_disekat": len(v), "purata_R_disekat": round(float(np.mean(v)), 3),
                     "menang%_disekat": round(float(np.mean(np.array(v) > 0) * 100), 1)}
                    for k, v in impact.items()], key=lambda r: r["purata_R_disekat"])

    res = {"dijana": datetime.now(timezone.utc).isoformat(timespec="minutes"),
           "saham": len(tickers), "lama": stats(lama), "baru_semua_penapis": base, "baru": stats(tuned),
           "penapis_dimatikan": drop, "ablasi": ablasi, "varian_target": varian, "kesan_penapis": kesan,
           "contoh_baru": baru[-15:]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print(json.dumps({k: res[k] for k in ("lama", "baru_semua_penapis", "baru", "penapis_dimatikan", "ablasi", "varian_target")}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
