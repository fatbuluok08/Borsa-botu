"""Borsa saatlerinde fiyat alarmlarını kontrol eder; tetiklenen alarm bir kez bildirilip silinir."""
import json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone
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

def seviye_kontrol(durum):
    """Borsa saatlerinde sanal ve defterdeki pozisyonların zarar-kes / hedef seviyelerini izler."""
    simdi = datetime.now(timezone.utc) + timedelta(hours=3)
    if simdi.weekday() > 4 or not (10, 0) <= (simdi.hour, simdi.minute) <= (18, 15):
        return 0
    d = durum.get("data") or {}
    atr = {t["hisse"]: t["atr"] for t in d.get("teknik", [])}
    izle = [("Sanal", k, z["stop"], z["hedef"]) for k, z in (d.get("portfoy") or {}).get("pozisyon", {}).items()]
    for r in durum.get("defter") or []:
        if r["kod"] in atr:  # defterde seviye yok: 2 ATR zarar-kes, 1:2 hedef
            stop = r["fiyat"] * (1 - 2 * atr[r["kod"]])
            izle.append(("Defterinizdeki", r["kod"], stop, r["fiyat"] + 2 * (r["fiyat"] - stop)))
    mesajlar = []
    for tur, kod, stop, hedef in izle:
        f = fiyat_al(kod)
        seviye = None if not f else "zarar-kes" if f <= stop else "hedef" if f >= hedef else None
        if seviye and rpc("bot_uyari", p_anahtar=f"{tur}:{kod}:{seviye}:{simdi.date()}"):
            mesajlar.append(f"{tur} {kod}: {f} TL, {seviye} seviyesine geldi (zarar-kes {stop:.2f}, hedef {hedef:.2f})")
    if mesajlar:
        bildir("\n".join(mesajlar))
    return len(mesajlar)

def yorum(kod, fiyat, deg, bist, giris, stop, hedef, atr):
    """Tek hisse için plan yorumu."""
    goreli = deg - bist
    guc = "endeksten güçlü" if goreli > 0.5 else "endeksten zayıf" if goreli < -0.5 else "endeksle uyumlu"
    if fiyat <= stop:
        plan = f"ZARAR-KES {stop:.2f} altında, plan: çıkış"
    elif fiyat >= hedef:
        plan = f"HEDEF {hedef:.2f} geldi, plan: kâr al"
    elif fiyat - stop < 0.3 * (giris - stop):
        plan = f"zarar-kese yaklaştı ({stop:.2f}), dikkat"
    else:
        plan = f"plan dahilinde: {stop:.2f} altında sat, hedef {hedef:.2f}"
    yeni = fiyat * (1 - 3 * atr) if atr else 0
    if fiyat > giris and yeni > stop:
        plan += f". Yükseliş sürerse zarar-kesi şuraya çekebilirsiniz: {yeni:.2f}"
    return f"{kod} {fiyat:.2f} · bugün %{deg:+.1f}, {guc} · alıştan %{(fiyat / giris - 1) * 100:+.1f} · {plan}."

def ozet_bildir(durum):
    """Borsa saatlerinde elinizdeki her hisse için kısa yorum gönderir."""
    simdi = datetime.now(timezone.utc) + timedelta(hours=3)
    if simdi.weekday() > 4 or not (10, 15) <= (simdi.hour, simdi.minute) <= (18, 15):
        return 0
    d = durum.get("data") or {}
    atr = {t["hisse"]: t["atr"] for t in d.get("teknik", [])}
    izle = [(k + " (sanal)", k, z["giris"], z["stop"], z["hedef"]) for k, z in (d.get("portfoy") or {}).get("pozisyon", {}).items()]
    for r in durum.get("defter") or []:
        if r["kod"] in atr:  # defterde seviye yok: 2 ATR zarar-kes, 1:2 hedef
            stop = r["fiyat"] * (1 - 2 * atr[r["kod"]])
            izle.append((r["kod"] + " (sizin)", r["kod"], r["fiyat"], stop, r["fiyat"] + 2 * (r["fiyat"] - stop)))
    if not izle:
        return 0
    import yfinance as yf
    yf.set_tz_cache_location("/tmp")

    def fiyat_degisim(sembol):
        h = yf.Ticker(sembol).history(period="5d")["Close"].dropna()
        if len(h) < 2 or h.index[-1].date() != simdi.date():  # tatil veya henüz veri yok
            return None
        return float(h.iloc[-1]), float((h.iloc[-1] / h.iloc[-2] - 1) * 100)

    endeks = fiyat_degisim("XU100.IS")
    if not endeks:
        return 0
    satirlar = []
    for ad, kod, giris, stop, hedef in izle:
        v = fiyat_degisim(kod + ".IS")
        if v:
            satirlar.append(yorum(ad, v[0], v[1], endeks[1], giris, stop, hedef, atr.get(kod)))
    if satirlar:
        trend = (d.get("tarama") or {}).get("trend", "")
        bildir(f"{simdi:%H:%M} · BIST 100 %{endeks[1]:+.1f}" + (f" (ana trend {trend})" if trend else "") + "\n" + "\n".join(satirlar))
    return len(satirlar)

def kontrol():
    durum = rpc("bot_oku")
    alarmlar = durum.get("alarmlar") or []
    try:
        kap_sayi = kap_kontrol(durum)
    except Exception as e:
        kap_sayi = f"KAP okunamadı ({type(e).__name__})"
    try:
        seviye = seviye_kontrol(durum)
    except Exception as e:
        seviye = f"seviye okunamadı ({type(e).__name__})"
    try:
        ozet = ozet_bildir(durum)
    except Exception as e:
        ozet = f"gönderilemedi ({type(e).__name__})"
    gelen = []
    for a in alarmlar:
        f = fiyat_al(a["kod"])
        if f and (f >= a["fiyat"] if a["yon"] == "ustu" else f <= a["fiyat"]):
            gelen.append((a["id"], f"{a['kod']} {f} TL oldu (alarm {a['fiyat']})"))
    if gelen:
        bildir("\n".join(m for _, m in gelen))
        for kimlik, _ in gelen:
            rpc("bot_alarm_sil", p_id=kimlik)
    return f"{len(alarmlar)} alarm, {len(gelen)} tetiklendi, yeni KAP: {kap_sayi}, seviye uyarısı: {seviye}, özet: {ozet}"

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
