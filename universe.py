"""Cari saham murah, volume tinggi, lulus saringan syariah asas. Cache sehari sekali."""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf
from yfinance import EquityQuery as Q

import config as C

CACHE = Path(__file__).parent / "docs" / "data" / "universe.json"


def screen_candidates(size=120):
    q = Q("and", [
        Q("eq", ["region", "us"]),
        Q("is-in", ["exchange", "NMS", "NYQ", "ASE", "NGM", "NCM"]),
        Q("btwn", ["intradayprice", C.MIN_PRICE, C.MAX_PRICE]),
        Q("gt", ["avgdailyvol3m", C.MIN_AVG_VOLUME]),
        Q("gt", ["intradaymarketcap", C.MIN_MARKET_CAP]),
    ])
    res = yf.screen(q, sortField="dayvolume", sortAsc=False, size=size)
    return [r["symbol"] for r in res.get("quotes", []) if r.get("quoteType") == "EQUITY"]


def shariah_check(info: dict):
    """Pulang (lulus: bool|None, nota: str). None = data tak cukup."""
    sector = info.get("sector") or ""
    industry = (info.get("industry") or "").lower()
    if sector in C.EXCLUDE_SECTORS or any(w in industry for w in C.EXCLUDE_INDUSTRY_WORDS):
        return False, f"aktiviti: {info.get('industry') or sector}"
    mcap = info.get("marketCap") or 0
    if not mcap:
        return None, "market cap tiada"
    debt = info.get("totalDebt") or 0
    cash = info.get("totalCash") or 0
    d, c = debt / mcap, cash / mcap
    if d >= C.DEBT_TO_MCAP_MAX:
        return False, f"hutang {d:.0%} > 33%"
    if c >= C.CASH_TO_MCAP_MAX:
        return False, f"tunai {c:.0%} > 33%"
    return True, f"hutang {d:.0%}, tunai {c:.0%}"


def build_universe():
    picks = []
    for sym in screen_candidates():
        try:
            info = yf.Ticker(sym).info
        except Exception as e:
            print(f"[universe] {sym}: {e}")
            continue
        ok, note = shariah_check(info)
        if ok:
            picks.append({"ticker": sym, "nama": info.get("shortName") or sym,
                          "sektor": info.get("sector") or "", "industri": info.get("industry") or "",
                          "syariah": note, "float": info.get("floatShares"),
                          "avg_vol": info.get("averageVolume")})
        if len(picks) >= C.UNIVERSE_SIZE:
            break
        time.sleep(0.15)
    return picks


def get_universe(force=False):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if CACHE.exists() and not force:
        u = json.loads(CACHE.read_text())
        if u.get("tarikh") == today and u.get("saham"):
            return u["saham"]
    try:
        saham = build_universe()
    except Exception as e:
        print(f"[universe] screener gagal: {e}")
        saham = []
    if not saham:  # fallback: guna cache lama atau watchlist
        if CACHE.exists():
            return json.loads(CACHE.read_text()).get("saham", [])
        return [{"ticker": t, "nama": C.NAMES.get(t, t), "sektor": "", "industri": "", "syariah": "senarai manual"}
                for t in C.WATCHLIST]
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps({"tarikh": today, "saham": saham}, ensure_ascii=False))
    print(f"[universe] {len(saham)} saham lulus")
    return saham


if __name__ == "__main__":
    for s in get_universe(force=True):
        print(s["ticker"], s["nama"], s["syariah"])
