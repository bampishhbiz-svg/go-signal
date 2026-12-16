"""Top Gainers halal: kaunter yang paling laju naik SEKARANG (pre-market / market buka / after-hours).

 - Market buka: screener Yahoo terus susun ikut % naik hari ini.
 - Pre-market / after-hours: Yahoo screener tak susun ikut % luar waktu, jadi kita ambil kolam besar
   saham $1-$20 (sampai ~1000), guna medan quote pre/post market kalau ada, kalau tak kira sendiri
   dari candle 5m (prepost).
 - Kemudian tapis syariah (cache 7 hari) dan pulang top N halal.
"""
import json
import time
from pathlib import Path

import pandas as pd
import yfinance as yf
from yfinance import EquityQuery as Q

import config as C
from universe import shariah_check

CACHE = Path(__file__).parent / "docs" / "data" / "shariah_cache.json"
EXCH = ["NMS", "NYQ", "ASE", "NGM", "NCM"]


def _ok_symbol(s):
    if not s or "." in s or "-" in s or "^" in s:
        return False
    return not (len(s) == 5 and s[-1] in "WRU")   # waran / rights / unit


def _screen(sort_field, size=250, offset=0, min_avgvol=None):
    parts = [
        Q("eq", ["region", "us"]),
        Q("is-in", ["exchange", *EXCH]),
        Q("btwn", ["intradayprice", C.GAINER_MIN_PRICE * 0.7, C.GAINER_MAX_PRICE * 1.3]),
        Q("gt", ["intradaymarketcap", C.GAINER_MIN_MCAP]),
    ]
    if min_avgvol:
        parts.append(Q("gt", ["avgdailyvol3m", min_avgvol]))
    try:
        res = yf.screen(Q("and", parts), sortField=sort_field, sortAsc=False, size=size, offset=offset)
    except Exception as e:
        print(f"[gainers] screen {sort_field}@{offset} gagal: {e}")
        return []
    return [r for r in res.get("quotes", []) if r.get("quoteType") == "EQUITY" and _ok_symbol(r.get("symbol"))]


def _ny(d):
    if d.index.tz is None:
        d = d.tz_localize("UTC")
    return d.tz_convert("America/New_York")


def ext_move(d5, base, sesi):
    """% naik luar waktu dari candle 5m, banding dengan harga tutup sesi biasa (base)."""
    if d5 is None or not len(d5) or not base:
        return None
    d = _ny(d5)
    day = d.index[-1].date()
    d = d[d.index.date == day]
    hm = d.index.hour * 100 + d.index.minute
    part = d[hm < 930] if sesi == "PRE" else d[hm >= 1600]
    if not len(part):
        return None
    px = float(part["Close"].iloc[-1])
    return {"harga": round(px, 4), "naik%": round((px / base - 1) * 100, 2), "vol": int(part["Volume"].sum()),
            "hi": round(float(part["High"].max()), 4), "asas": round(base, 4)}


def movers(sesi, download):
    """Senarai (sym, move) disusun ikut % naik sesi semasa."""
    out = []
    if sesi == "BUKA" or sesi not in ("PRE", "AFTER"):
        # Market buka (atau tutup: guna gainer hari dagangan terakhir)
        for r in _screen("percentchange", 200):
            px, chg, vol = r.get("regularMarketPrice"), r.get("regularMarketChangePercent"), r.get("regularMarketVolume")
            if px is None or chg is None:
                continue
            out.append((r["symbol"], {"harga": round(px, 4), "naik%": round(chg, 2), "vol": int(vol or 0),
                                      "hi": r.get("regularMarketDayHigh"), "asas": r.get("regularMarketPreviousClose")}))
    else:
        pool = {}
        for off in range(0, C.GAINER_POOL, 250):
            for r in _screen("dayvolume", 250, off, min_avgvol=C.GAINER_POOL_MIN_AVGVOL):
                if not r.get("symbol"):
                    continue
                pool.setdefault(r["symbol"], r)
        pk, ck = ("preMarketPrice", "preMarketChangePercent") if sesi == "PRE" else ("postMarketPrice", "postMarketChangePercent")
        tk = "preMarketTime" if sesi == "PRE" else "postMarketTime"
        fresh = lambda r: not r.get(tk) or time.time() - float(r[tk]) < 10 * 3600   # buang quote basi semalam
        have = {s: r for s, r in pool.items() if r.get(ck) is not None and r.get(pk) and fresh(r)}
        print(f"[gainers] kolam {len(pool)}, medan {ck} ada pada {len(have)}")
        # Volume 5m pre-market dari Yahoo selalunya 0, jadi tak boleh dipercayai: guna medan quote sahaja,
        # dan purata volume 3 bulan sebagai ukuran kecairan.
        for s, r in have.items():
            out.append((s, {"harga": round(r[pk], 4), "naik%": round(r[ck], 2), "vol": None, "hi": None,
                            "asas": r.get("regularMarketPrice"),
                            "avg_vol": r.get("averageDailyVolume3Month") or r.get("averageDailyVolume10Day")}))
    out.sort(key=lambda x: x[1]["naik%"], reverse=True)
    return out


def _load_cache():
    try:
        c = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    except Exception:
        c = {}
    now = time.time()
    return {k: v for k, v in c.items() if now - v.get("t", 0) < 7 * 86400}


def halal_info(sym, cache):
    if sym in cache:
        return cache[sym]
    try:
        info = yf.Ticker(sym).info
    except Exception as e:
        print(f"[gainers] info {sym}: {e}")
        return None
    if (info.get("quoteType") or "EQUITY") != "EQUITY":
        ok, note = False, "bukan saham biasa (ETF/dana)"
    else:
        ok, note = shariah_check(info)
    v = {"ok": ok, "nota": note, "nama": info.get("shortName") or sym, "sektor": info.get("sector") or "",
         "industri": info.get("industry") or "", "float": info.get("floatShares"), "t": time.time()}
    cache[sym] = v
    time.sleep(0.1)
    return v


def get_gainers(sesi, download, top=None):
    """Pulang senarai dict meta (format sama dengan universe) + medan 'gainer'."""
    top = top or C.GAINERS_TOP
    try:
        mv = movers(sesi, download)
    except Exception as e:
        print(f"[gainers] gagal: {e}")
        return []
    min_vol = C.GAINER_MIN_VOL_PRE if sesi in ("PRE", "AFTER") else C.GAINER_MIN_VOL
    mv = [(s, m) for s, m in mv
          if m["naik%"] >= C.GAINER_MIN_PCT and C.GAINER_MIN_PRICE <= m["harga"] <= C.GAINER_MAX_PRICE
          and (m["vol"] is None or m["vol"] >= min_vol)
          and (m.get("avg_vol") is None or m["avg_vol"] >= C.GAINER_POOL_MIN_AVGVOL)]
    cache = _load_cache()
    out, checked = [], 0
    for s, m in mv:
        if checked >= C.GAINERS_CHECK_MAX or len(out) >= top:
            break
        checked += 1
        h = halal_info(s, cache)
        if not h or h["ok"] is not True:
            print(f"[gainers] {s} {m['naik%']:+}% ditolak: {h and h['nota']}")
            continue
        out.append({"ticker": s, "nama": h["nama"], "sektor": h["sektor"], "industri": h["industri"],
                    "syariah": h["nota"], "float": h["float"], "gainer": {**m, "sesi": sesi}})
    try:
        CACHE.write_text(json.dumps(cache, ensure_ascii=False))
    except Exception:
        pass
    print(f"[gainers] {len(mv)} calon, {len(out)} halal: {[(g['ticker'], g['gainer']['naik%']) for g in out]}")
    return out
