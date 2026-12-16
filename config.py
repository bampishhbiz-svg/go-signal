"""Tetapan sistem signal. Ubah ikut citarasa."""

# Senarai saham US patuh syariah (starter list, berdasarkan pegangan ETF SPUS / HLAL).
# Status syariah berubah setiap suku tahun: semak di Musaffa / Zoya sebelum beli.
WATCHLIST = [
    "AAPL",
    "MSFT",
    "NVDA",
    "AMZN",
    "GOOGL",
    "META",
    "TSLA",
    "AVGO",
    "AMD",
    "LLY",
    "XOM",
    "CVX",
    "JNJ",
    "PG",
    "HD",
    "MRK",
    "COST",
    "ADBE",
    "CRM",
    "CSCO",
    "QCOM",
    "TXN",
    "INTU",
    "AMAT",
    "LRCX",
    "KLAC",
    "MU",
    "ISRG",
    "TMO",
    "LIN",
    "ACN",
    "NOW",
    "PANW",
    "ANET",
    "PLTR",
    "SPUS",
    "HLAL",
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
    "AVGO": "Broadcom",
    "AMD": "AMD",
    "LLY": "Eli Lilly",
    "XOM": "Exxon Mobil",
    "CVX": "Chevron",
    "JNJ": "Johnson & Johnson",
    "PG": "Procter & Gamble",
    "HD": "Home Depot",
    "MRK": "Merck",
    "COST": "Costco",
    "ADBE": "Adobe",
    "CRM": "Salesforce",
    "CSCO": "Cisco",
    "QCOM": "Qualcomm",
    "TXN": "Texas Instruments",
    "INTU": "Intuit",
    "AMAT": "Applied Materials",
    "LRCX": "Lam Research",
    "KLAC": "KLA",
    "MU": "Micron",
    "ISRG": "Intuitive Surgical",
    "TMO": "Thermo Fisher",
    "LIN": "Linde",
    "ACN": "Accenture",
    "NOW": "ServiceNow",
    "PANW": "Palo Alto Networks",
    "ANET": "Arista Networks",
    "PLTR": "Palantir",
    "SPUS": "SP Funds S&P 500 Shariah ETF",
    "HLAL": "Wahed FTSE USA Shariah ETF",
}

# Dashboard: berapa saham masuk senarai "trending"
TRENDING_TOP = 8

# Entry / cut loss ikut ATR
ATR_PERIOD = 14
STOP_ATR = 1.5     # cut loss = entry - 1.5 x ATR
TARGET_R = 2.0     # target = entry + 2 x risiko (R:R 1:2)
MIN_STOP_PCT = 0.006  # cut loss sekurang-kurangnya 0.6% bawah entry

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

# ---------- Day trade / screener ----------
# Dashboard cari saham murah + volume tinggi secara automatik setiap hari.
MIN_PRICE = 1.0            # elak penny bawah $1
MAX_PRICE = 20.0           # "saham murah"
MIN_AVG_VOLUME = 1_000_000 # purata volume harian minimum
MIN_MARKET_CAP = 300_000_000
UNIVERSE_SIZE = 40         # berapa saham dipantau selepas tapis
SETUP_TF = "5m"            # timeframe utama untuk setup day trade

# Saringan syariah asas (anggaran gaya AAOIFI). Sentiasa sahkan di Musaffa / Zoya.
DEBT_TO_MCAP_MAX = 0.33
CASH_TO_MCAP_MAX = 0.33
EXCLUDE_SECTORS = ["Financial Services"]
EXCLUDE_INDUSTRY_WORDS = ["bank", "insurance", "credit", "mortgage", "capital markets", "asset management",
                          "brewer", "winer", "distiller", "tobacco", "gambling", "casino", "reit - mortgage",
                          "financial", "shell companies"]

# Alert Telegram intraday: hantar bila setup kuat muncul (maks bilangan per run)
INTRADAY_ALERT_MIN_CONF = 0.83   # 5 daripada 6 syarat lulus
INTRADAY_ALERT_MAX = 5

# ---------- Peraturan entry ketat (rules.py) ----------
R_MOOD_BEAR = -0.5       # purata SPY/QQQ/IWM bawah ni = market lemah
R_MAX_DAY_GAIN = 15.0    # dah naik > 15% hari ni = extended, jangan kejar
R_MAX_VWAP_DIST = 3.0    # harga > 3% atas VWAP = regang
R_MAX_VWAP_ATR = 3.0     # atau > 3x ATR(5m) atas VWAP
R_MIN_HOD_GAP = 1.0      # mesti >= 1% bawah high hari (atau dah pecah high)
R_MIN_ROOM_R = 1.5       # ruang ke high hari mesti >= 1.5R
R_MAX_RSI = 72
R_MIN_RVOL = 1.5
R_SKIP_OPEN_MIN = 15     # elak 15 minit pertama
R_LAST_ENTRY_MIN = 360   # tiada entry baru selepas 3:30 petang NY

# Penapis yang dimatikan (ikut hasil backtest). Kunci: mood day_gain vwap_dist vwap_atr hod room rsi t15 t1h time rvol
RULES_OFF = ["mood", "hod"]   # backtest 16 Dis 2026: kedua-dua ni tak bantu
RULE_KEYS = ["mood", "day_gain", "vwap_dist", "vwap_atr", "hod", "room", "rsi", "t15", "t1h", "time", "rvol"]

# Night market (pre-market / after-hours)
NIGHT_MIN_VOL = 20000   # volume luar waktu minimum untuk masuk senarai

# ---------- Top Gainers halal (kaunter laju hari ni) ----------
GAINERS_TOP = 20              # berapa gainer halal dipaparkan
GAINERS_CHECK_MAX = 60        # maks calon disemak syariah setiap pusingan
GAINER_MIN_PRICE = 1.0
GAINER_MAX_PRICE = 20.0
GAINER_MIN_MCAP = 10_000_000  # small cap pun boleh (gainer biasanya kecil)
GAINER_MIN_PCT = 3.0          # naik sekurang-kurangnya 3%
GAINER_MIN_VOL = 500_000      # volume hari ni (market buka)
GAINER_MIN_VOL_PRE = 30_000   # volume pre-market / after-hours
GAINER_POOL = 2500            # saiz kolam luar waktu (screener sahaja, laju)
GAINER_POOL_MIN_AVGVOL = 50_000
# Penilaian gainer (rules.gainer_verdict) - BELUM backtest, guna sebagai panduan
G_MAX_RSI = 85
G_MAX_VWAP_ATR = 3.0          # > 3x ATR atas VWAP = terlalu regang
G_PULLBACK_ATR = 1.5          # dalam 1.5x ATR dari VWAP = zon pullback
G_MIN_RVOL = 2.0
G_SKIP_OPEN_MIN = 5

# Radar scalping: tunjuk kaunter 'in play' sahaja
INPLAY_MIN_RVOL = 2.0   # volume >= 2x biasa
INPLAY_MIN_CHG = 4.0    # atau bergerak >= 4% (hari ni / pre / after)
