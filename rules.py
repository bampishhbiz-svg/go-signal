"""Peraturan ENTRY scalp. Satu tempat, dipakai oleh dashboard live DAN backtest
supaya apa yang diuji = apa yang dihantar ke Telegram.

ctx (dict) perlu ada:
  price, vwap, ma_fast, ma_slow, rsi, macd_hist, atr        (timeframe 5m)
  rvol, chg_day, hod                                         (statistik hari ini)
  signal                                                     (BUY/SELL/HOLD 5m)
  up_15m, up_1h                                              (bool: trend naik)
  mins_open                                                  (minit sejak 9:30 NY)
  mood                                                       (purata % SPY/QQQ/IWM hari ini)
"""
import config as C


def levels(price, atr):
    risk = max(C.STOP_ATR * atr, price * C.MIN_STOP_PCT)
    stop = price - risk
    return {"entry": price, "stop": stop, "target": price + C.TARGET_R * risk, "risk": risk}


def checklist(x):
    """6 syarat asas (sama macam versi lama)."""
    rsi = x.get("rsi")
    return [
        ("Harga atas VWAP", x.get("vwap") is not None and x["price"] > x["vwap"]),
        ("MA20 atas MA50 (5m)", x.get("ma_fast") is not None and x.get("ma_slow") is not None and x["ma_fast"] > x["ma_slow"]),
        ("RSI zon momentum (50-70)", rsi is not None and 50 <= rsi <= 70),
        ("Volume relatif >= 1.5x", (x.get("rvol") or 0) >= 1.5),
        ("Trend 1 jam naik", bool(x.get("up_1h"))),
        ("MACD positif", (x.get("macd_hist") or 0) > 0),
    ]


def evaluate(x, strict=True, skip=None):
    """Pulang (ok, conf, sekatan[list sebab BM], levels). skip = set kunci penapis yang dimatikan."""
    skip = set(C.RULES_OFF if skip is None else skip)
    on = lambda k: k not in skip
    checks = checklist(x)
    passed = sum(1 for _, v in checks if v)
    conf = passed / len(checks)
    lv = levels(x["price"], x["atr"])
    why = []
    p, vw = x["price"], x.get("vwap")

    # --- asas (sistem lama) ---
    if x.get("signal") == "SELL":
        why.append("Signal 5m SELL")
    if vw is None or p <= vw:
        why.append("Harga bawah VWAP")
    if passed < 5:
        why.append(f"Cuma {passed}/6 syarat lulus")
    if not strict:
        return (not why), conf, why, lv

    # --- penapis ketat (versi baru) ---
    mood = x.get("mood") or 0
    if on("mood") and mood < C.R_MOOD_BEAR and passed < 6:
        why.append(f"Market lemah ({mood:+.1f}%), perlu 6/6 syarat")
    if on("day_gain") and (x.get("chg_day") or 0) > C.R_MAX_DAY_GAIN:
        why.append(f"Dah naik {x['chg_day']:.0f}% hari ni (extended)")
    if on("vwap_dist") and vw and (p / vw - 1) * 100 > C.R_MAX_VWAP_DIST:
        why.append(f"Terlalu jauh atas VWAP ({(p / vw - 1) * 100:.1f}%)")
    if on("vwap_atr") and x.get("atr") and vw and (p - vw) > C.R_MAX_VWAP_ATR * x["atr"]:
        why.append("Harga regang dari VWAP (> 3x ATR)")
    hod = x.get("hod")
    if hod and hod > p:
        gap = (hod / p - 1) * 100
        if on("hod") and gap < C.R_MIN_HOD_GAP:
            why.append(f"Terlalu dekat high hari {hod:.3f} (resistance)")
        elif on("room") and hod < lv["target"] and (hod - p) / lv["risk"] < C.R_MIN_ROOM_R:
            why.append("Ruang ke high hari kecil, R:R tak berbaloi")
    if on("rsi") and (x.get("rsi") or 0) > C.R_MAX_RSI:
        why.append(f"RSI {x['rsi']:.0f} terlalu tinggi")
    if on("t15") and not x.get("up_15m"):
        why.append("Trend 15m belum naik")
    if on("t1h") and not x.get("up_1h"):
        why.append("Trend 1 jam belum naik")
    m = x.get("mins_open")
    if on("time") and m is not None and (m < C.R_SKIP_OPEN_MIN or m > C.R_LAST_ENTRY_MIN):
        why.append("Luar waktu entry (elak 15 min pertama & 30 min terakhir)")
    if on("rvol") and (x.get("rvol") or 0) < C.R_MIN_RVOL:
        why.append(f"Volume relatif rendah ({x.get('rvol') or 0:.1f}x)")
    return (not why), conf, why, lv


def gainer_verdict(x, sesi, pm_hi=None):
    """Penilaian kaunter Top Gainer (momentum). Pulang (kod, tajuk, sebab).
    kod: go | wait | no | off.  Belum di-backtest: panduan sahaja."""
    p, vw, atr = x.get("price"), x.get("vwap"), x.get("atr") or 0
    rsi = x.get("rsi") or 0
    f = lambda v: (f"{v:.3f}" if v < 10 else f"{v:.2f}") if v else "-"
    if sesi == "PRE":
        plan = f"pecah high pre-market {f(pm_hi)}" if pm_hi else "pecah high 5 minit pertama"
        return ("wait", "⏳ TUNGGU MARKET BUKA",
                f"Pre-market volume nipis, jangan kejar. Plan: lepas 10:35 mlm, masuk bila harga {plan} "
                f"dengan volume & kekal atas VWAP. Kalau buka terus jatuh bawah VWAP, lupakan.")
    if sesi != "BUKA":
        return ("off", "⏸️ MARKET TUTUP", "Masuk watchlist untuk sesi seterusnya. Gainer semalam selalu bergerak lagi, tapi tunggu setup.")
    if not p or not vw:
        return ("wait", "🟡 TUNGGU DATA", "Data VWAP belum cukup.")
    if p <= vw:
        return ("no", "🔴 JANGAN MASUK", f"Harga dah jatuh bawah VWAP {f(vw)}: momentum hilang, ramai jual untung.")
    if rsi > C.G_MAX_RSI or (atr and p - vw > C.G_MAX_VWAP_ATR * atr):
        return ("no", "🔴 JANGAN KEJAR", f"Terlalu regang (RSI {rsi:.0f}, jauh atas VWAP). Tunggu pullback ke sekitar {f(vw)}.")
    m = x.get("mins_open")
    if m is not None and m < C.G_SKIP_OPEN_MIN:
        return ("wait", "🟡 TUNGGU 5 MINIT", "Biar candle pertama siap dulu, elak whipsaw masa buka.")
    near = atr and (p - vw) <= C.G_PULLBACK_ATR * atr
    mom = (x.get("macd_hist") or 0) > 0 and (x.get("ma_fast") or 0) > (x.get("ma_slow") or 0)
    if near and mom and (x.get("rvol") or 0) >= C.G_MIN_RVOL:
        return ("go", "🟢 BOLEH MASUK", f"Atas VWAP & dekat zon pullback, MACD positif, volume kuat. CL bawah VWAP {f(vw)}.")
    if not mom:
        return ("wait", "🟡 TUNGGU", f"Momentum 5m lemah. Tunggu candle hijau pantul dari VWAP {f(vw)}/MA20.")
    return ("wait", "🟡 TUNGGU PULLBACK", f"Momentum ok tapi harga agak jauh dari VWAP. Tunggu turun dekat {f(vw)} baru masuk.")
