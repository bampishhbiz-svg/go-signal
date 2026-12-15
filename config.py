"""Tetapan sistem signal. Ubah ikut citarasa."""

# Senarai saham US nak scan. Tambah / buang ticker ikut suka.
# (Bursa pun boleh: kod nombor + ".KL", contoh 1155.KL = Maybank.)
WATCHLIST = [
    "AAPL",
    "MSFT",
    "NVDA",
    "AMZN",
    "GOOGL",
    "META",
    "TSLA",
    "AMD",
    "AVGO",
    "NFLX",
    "PLTR",
    "SPY",
    "QQQ",
]

# Nama paparan (untuk Telegram & dashboard)
NAMES = {
    "AAPL": "Apple",
    "MSFT": "Microsoft",
    "NVDA": "Nvidia",
    "AMZN": "Amazon",
    "GOOGL": "Alphabet",
    "META": "Meta",
    "TSLA": "Tesla",
    "AMD": "AMD",
    "AVGO": "Broadcom",
    "NFLX": "Netflix",
    "PLTR": "Palantir",
    "SPY": "S&P 500 ETF",
    "QQQ": "Nasdaq 100 ETF",
}

# Berapa lama data sejarah nak tarik
HISTORY_PERIOD = "2y"

# Parameter indikator
MA_FAST = 20
MA_SLOW = 50
MA_TREND = 200
RSI_PERIOD = 14
RSI_OVERSOLD = 30
RSI_OVERBOUGHT = 70
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
VOLUME_AVG = 20
VOLUME_SPIKE = 1.5   # volume hari ini >= 1.5x purata = spike

# Skor minimum untuk keluar signal BUY / SELL
BUY_SCORE = 2
SELL_SCORE = -2

# Backtest
STOP_LOSS_PCT = 0.07     # potong rugi 7%
TAKE_PROFIT_PCT = 0.15   # ambil untung 15%
FEE_PCT = 0.001          # anggaran kos broker + spread sekali jalan
