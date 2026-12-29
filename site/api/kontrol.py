"""Günde iki kez çalışan sağlık kontrolü. Sonucu telefona bildirir."""
import json, os, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler

SITE = "https://borsa-sinyal.vercel.app"
SB = "https://tmmurjgycedfxjjmmqya.supabase.co"
ANAHTAR = "sb_publishable_6vAowyl5ziLMBa9YLWyqXQ_7EotY6CG"

def getir(adres, basliklar=None, veri=None):
    r = urllib.request.Request(adres, veri, {"User-Agent": "borsa-sinyal/1.0", **(basliklar or {})})
    try:
        with urllib.request.urlopen(r, timeout=25) as y:
            return y.status, y.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""

def son_beklenen(simdi):
    """En son çalışması gereken hafta içi 19:00 (TSİ 20:00'ye kadar pay)."""
    g = simdi.replace(hour=16, minute=0, second=0, microsecond=0)
    while g > simdi - timedelta(hours=1) or g.weekday() > 4:
        g -= timedelta(days=1)
    return g

def kontrol():
    sorun = []
    def dene(ad, islev):
        try:
            if not islev():
                sorun.append(ad)
        except Exception as e:
            sorun.append(f"{ad} ({type(e).__name__})")
    dene("site açılmıyor", lambda: "Borsa &amp; Fon Paneli" in getir(SITE + "/")[1])
    dene("giriş kütüphanesi yüklenmiyor", lambda: getir("https://esm.sh/@supabase/supabase-js@2.49.1")[0] == 200)
    dene("veritabanı giriş servisi yanıt vermiyor", lambda: getir(SB + "/auth/v1/health", {"apikey": ANAHTAR})[0] == 200)
    dene("bot adresi korumasız", lambda: getir(SITE + "/api/calistir")[0] == 401)
    def fiyat():
        import yfinance as yf
        yf.set_tz_cache_location("/tmp")
        return len(yf.Ticker("GARAN.IS").history(period="5d")) > 0
    dene("hisse fiyat kaynağı veri vermiyor", fiyat)
    kod, metin = getir(SB + "/rest/v1/rpc/bot_oku", {"apikey": ANAHTAR, "Content-Type": "application/json"},
                       json.dumps({"p_secret": os.environ["CRON_SECRET"]}).encode())
    d = (json.loads(metin).get("data") if kod == 200 else None) or {}
    if not d:
        return sorun + ["bot verisi okunamıyor"], ""
    p, c = d["portfoy"], d.get("cuzdan") or {}
    if datetime.fromisoformat(d.get("zaman", "2000-01-01T00:00:00+00:00")) < son_beklenen(datetime.now(timezone.utc)):
        sorun.append("günlük bot zamanında çalışmadı")
    if p["nakit"] < 0 or c.get("nakit", 0) < 0:
        sorun.append("cüzdanda eksi nakit")
    if len(p["pozisyon"]) > 2 or any(z["son"] <= 0 for z in p["pozisyon"].values()):
        sorun.append("hisse pozisyonu hatalı")
    if len(d.get("teknik", [])) < 70:
        sorun.append("teknik analizde eksik hisse")
    if d.get("fonlar", {}).get("hata"):
        sorun.append("fon verisi: " + d["fonlar"]["hata"][:80])
    if d.get("kap_hata"):
        sorun.append("KAP haberleri alınamıyor")
    if (d.get("bes") or {}).get("hata"):
        sorun.append("BES fon verisi alınamadı")
    deger = p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values())
    return sorun, f"Veri günü {p['son_gun']}, hisse portföyü {deger:.0f} TL, açık pozisyon {len(p['pozisyon'])}."

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("authorization") != "Bearer " + os.environ["CRON_SECRET"]:
            self.send_response(401); self.end_headers(); return
        try:
            sorun, ozet = kontrol()
        except Exception as e:
            sorun, ozet = [f"kontrol yarıda kaldı: {type(e).__name__}: {e}"[:200]], ""
        saat = (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%H:%M")
        metin = f"{saat} kontrolü: " + ("SORUN VAR: " + "; ".join(sorun) if sorun else "her şey yolunda.") + " " + ozet
        durum = 200
        konu = os.environ.get("NTFY_TOPIC")
        if konu:
            durum = getir("https://ntfy.sh/" + konu, {"Title": "Borsa Kontrol"}, metin.encode())[0]
        self.send_response(200 if durum == 200 else 500)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(metin.encode())
