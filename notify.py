"""Hantar mesej ke Telegram. Perlu env TELEGRAM_TOKEN (TELEGRAM_CHAT_ID pilihan, auto-cari kalau takde)."""
import json
import os
import urllib.request


def _find_chat_id(token: str):
    """Kalau TELEGRAM_CHAT_ID tak set, cari dari mesej terakhir yang dihantar ke bot."""
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getMe", timeout=20) as r:
            print(f"[telegram] bot: @{json.load(r)['result'].get('username')}")
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20) as r:
            updates = json.load(r).get("result", [])
    except Exception as e:
        print(f"[telegram] getUpdates gagal: {e}")
        return None
    print(f"[telegram] {len(updates)} mesej baru dalam bot")
    for u in reversed(updates):
        chat = (u.get("message") or {}).get("chat") or {}
        if chat.get("type") == "private":
            print(f"[telegram] chat ID dijumpai: {chat['id']} (simpan sebagai secret TELEGRAM_CHAT_ID)")
            return chat["id"]
    return None


def send_telegram(text: str) -> bool:
    token = os.environ.get("TELEGRAM_TOKEN")
    if not token:
        print("[telegram] TELEGRAM_TOKEN tak set, skip.")
        return False
    chat_id = os.environ.get("TELEGRAM_CHAT_ID") or _find_chat_id(token)
    if not chat_id:
        print("[telegram] Chat ID tak jumpa. Hantar 'hi' kat bot kau dulu, lepas tu run semula.")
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
