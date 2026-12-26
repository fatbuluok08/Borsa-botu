import json, os, runpy, shutil, sys, urllib.request
from http.server import BaseHTTPRequestHandler
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
SB = "https://tmmurjgycedfxjjmmqya.supabase.co"

def sb(yol, veri=None, yontem="GET", token=None):
    anahtar = os.environ["SUPABASE_SECRET_KEY"]
    basliklar = {"apikey": anahtar, "Content-Type": "application/json"}
    if token or anahtar.startswith("eyJ"):
        basliklar["Authorization"] = "Bearer " + (token or anahtar)
    istek = urllib.request.Request(SB + yol, json.dumps(veri).encode() if veri is not None else None, basliklar, method=yontem)
    with urllib.request.urlopen(istek, timeout=20) as r:
        govde = r.read()
    return json.loads(govde) if govde else None

def sahip():
    kullanicilar = sb("/auth/v1/admin/users")["users"]
    if len(kullanicilar) != 1:
        raise RuntimeError("Supabase'de tam olarak 1 kullanıcı olmalı")
    return kullanicilar[0]["id"]

def calis(uid):
    import yfinance as yf, bot
    yf.set_tz_cache_location("/tmp")
    os.makedirs("/tmp/data", exist_ok=True)
    shutil.copy(os.path.join(KOK, "hisseler.txt"), "/tmp/hisseler.txt")
    os.chdir("/tmp")
    satir = sb(f"/rest/v1/personal_records?user_id=eq.{uid}&record_type=eq.paper_trade&title=eq.bot-durumu&select=id,data")
    if os.path.exists(bot.DOSYA):
        os.remove(bot.DOSYA)
    if satir:
        json.dump(satir[0]["data"]["portfoy"], open(bot.DOSYA, "w"))
    bot.YASAK_GUN = set()
    bot.main()
    runpy.run_path(os.path.join(KOK, "tara.py"))
    veri = {"portfoy": json.load(open(bot.DOSYA)), "tarama": json.load(open("data/tarama.json"))}
    if satir:
        sb(f"/rest/v1/personal_records?id=eq.{satir[0]['id']}", {"data": veri}, "PATCH")
    else:
        sb("/rest/v1/personal_records", {"user_id": uid, "record_type": "paper_trade", "title": "bot-durumu", "data": veri}, "POST")

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            gelen = self.headers.get("authorization", "")
            gizli = os.environ.get("CRON_SECRET")
            uid = sahip()
            if not (gizli and gelen == "Bearer " + gizli):
                # Sitedeki düğme: yalnızca giriş yapmış hesap sahibi
                try:
                    yetkili = sb("/auth/v1/user", token=gelen.removeprefix("Bearer "))["id"] == uid
                except Exception:
                    yetkili = False
                if not yetkili:
                    return self.yanit(401, "Yetkisiz")
            calis(uid)
            self.yanit(200, "Tamam")
        except BaseException as e:
            self.yanit(500, f"Hata: {type(e).__name__}: {e}"[:300])

    def yanit(self, kod, metin):
        self.send_response(kod)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(metin.encode())
