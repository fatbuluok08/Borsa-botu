"""Tek seferlik kural testi; sonucu karne bölümüne yazar."""
import json, os, sys, urllib.request
from http.server import BaseHTTPRequestHandler

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

def rpc(ad, **p):
    r = urllib.request.Request("https://tmmurjgycedfxjjmmqya.supabase.co/rest/v1/rpc/" + ad,
                               json.dumps({"p_secret": os.environ["CRON_SECRET"], **p}).encode(),
                               {"apikey": "sb_publishable_6vAowyl5ziLMBa9YLWyqXQ_7EotY6CG", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=30) as y:
        govde = y.read()
    return json.loads(govde) if govde else None

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("authorization") != "Bearer " + os.environ["CRON_SECRET"]:
            self.send_response(401); self.end_headers(); return
        try:
            import yfinance as yf, karne
            yf.set_tz_cache_location("/tmp")
            sonuc = karne.test(open(os.path.join(KOK, "hisseler.txt")).read().split(), tekrar=8, frenler="zaman")
            veri = rpc("bot_oku")["data"]
            veri.setdefault("karne", {})["zaman"] = sonuc
            rpc("bot_yaz", p_data=veri)
            kod, metin = 200, json.dumps(sonuc, ensure_ascii=False)
        except Exception as e:
            kod, metin = 500, f"Hata: {type(e).__name__}: {e}"[:300]
        self.send_response(kod)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(metin.encode())
