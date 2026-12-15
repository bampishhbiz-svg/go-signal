# Sistem Signal Trading Peribadi

Scanner saham harian guna data free (Yahoo Finance). Untuk kegunaan sendiri. **Bukan nasihat kewangan.**

## Setup (sekali je)
```
pip install -r requirements.txt
```

## Guna
```
python scan.py                 # scan semua saham dalam config.py
python scan.py NVDA TSLA    # scan saham tertentu
python backtest.py             # uji strategi 5 tahun lepas, semua watchlist
python backtest.py NVDA     # tengok setiap trade untuk satu saham
```
Hasil scan disimpan sebagai `signals_TARIKH.csv`.

## Macam mana skor dikira
| Syarat | Mata |
|---|---|
| MA20 potong atas / bawah MA50 | +2 / -2 |
| MACD cross atas / bawah | +1 / -1 |
| RSI naik keluar dari bawah 30 / turun dari atas 70 | +1 / -1 |
| Harga atas / bawah MA200 | +1 / -1 |
| Volume >= 1.5x purata, hari naik / turun | +1 / -1 |

Skor >= 2 = **BUY**, skor <= -2 = **SELL**, lain = HOLD. Semua nombor boleh ubah dalam `config.py`.

## Nota
- Watchlist default: 13 saham/ETF besar US. Bursa pun boleh tambah (kod + `.KL`).
- Data Yahoo percuma, harga akhir hari. Semak dengan broker sebelum masuk trade.
- Backtest dah tolak anggaran kos 0.1% sekali jalan, tapi tak kira slippage.

## Auto scan + Telegram + homescreen fon

Sistem ni jalan sendiri kat GitHub (percuma): setiap pagi 6:00 waktu Malaysia (Selasa-Sabtu, lepas market US tutup), GitHub scan saham, hantar signal ke Telegram kau, dan kemaskini dashboard yang boleh add ke homescreen fon.

### 1. Buat bot Telegram
1. Dalam Telegram, cari **@BotFather**, hantar `/newbot`, ikut arahan. Dia bagi **token** (macam `123456:ABC...`).
2. Buka bot baru tu, tekan **Start**, hantar apa-apa mesej.
3. Buka `https://api.telegram.org/bot<TOKEN>/getUpdates` kat browser. Cari `"chat":{"id":` dan salin nombor tu. Itu **chat ID**.

### 2. Masukkan dalam GitHub
Dalam repo: **Settings > Secrets and variables > Actions**
- Secrets: `TELEGRAM_TOKEN` dan `TELEGRAM_CHAT_ID`
- Variables: `DASHBOARD_URL` = link dashboard (langkah 3)

### 3. Hidupkan dashboard
**Settings > Pages**: Source = *Deploy from a branch*, branch `main`, folder `/docs`. Link dia jadi `https://USERNAME.github.io/NAMA-REPO/`.

### 4. Add ke homescreen
- **iPhone (Safari)**: buka link, tekan butang Share, pilih *Add to Home Screen*.
- **Android (Chrome)**: buka link, menu ⋮, pilih *Add to Home screen* / *Install app*.

### Uji terus
Tab **Actions > Scan harian > Run workflow**. Dalam seminit mesej patut masuk Telegram.

## Dashboard GO-SIGNAL (scalping)
- `universe.py`: setiap hari cari saham US $1-$20, volume purata > 1 juta, lulus saringan syariah asas (sektor + hutang/tunai < 33% market cap). Ubah dalam `config.py`.
- `build_dashboard.py`: setiap 15 minit masa market buka (workflow *Dashboard live*), kira 6 timeframe (1m, 5m, 15m, 1j, 4j, 1H), VWAP, gap, RVOL, entry/cut loss/target ikut ATR, setup checklist, nota nasihat, berita BM, dan hantar alert Telegram untuk setup kuat.
- Status syariah ialah anggaran automatik. Sentiasa sahkan di Musaffa / Zoya.
