import pandas as pd
import config as C


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    close, vol = df["Close"], df["Volume"]

    df["ma_fast"] = close.rolling(C.MA_FAST).mean()
    df["ma_slow"] = close.rolling(C.MA_SLOW).mean()
    df["ma_trend"] = close.rolling(C.MA_TREND).mean()

    # RSI (Wilder)
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / C.RSI_PERIOD, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / C.RSI_PERIOD, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    df["rsi"] = (100 - 100 / (1 + rs)).fillna(100)

    # MACD
    ema_f = close.ewm(span=C.MACD_FAST, adjust=False).mean()
    ema_s = close.ewm(span=C.MACD_SLOW, adjust=False).mean()
    df["macd"] = ema_f - ema_s
    df["macd_signal"] = df["macd"].ewm(span=C.MACD_SIGNAL, adjust=False).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]

    # Volume
    df["vol_avg"] = vol.rolling(C.VOLUME_AVG).mean()
    df["vol_ratio"] = vol / df["vol_avg"]
    # ATR (Wilder)
    prev = close.shift(1)
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - prev).abs(), (df["Low"] - prev).abs()], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1 / C.ATR_PERIOD, adjust=False).mean()
    return df
