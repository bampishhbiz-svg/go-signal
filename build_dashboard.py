"""Jana data dashboard scalping: saham murah + volume tinggi + saringan syariah,
multi timeframe, entry/cut loss, VWAP, setup checklist, nota, news BM, alert Telegram.
python build_dashboard.py            (biasa)
python build_dashboard.py --alert    (hantar alert Telegram untuk setup kuat)
Output: docs/data/summary.json + docs/data/<TICKER>.json
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

import config as C
from indicators import add_indicators
from signals import levels, score
from universe import get_universe
from gainers import get_gainers
import rules

OUT = Path(__file__).parent / "docs" / "data"
BARS = 150
NEWS_EVERY_MIN = 60
NEWS_PER_STOCK = 5
MOOD = ["SPY", "QQQ", "IWM"]

# timeframe -> (interval yfinance, period, resample)
TIMEFRAMES = {
    "1m": ("1m", "5d", False),
    "5m": ("5m", "1mo", False),
    "15m": ("15m", "1mo", False),
    "1j": ("1h", "6mo", False),
    "4j": ("1h", "1y", True),
    "1H": ("1d", "2y", False),
}


def download(tickers, interval, period, prepost=False):
    df = yf.download(tickers, period=period, interval=interval, group_by="ticker",
                     auto_adjust=True, progress=False, threads=True, prepost=prepost)
    out = {}
    for t in tickers:
        try:
            d = df[t] if isinstance(df.columns, pd.MultiIndex) else df
            d = d[["Open", "High", "Low", "Close", "Volume"]].dropna()
            if not d.empty:
                out[t] = d
        except KeyError:
            pass
    return out


def to_ny(d):
    if d.index.tz is None:
        d = d.tz_localize("UTC")
    return d.tz_convert("America/New_York")


def resample_4h(d):
    return to_ny(d).resample("4h", origin="start_day", offset="9h30min").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()


def _r(x, n=2):
    return None if x is None or x != x else round(float(x), n)


def vwap_series(d):
    """VWAP reset setiap hari (waktu New York)."""
    d = to_ny(d)
    tp = (d["High"] + d["Low"] + d["Close"]) / 3
    day = d.index.date
    pv = (tp * d["Volume"]).groupby(day).cumsum()
    vv = d["Volume"].groupby(day).cumsum().replace(0, float("nan"))
    return (pv / vv).reindex(d.index)


def analyse(d, intraday):
    s = score(add_indicators(d))
    if intraday:
        s["vwap"] = vwap_series(s).values
    last = s.iloc[-1]
    tail = s.tail(BARS)
    ts = [int(i.timestamp()) for i in tail.index]
    res = {
        "candles": [[t, _r(o, 4), _r(h, 4), _r(l, 4), _r(c, 4), int(v)] for t, o, h, l, c, v in
                    zip(ts, tail["Open"], tail["High"], tail["Low"], tail["Close"], tail["Volume"])],
        "ma_fast": [[t, _r(v, 4)] for t, v in zip(ts, tail["ma_fast"]) if v == v],
        "ma_slow": [[t, _r(v, 4)] for t, v in zip(ts, tail["ma_slow"]) if v == v],
        "signal": last["signal"],
        "skor": int(last["score"]),
        "sebab": last["reasons"],
        "rsi": _r(last["rsi"], 1),
        "atr": _r(last["atr"], 4),
        "macd_hist": _r(last["macd_hist"], 4),
        "harga": _r(last["Close"], 4),
        "tahap": levels(last),
        "atas_ma_slow": bool(last["Close"] > last["ma_slow"]) if last["ma_slow"] == last["ma_slow"] else None,
        "ma_naik": bool(last["ma_fast"] > last["ma_slow"]) if last["ma_slow"] == last["ma_slow"] else None,
    }
    if intraday:
        res["vwap"] = [[t, _r(v, 4)] for t, v in zip(ts, tail["vwap"]) if v == v]
        res["vwap_now"] = _r(last["vwap"], 4)
    return res


def day_stats(daily, intraday5):
    """Gap, RVOL, high/low hari ini."""
    out = {"gap%": None, "rvol": None, "hi": None, "lo": None, "ubah%": None, "vol_hari": None}
    if daily is None or len(daily) < 3:
        return out
    prev_close = float(daily["Close"].iloc[-2])
    today_open = float(daily["Open"].iloc[-1])
    avg_vol = float(daily["Volume"].iloc[-21:-1].mean())
    vol_today = float(daily["Volume"].iloc[-1])
    price = float(daily["Close"].iloc[-1])
    if intraday5 is not None and len(intraday5):
        price = float(intraday5["Close"].iloc[-1])
    # RVOL ikut masa: banding volume setakat ini dengan pecahan hari yang dah berlalu
    now_ny = pd.Timestamp.now(tz="America/New_York")
    open_t = now_ny.normalize() + pd.Timedelta(hours=9, minutes=30)
    frac = min(max((now_ny - open_t).total_seconds() / (6.5 * 3600), 0.05), 1.0)
    if daily.index[-1].date() != now_ny.date():
        frac = 1.0
    out.update({
        "gap%": round((today_open / prev_close - 1) * 100, 2),
        "rvol": round(vol_today / (avg_vol * frac), 2) if avg_vol else None,
        "hi": round(float(daily["High"].iloc[-1]), 4),
        "lo": round(float(daily["Low"].iloc[-1]), 4),
        "ubah%": round((price / prev_close - 1) * 100, 2),
        "vol_hari": int(vol_today),
        "harga": round(price, 4),
    })
    return out


def setup_checklist(tfs, stats):
    m = tfs.get(C.SETUP_TF) or {}
    h1 = tfs.get("1j") or {}
    rsi = m.get("rsi")
    checks = [
        ("Harga atas VWAP", m.get("vwap_now") is not None and m.get("harga", 0) > m["vwap_now"]),
        (f"MA20 atas MA50 ({C.SETUP_TF})", bool(m.get("ma_naik"))),
        ("RSI zon momentum (50-70)", rsi is not None and 50 <= rsi <= 70),
        ("Volume relatif >= 1.5x", (stats.get("rvol") or 0) >= 1.5),
        ("Trend 1 jam naik", bool(h1.get("atas_ma_slow")) or bool(h1.get("ma_naik"))),
        ("MACD positif", (m.get("macd_hist") or 0) > 0),
    ]
    ok = sum(1 for _, v in checks if v)
    return [{"syarat": k, "lulus": bool(v)} for k, v in checks], round(ok / len(checks), 2)


def make_notes(t, tfs, stats, conf, mood):
    """Nota nasihat ringkas (rule-based) dalam BM."""
    m = tfs.get(C.SETUP_TF) or {}
    lv = m.get("tahap") or {}
    n = []
    rsi = m.get("rsi")
    gap = stats.get("gap%")
    rvol = stats.get("rvol") or 0
    vw = m.get("vwap_now")
    px = m.get("harga")

    if conf >= 0.83:
        n.append(f"🔥 Setup kuat ({int(conf*100)}% syarat lulus). Calon scalp yang baik kalau harga kekal atas VWAP.")
    elif conf >= 0.5:
        n.append(f"⚖️ Setup sederhana ({int(conf*100)}%). Tunggu pengesahan: candle {C.SETUP_TF} tutup atas paras tinggi sebelum ni.")
    else:
        n.append(f"⛔ Setup lemah ({int(conf*100)}%). Lebih baik tunggu atau cari saham lain.")

    if vw and px:
        if px > vw:
            n.append(f"Harga {px:.2f} atas VWAP {vw:.2f}: pembeli pegang kawalan. Entry terbaik masa pullback dekat VWAP.")
        else:
            n.append(f"Harga {px:.2f} bawah VWAP {vw:.2f}: penjual kawal. Jangan kejar, tunggu reclaim VWAP.")
    if rsi is not None:
        if rsi >= 75:
            n.append(f"RSI {rsi:.0f} terlalu tinggi (overbought). Risiko pullback, jangan FOMO.")
        elif rsi <= 30:
            n.append(f"RSI {rsi:.0f} oversold. Boleh lantun, tapi tunggu candle hijau pengesahan.")
    if gap is not None and abs(gap) >= 4:
        n.append(f"Gap {gap:+.1f}% pagi ni. Gap besar selalu ada 'gap fill'; hati-hati 30 minit pertama.")
    if rvol >= 3:
        n.append(f"Volume {rvol:.1f}x luar biasa. Ada berita/katalis, semak tab News.")
    elif rvol < 1:
        n.append("Volume bawah purata. Pergerakan mungkin perlahan dan spread lebar.")
    if lv.get("stop") and lv.get("entry"):
        n.append(f"Plan: entry ~{lv['entry']}, cut loss {lv['stop']} ({lv.get('risiko%')}%), target {lv['target']} (1:{lv['rr']:.0f}). Patuh cut loss, jangan average down.")
    if mood and mood.get("label") == "BEARISH":
        n.append("Market keseluruhan lemah hari ni (SPY/QQQ turun). Kecilkan saiz posisi.")
    n.append("Status syariah ialah anggaran automatik. Sahkan di Musaffa sebelum beli.")
    return n


# ---------- News BM ----------
def translate_batch(texts):
    """Terjemah banyak ayat sekali gus ke BM (Google gtx endpoint, satu request per ~3500 aksara)."""
    import requests
    out, chunk, size = {}, [], 0

    def flush(ch):
        if not ch:
            return
        try:
            r = requests.post("https://translate.googleapis.com/translate_a/single",
                              params={"client": "gtx", "sl": "auto", "tl": "ms", "dt": "t"},
                              data={"q": "\n".join(ch)}, timeout=20)
            r.raise_for_status()
            joined = "".join(seg[0] for seg in r.json()[0] if seg and seg[0])
            parts = joined.split("\n")
            if len(parts) == len(ch):
                out.update({src: dst.strip() for src, dst in zip(ch, parts)})
            else:
                print(f"[news] bilangan baris tak sepadan ({len(parts)} vs {len(ch)})")
        except Exception as e:
            print(f"[news] terjemah gagal: {e}")
        time.sleep(0.5)

    for t in texts:
        t = " ".join(t.split())
        if not t:
            continue
        if size + len(t) > 3500:
            flush(chunk)
            chunk, size = [], 0
        chunk.append(t)
        size += len(t) + 1
    flush(chunk)
    return out


def fetch_news(ticker):
    items = []
    try:
        raw = yf.Ticker(ticker).get_news(count=NEWS_PER_STOCK)
    except Exception as e:
        print(f"[news] {ticker}: {e}")
        return items
    for a in raw or []:
        c = a.get("content", a)
        title = " ".join((c.get("title") or "").split())
        if not title:
            continue
        summ = " ".join((c.get("summary") or "")[:280].split())
        url = ((c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url")
               or c.get("link", ""))
        src = (c.get("provider") or {}).get("displayName") or c.get("publisher", "")
        when = c.get("pubDate") or c.get("displayTime") or ""
        items.append({"tajuk": title, "ringkas": summ, "asal": title, "sumber": src, "masa": when, "url": url})
    return items


def apply_bm(news_by_ticker, cache):
    todo = {x for items in news_by_ticker.values() for n in items for x in (n["asal"], n["ringkas"])
            if x and x not in cache}
    if todo:
        cache.update(translate_batch(sorted(todo)))
        print(f"[news] {len(todo)} ayat diterjemah")
    for items in news_by_ticker.values():
        for n in items:
            n["tajuk"] = cache.get(n["asal"], n["asal"])
            n["ringkas"] = cache.get(n["ringkas"], n["ringkas"])


def us_session(now_ny=None):
    now_ny = now_ny or pd.Timestamp.now(tz="America/New_York")
    hm = now_ny.hour * 100 + now_ny.minute
    if now_ny.weekday() >= 5:
        return "TUTUP"
    if 400 <= hm < 930:
        return "PRE"
    if 930 <= hm < 1600:
        return "BUKA"
    if 1600 <= hm < 2000:
        return "AFTER"
    return "OVERNIGHT"


def regular_only(d):
    if d is None or not len(d):
        return d
    d = to_ny(d)
    hm = d.index.hour * 100 + d.index.minute
    return d[(hm >= 930) & (hm < 1600)]


def ext_stats(d5, daily):
    """Statistik pre-market / after-hours dari candle 5m (prepost)."""
    if d5 is None or not len(d5) or daily is None or len(daily) < 2:
        return None
    d = to_ny(d5)
    last_t = d.index[-1]
    hm = last_t.hour * 100 + last_t.minute
    today = last_t.date()
    dly = daily  # tarikh ikut index asal (jangan tukar zon: candle harian bertanda 00:00)
    dates = [i.date() for i in dly.index]
    if hm >= 1600:      # after-hours: banding dengan tutup hari ini
        sesi = "AFTER"
        base = float(dly["Close"].iloc[dates.index(today)]) if today in dates else float(dly["Close"].iloc[-1])
        part = d[(d.index.date == today) & ((d.index.hour * 100 + d.index.minute) >= 1600)]
    elif hm < 930:      # pre-market: banding dengan tutup semalam
        sesi = "PRE"
        prev = [i for i, x in enumerate(dates) if x < today]
        base = float(dly["Close"].iloc[prev[-1]]) if prev else float(dly["Close"].iloc[-1])
        part = d[(d.index.date == today) & ((d.index.hour * 100 + d.index.minute) < 930)]
    else:
        return None
    if not len(part):
        return None
    px = float(part["Close"].iloc[-1])
    return {"sesi": sesi, "harga": round(px, 4), "ubah%": round((px / base - 1) * 100, 2),
            "vol": int(part["Volume"].sum()), "hi": round(float(part["High"].max()), 4),
            "lo": round(float(part["Low"].min()), 4), "masa": str(last_t), "asas": round(base, 4)}


def market_mood(daily):
    chips = []
    for t in MOOD:
        d = daily.get(t)
        if d is None or len(d) < 2:
            continue
        chg = (float(d["Close"].iloc[-1]) / float(d["Close"].iloc[-2]) - 1) * 100
        chips.append({"ticker": t, "ubah%": round(chg, 2)})
    avg = sum(c["ubah%"] for c in chips) / len(chips) if chips else 0
    label = "BULLISH" if avg > 0.3 else "BEARISH" if avg < -0.3 else "NEUTRAL"
    return {"label": label, "purata%": round(avg, 2), "indeks": chips}


def rule_ctx(tfs, stats, mood):
    m = tfs.get(C.SETUP_TF) or {}
    t15 = tfs.get("15m") or {}
    h1 = tfs.get("1j") or {}
    now_ny = pd.Timestamp.now(tz="America/New_York")
    mins = (now_ny - (now_ny.normalize() + pd.Timedelta(hours=9, minutes=30))).total_seconds() / 60
    last = lambda arr: arr[-1][1] if arr else None
    return {
        "price": stats.get("harga") or m.get("harga"), "vwap": m.get("vwap_now"),
        "ma_fast": last(m.get("ma_fast")), "ma_slow": last(m.get("ma_slow")),
        "rsi": m.get("rsi"), "macd_hist": m.get("macd_hist"), "atr": m.get("atr") or 0,
        "rvol": stats.get("rvol"), "chg_day": stats.get("ubah%"), "hod": stats.get("hi"),
        "signal": m.get("signal"),
        "up_15m": bool(t15.get("atas_ma_slow")) or bool(t15.get("ma_naik")),
        "up_1h": bool(h1.get("atas_ma_slow")) or bool(h1.get("ma_naik")),
        "mins_open": mins, "mood": (mood or {}).get("purata%", 0),
    }


def gainer_levels(x):
    """Gainer: cut loss bawah VWAP (atau 1.5 ATR, mana lebih dekat tapi min 0.6%), TP 2R."""
    p, vw, atr = x.get("price"), x.get("vwap"), x.get("atr") or 0
    if not p:
        return {}
    stop = p - max(C.STOP_ATR * atr, p * C.MIN_STOP_PCT)
    if vw and vw < p:
        stop = max(stop, vw - 0.25 * atr)
    stop = min(stop, p * (1 - C.MIN_STOP_PCT))
    risk = p - stop
    nd = 3 if p < 10 else 2
    return {"entry": round(p, nd), "stop": round(stop, nd), "target": round(p + C.TARGET_R * risk, nd)}


def entry_now(r):
    """Peraturan ketat (rules.py) + harga masih dalam zon entry."""
    lv = r.get("tahap") or {}
    p = r.get("harga")
    if not r.get("entry_ok") or not lv.get("entry") or p is None:
        return False
    return (p / lv["entry"] - 1) * 100 <= 0.6 and p > lv["stop"]


# ---------- Jurnal signal: rekod setiap alert & semak sendiri TP / CL ----------
JOURNAL = OUT / "journal.json"


def load_journal():
    try:
        return json.loads(JOURNAL.read_text()) if JOURNAL.exists() else []
    except Exception:
        return []


def journal_add(j, r):
    lv = r.get("tahap") or {}
    j.append({"ticker": r["ticker"], "masa": datetime.now(timezone.utc).isoformat(timespec="minutes"),
              "entry": lv.get("entry"), "stop": lv.get("stop"), "target": lv.get("target"),
              "keyakinan": r.get("keyakinan"), "status": "BUKA", "R": None, "keluar_pada": None})


def journal_update(j, raw_5m):
    open_items = [x for x in j if x["status"] == "BUKA"]
    if not open_items:
        return j
    need = sorted({x["ticker"] for x in open_items if x["ticker"] not in raw_5m})
    extra = download(need, "5m", "5d") if need else {}
    now_ny = pd.Timestamp.now(tz="America/New_York")
    for x in open_items:
        d = raw_5m.get(x["ticker"])
        if d is None:
            d = extra.get(x["ticker"])
        if d is None or not x.get("entry") or not x.get("stop"):
            continue
        d = to_ny(d)
        t0 = pd.Timestamp(x["masa"]).tz_convert("America/New_York")
        bars = d[(d.index > t0) & (d.index.date == t0.date())]
        risk = x["entry"] - x["stop"]
        if risk <= 0:
            x["status"] = "BATAL"
            continue
        for ts, b in bars.iterrows():
            if b["Low"] <= x["stop"]:
                x.update(status="CL", R=-1.0, keluar_pada=str(ts))
                break
            if b["High"] >= x["target"]:
                x.update(status="TP", R=round((x["target"] - x["entry"]) / risk, 2), keluar_pada=str(ts))
                break
        else:
            day_over = now_ny.date() > t0.date() or (now_ny.hour, now_ny.minute) >= (16, 0)
            if day_over and len(bars):
                c = float(bars["Close"].iloc[-1])
                x.update(status="EOD", R=round((c - x["entry"]) / risk, 2), keluar_pada=str(bars.index[-1]))
    return j


def journal_stats(j):
    done = [x for x in j if x["status"] in ("TP", "CL", "EOD")]
    out = {"jumlah": len(j), "selesai": len(done), "buka": sum(x["status"] == "BUKA" for x in j)}
    if done:
        Rs = [x["R"] for x in done]
        out.update({"menang%": round(sum(r > 0 for r in Rs) / len(Rs) * 100, 1),
                    "purata_R": round(sum(Rs) / len(Rs), 2), "jumlah_R": round(sum(Rs), 1)})
    out["terkini"] = list(reversed(j[-12:]))
    return out


def send_gainer_alert(rows, state, now):
    from notify import send_telegram
    url = os.environ.get("DASHBOARD_URL", "")
    lines = ["🚀 <b>TOP GAINER HALAL · BOLEH MASUK ❗️</b>"]
    for r in rows:
        g, lv = r["gainer"], r["gainer"]["tahap"]
        link = f'<a href="{url}#{r["ticker"]}">{r["ticker"]}</a>' if url else r["ticker"]
        lines.append(f"\n<b>{link}</b> ${r['harga']} ({g['naik%']:+.1f}% hari ni, RVOL {r['rvol']}x)\n"
                     f"{g['why']}\n🎯 Entry ~{lv.get('entry')}  🛑 CL {lv.get('stop')}  💰 TP {lv.get('target')}")
    lines.append("\n<i>Gainer laju = risiko tinggi. Saiz kecil, cut loss wajib. Strategi momentum belum di-backtest. Semak halal di Musaffa.</i>")
    if send_telegram("\n".join(lines)):
        for r in rows:
            state[r["ticker"]] = now
        (OUT / "alert_state.json").write_text(json.dumps(state))
        print(f"[alert] gainer: {[r['ticker'] for r in rows]}")


def send_alerts(rows):
    """Hantar 'ENTRY SEKARANG' ke Telegram. Saham sama tak diulang dalam 60 minit."""
    from notify import send_telegram
    state_f = OUT / "alert_state.json"
    try:
        state = json.loads(state_f.read_text()) if state_f.exists() else {}
    except Exception:
        state = {}
    now = time.time()
    state = {k: v for k, v in state.items() if isinstance(v, (int, float)) and now - v < 60 * 60}
    fresh = [r for r in rows if entry_now(r) and r["ticker"] not in state]
    gfresh = [r for r in rows if (r.get("gainer") or {}).get("kod") == "go"
              and r["ticker"] not in state and r not in fresh][:3]
    if gfresh:
        j = load_journal()
        for r in gfresh:
            journal_add(j, {**r, "tahap": r["gainer"]["tahap"]})
        JOURNAL.write_text(json.dumps(j[-500:], ensure_ascii=False))
        send_gainer_alert(gfresh, state, now)
    if fresh:
        j = load_journal()
        for r in sorted(fresh, key=lambda r: r["keyakinan"], reverse=True)[:C.INTRADAY_ALERT_MAX]:
            journal_add(j, r)
        JOURNAL.write_text(json.dumps(j[-500:], ensure_ascii=False))
    fresh = sorted(fresh, key=lambda r: r["keyakinan"], reverse=True)[:C.INTRADAY_ALERT_MAX]
    if not fresh:
        print("[alert] takde entry baru")
        return
    url = os.environ.get("DASHBOARD_URL", "")
    lines = ["🟢 <b>ENTRY SEKARANG ❗️</b>"]
    for r in fresh:
        lv = r.get("tahap") or {}
        link = f'<a href="{url}#{r["ticker"]}">{r["ticker"]}</a>' if url else r["ticker"]
        lines.append(
            f"\n<b>{link}</b> ${r['harga']} ({r['ubah%']:+.1f}%, RVOL {r['rvol']}x)\n"
            f"✅ Lulus SEMUA penapis ketat · {int(r['keyakinan']*100)}% syarat · atas VWAP\n"
            f"🎯 Entry ~{lv.get('entry')}  🛑 CL {lv.get('stop')}  💰 TP {lv.get('target')}"
        )
        state[r["ticker"]] = now
    lines.append("\n<i>Harga lewat ~15 min: sahkan harga live dalam dashboard/broker dulu. Pasang cut loss terus. Bukan nasihat kewangan.</i>")
    if send_telegram("\n".join(lines)):
        state_f.write_text(json.dumps(state))
        print(f"[alert] dihantar: {[r['ticker'] for r in fresh]}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    uni = get_universe()
    meta = {u["ticker"]: dict(u) for u in uni}
    sesi = us_session()
    gl = get_gainers(sesi, download)
    for g in gl:
        if g["ticker"] in meta:
            meta[g["ticker"]]["gainer"] = g["gainer"]
        else:
            meta[g["ticker"]] = g
    tickers = list(meta)
    print(f"[universe] {len(tickers)} saham: {' '.join(tickers)}")

    per = {t: {} for t in tickers}
    raw_daily, raw_5m = {}, {}
    for tf, (interval, period, rs) in TIMEFRAMES.items():
        print(f"[data] {tf} ...")
        dl = tickers + (MOOD if tf == "1H" else [])
        data = download(dl, interval, period, prepost=tf in ("1m", "5m", "15m"))
        if tf == "1H":
            raw_daily = data
        if tf == "5m":
            raw_5m = data
        for t in tickers:
            d = data.get(t)
            if d is None:
                continue
            if rs:
                d = resample_4h(d)
            if len(d) < 30:
                continue
            try:
                per[t][tf] = analyse(d, intraday=tf in ("1m", "5m", "15m"))
            except Exception as e:
                print(f"[skip] {t} {tf}: {e}")

    mood = market_mood(raw_daily)

    cache_f = OUT / "news_cache.json"
    cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}
    stamp_f = OUT / "news_stamp.txt"
    last_news = float(stamp_f.read_text()) if stamp_f.exists() else 0
    do_news = time.time() - last_news > NEWS_EVERY_MIN * 60

    rows, details = [], {}
    for t in tickers:
        tfs = per[t]
        if not tfs.get("1H"):
            continue
        stats = day_stats(raw_daily.get(t), regular_only(raw_5m.get(t)))
        ext = ext_stats(raw_5m.get(t), raw_daily.get(t))
        checks, conf = setup_checklist(tfs, stats)
        notes = make_notes(t, tfs, stats, conf, mood)
        ctx = rule_ctx(tfs, stats, mood)
        ok, _, sekatan, _ = rules.evaluate(ctx, strict=True)
        gn = None
        if meta[t].get("gainer"):
            g = meta[t]["gainer"]
            pm_hi = ext["hi"] if ext and ext.get("sesi") == "PRE" else None
            kod, head, why = rules.gainer_verdict(ctx, sesi, pm_hi)
            gn = {**g, "kod": kod, "head": head, "why": why, "tahap": gainer_levels(ctx)}
        if sekatan:
            notes.insert(0, "🚧 Belum boleh entry: " + "; ".join(sekatan) + ".")
        else:
            notes.insert(0, "✅ Lulus SEMUA penapis ketat. Boleh entry kalau harga masih dalam zon.")
        if gn:
            notes.insert(0, f"🚀 TOP GAINER {gn['naik%']:+.1f}%: {gn['head']}. {gn['why']} "
                            "(Penilaian gainer = strategi momentum, belum diuji backtest.)")
        m = tfs.get(C.SETUP_TF) or tfs["1H"]
        row = {
            "ticker": t, "nama": meta[t].get("nama", t), "sektor": meta[t].get("sektor", ""),
            "harga": stats.get("harga") or m["harga"], "ubah%": stats.get("ubah%") or 0,
            "gap%": stats.get("gap%"), "rvol": stats.get("rvol"), "vol_hari": stats.get("vol_hari"),
            "hi": stats.get("hi"), "lo": stats.get("lo"), "ext": ext,
            "signal": {k: v["signal"] for k, v in tfs.items()},
            "keyakinan": conf, "tahap": m.get("tahap"),
            "spark": [c[4] for c in tfs["1H"]["candles"][-30:]],
            "syariah": meta[t].get("syariah", ""),
            "vwap": m.get("vwap_now"), "rsi": m.get("rsi"),
            "entry_ok": ok, "sekatan": sekatan, "gainer": gn,
        }
        gchg = gn["naik%"] if gn else row["ubah%"]
        row["trend_skor"] = round(max(gchg, 0) * min(max(row["rvol"] or 0.5, 0.5), 6) + conf * 10 + (25 if gn else 0), 2)
        rows.append(row)

        details[t] = {"ticker": t, "nama": row["nama"], "meta": meta[t], "stats": stats, "tf": tfs,
                      "checklist": checks, "keyakinan": conf, "nota": notes}

    news_by = {}
    for t in details:
        f = OUT / f"{t}.json"
        old = []
        if f.exists():
            try:
                old = json.loads(f.read_text()).get("news", [])
            except Exception:
                pass
        news_by[t] = (fetch_news(t) if do_news else []) or old
    if do_news:
        apply_bm(news_by, cache)
    for t, dct in details.items():
        dct["news"] = news_by.get(t, [])
        (OUT / f"{t}.json").write_text(json.dumps(dct, ensure_ascii=False, separators=(",", ":")))

    journal = journal_update(load_journal(), raw_5m)
    JOURNAL.write_text(json.dumps(journal[-500:], ensure_ascii=False))

    # Scalping: hanya kaunter yang 'in play' (laju / volume luar biasa). Yang bosan disorok.
    def in_play(r):
        e = r.get("ext") or {}
        chg = r.get("ubah%") or 0   # scalp beli sahaja: yang naik
        return bool(r.get("gainer")) or ((r.get("rvol") or 0) >= C.INPLAY_MIN_RVOL and chg > 0) \
            or chg >= C.INPLAY_MIN_CHG or (e.get("ubah%") or 0) >= C.INPLAY_MIN_CHG
    play = [r for r in rows if in_play(r)]
    print(f"[inplay] {len(play)}/{len(rows)} kaunter laju")
    rows = play or rows
    trending = sorted(rows, key=lambda r: r["trend_skor"], reverse=True)[:C.TRENDING_TOP]
    summary = {
        "dikemaskini": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mood": mood,
        "sesi": us_session(),
        "night": [r["ticker"] for r in sorted([r for r in rows if r.get("ext") and r["ext"]["vol"] >= C.NIGHT_MIN_VOL],
                        key=lambda r: abs(r["ext"]["ubah%"]) * (1 + min(r["ext"]["vol"] / 1e6, 5)), reverse=True)[:10]],
        "tetapan": {"harga": [C.MIN_PRICE, C.MAX_PRICE], "min_vol": C.MIN_AVG_VOLUME, "setup_tf": C.SETUP_TF},
        "trending": [r["ticker"] for r in trending],
        "gainers": [r["ticker"] for r in sorted([r for r in rows if r.get("gainer")],
                                                key=lambda r: r["gainer"]["naik%"], reverse=True)],
        "jurnal": journal_stats(journal),
        "saham": sorted(rows, key=lambda r: r["trend_skor"], reverse=True),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, separators=(",", ":")))
    if do_news:
        cache_f.write_text(json.dumps(dict(list(cache.items())[-800:]), ensure_ascii=False))
        stamp_f.write_text(str(time.time()))
    print(f"[ok] {len(rows)} saham, trending: {summary['trending']}")

    if "--alert" in sys.argv:
        now_ny = pd.Timestamp.now(tz="America/New_York")
        if now_ny.weekday() < 5 and (9, 45) <= (now_ny.hour, now_ny.minute) <= (15, 45):
            send_alerts(rows)


if __name__ == "__main__":
    main()
