"""Hantar mesej ke Telegram. Perlu env TELEGRAM_TOKEN dan TELEGRAM_CHAT_ID."""
import json
import os
import urllib.request


def send_telegram(text: str) -> bool:
    token = os.environ.get("TELEGRAM_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("[telegram] TELEGRAM_TOKEN / TELEGRAM_CHAT_ID tak set, skip.")
        return False
    body = json.dumps({"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                       "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                 data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        ok = json.load(r).get("ok", False)
    print(f"[telegram] {'dihantar' if ok else 'gagal'}")
    return ok


def format_signals(res, dashboard_url: str = "") -> str:
    if res.empty:
        return "📊 Scan harian: takde data."
    d = res["tarikh"].max()
    lines = [f"📊 <b>Signal {d}</b>"]
    for sig, emoji in (("BUY", "🟢"), ("SELL", "🔴")):
        sub = res[res["signal"] == sig]
        if sub.empty:
            continue
        lines.append(f"\n{emoji} <b>{sig}</b>")
        for _, r in sub.iterrows():
            lines.append(f"• <b>{r['nama']}</b> ({r['ticker']}) {r['harga']} (skor {r['skor']:+d}, RSI {r['rsi']})\n  <i>{r['sebab']}</i>")
    if not (res["signal"] != "HOLD").any():
        lines.append("\nTakde signal BUY/SELL hari ni. Semua HOLD.")
    if dashboard_url:
        lines.append(f"\n<a href=\"{dashboard_url}\">Buka dashboard</a>")
    lines.append("\n<i>Bukan nasihat kewangan.</i>")
    return "\n".join(lines)
