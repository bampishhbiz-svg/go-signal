"""Gabung beberapa indikator jadi satu skor. Skor tinggi = bullish, rendah = bearish."""
import pandas as pd
import config as C


def _cross_up(a, b):
    return (a > b) & (a.shift(1) <= b.shift(1))


def _cross_down(a, b):
    return (a < b) & (a.shift(1) >= b.shift(1))


def score(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    s = pd.Series(0, index=df.index, dtype=int)
    reasons = pd.Series("", index=df.index, dtype=object)

    def add(mask, pts, label):
        nonlocal s, reasons
        mask = mask.fillna(False)
        s = s + mask.astype(int) * pts
        reasons = reasons.where(~mask, reasons + label + "; ")

    add(_cross_up(df["ma_fast"], df["ma_slow"]), 2, f"MA{C.MA_FAST} potong atas MA{C.MA_SLOW}")
    add(_cross_down(df["ma_fast"], df["ma_slow"]), -2, f"MA{C.MA_FAST} potong bawah MA{C.MA_SLOW}")
    add(_cross_up(df["macd"], df["macd_signal"]), 1, "MACD cross atas")
    add(_cross_down(df["macd"], df["macd_signal"]), -1, "MACD cross bawah")
    add(_cross_up(df["rsi"], pd.Series(C.RSI_OVERSOLD, index=df.index)), 1, "RSI keluar oversold")
    add(_cross_down(df["rsi"], pd.Series(C.RSI_OVERBOUGHT, index=df.index)), -1, "RSI keluar overbought")
    add(df["Close"] > df["ma_trend"], 1, f"atas MA{C.MA_TREND} (uptrend)")
    add(df["Close"] < df["ma_trend"], -1, f"bawah MA{C.MA_TREND} (downtrend)")

    up_day = df["Close"] > df["Close"].shift(1)
    spike = df["vol_ratio"] >= C.VOLUME_SPIKE
    add(spike & up_day, 1, "volume spike naik")
    add(spike & ~up_day, -1, "volume spike turun")

    df["score"] = s
    df["reasons"] = reasons.str.rstrip("; ")
    df["signal"] = "HOLD"
    df.loc[df["score"] >= C.BUY_SCORE, "signal"] = "BUY"
    df.loc[df["score"] <= C.SELL_SCORE, "signal"] = "SELL"
    return df


def levels(row) -> dict:
    """Cadangan entry, cut loss dan target untuk bar terakhir (beli sahaja, takde short)."""
    px, atr = float(row["Close"]), float(row["atr"])
    ma = row.get("ma_fast")
    if row["signal"] == "SELL":
        return {"aksi": "ELAK / KELUAR", "entry": None, "zon": None, "stop": None, "target": None, "rr": None}
    low_zone = max(px - 0.5 * atr, float(ma)) if ma == ma and ma is not None and ma < px else px - 0.5 * atr
    entry = px
    risk = max(C.STOP_ATR * atr, px * C.MIN_STOP_PCT)   # elak cut loss terlalu rapat
    stop = entry - risk
    target = entry + C.TARGET_R * (entry - stop)
    aksi = "BELI" if row["signal"] == "BUY" else "TUNGGU"
    d = 2 if px >= 10 else 3
    return {"aksi": aksi, "entry": round(entry, d), "zon": [round(low_zone, d), round(px, d)],
            "stop": round(stop, d), "target": round(target, d), "rr": C.TARGET_R,
            "risiko%": round((entry - stop) / entry * 100, 2)}
