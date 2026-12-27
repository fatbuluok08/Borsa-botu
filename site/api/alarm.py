"""Borsa saatlerinde fiyat alarmlarını kontrol eder; tetiklenen alarm bir kez bildirilip silinir."""
import json, os, sys, urllib.request
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SB = "https://tmmurjgycedfxjjmmqya.supabase.co"
ANAHTAR = "sb_publishable_6vAowyl5ziLMBa9YLWyqXQ_7EotY6CG"

def rpc(ad, **p):
    r = urllib.request.Request(SB + "/rest/v1/rpc/" + ad, json.dumps({"p_secret": os.environ["CRON_SECRET"], **p}).encode(),
                               {"apikey": ANAHTAR, "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=20) as y:
        govde = y.read()
    return json.loads(govde) if govde else None

def bildir(metin):
    r = urllib.request.Request("https://ntfy.sh/" + os.environ["NTFY_TOPIC"], metin.encode(), {"Title": "Borsa Alarm"})
    urllib.request.urlopen(r, timeout=10)

def fiyat_al(kod):
    import yfinance as yf
    yf.set_tz_cache_location("/tmp")
    h = yf.Ticker(kod + ".IS").history(period="5d")["Close"].dropna()
    return round(float(h.iloc[-1]), 2) if len(h) else None

def kap_kontrol(durum):
    """Elinizdeki, bekleyen veya defterdeki hisselerde yeni KAP bildirimi varsa haber verir."""
    import kap
    p = (durum.get("data") or {}).get("portfoy") or {}
    izle = set(durum.get("takip") or []) | set(p.get("pozisyon", {})) | {x["hisse"] for x in p.get("bekleyen", [])}
    haber = kap.haberler(izle, 2) if izle else []
    if not haber:
        return 0
    onceki = rpc("bot_kap_son", p_no=haber[0]["no"])
    yeni = [h for h in haber if onceki and h["no"] > onceki][:5]
    if yeni:
        bildir("\n".join(f"KAP {h['kod']}: {h['konu']} https://www.kap.org.tr/tr/Bildirim/{h['no']}" for h in yeni))
    return len(yeni)

def kontrol():
    durum = rpc("bot_oku")
    alarmlar = durum.get("alarmlar") or []
    try:
        kap_sayi = kap_kontrol(durum)
    except Exception as e:
        kap_sayi = f"KAP okunamadı ({type(e).__name__})"
    gelen = []
    for a in alarmlar:
        f = fiyat_al(a["kod"])
        if f and (f >= a["fiyat"] if a["yon"] == "ustu" else f <= a["fiyat"]):
            gelen.append((a["id"], f"{a['kod']} {f} TL oldu (alarm {a['fiyat']})"))
    if gelen:
        bildir("\n".join(m for _, m in gelen))
        for kimlik, _ in gelen:
            rpc("bot_alarm_sil", p_id=kimlik)
    return f"{len(alarmlar)} alarm, {len(gelen)} tetiklendi, yeni KAP: {kap_sayi}"

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("authorization") != "Bearer " + os.environ["CRON_SECRET"]:
            self.send_response(401); self.end_headers(); return
        try:
            kod, metin = 200, kontrol()
        except Exception as e:
            kod, metin = 500, f"Hata: {type(e).__name__}: {e}"[:200]
        self.send_response(kod)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(metin.encode())
