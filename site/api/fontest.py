"""Fon sinyal kuralını geçmiş aylarda dener. Veri, TEFAS'a yük olmadan parça parça çekilir."""
import calendar, json, os, statistics, sys, time, urllib.request
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
import fon

AYLAR = [(y, m) for y in (2023, 2024, 2025, 2026) for m in range(1, 13) if (2023, 10) <= (y, m) <= (2026, 11)]
ANLIK = [(2023, 12), (2024, 6), (2024, 12), (2025, 6), (2025, 12), (2026, 6)]  # yatırımcı sayısı anlık görüntüleri
STOPAJ = 0.175
ARALIK = 10.5  # TEFAS istekleri arası saniye

def rpc(ad, **p):
    r = urllib.request.Request("https://tmmurjgycedfxjjmmqya.supabase.co/rest/v1/rpc/" + ad,
                               json.dumps({"p_secret": os.environ["CRON_SECRET"], **p}).encode(),
                               {"apikey": "sb_publishable_6vAowyl5ziLMBa9YLWyqXQ_7EotY6CG", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=30) as y:
        govde = y.read()
    return json.loads(govde) if govde else None

def cek(uc, govde):
    time.sleep(ARALIK)
    return fon.post(uc, govde)

def son_gun(y, m):
    g = date(y, m, calendar.monthrange(y, m)[1])
    while g.weekday() > 4:
        g -= timedelta(days=1)
    return g

def getiri(y, m):
    for kaydir in (0, 1):  # ay sonu tatilse bir gün geri
        bas = son_gun(y - (m == 1), 12 if m == 1 else m - 1) - timedelta(days=kaydir)
        son = son_gun(y, m) - timedelta(days=kaydir)
        alan = {"donemGetiri" + d: "0" for d in ("1a", "3a", "6a", "1y", "yb", "3y", "5y")}
        s = cek("fonGetiriBazliBilgiGetir", {"dil": "TR", "fonTipi": "YAT", "kurucuKodu": None, "sfonTurKod": None,
                "fonTurAciklama": None, "islem": 1, "fonTurKod": None, "fonGrubu": None, "basTarih": bas.strftime("%Y%m%d"),
                "bitTarih": son.strftime("%Y%m%d"), "calismaTipi": 1, "getiriOrani": "1", **alan})
        veri = {x["fonKodu"]: [x.get("fonUnvan"), x.get("getiriOrani")] for x in s if x.get("getiriOrani") is not None}
        if veri:
            return veri
    raise RuntimeError(f"{y}-{m} getiri boş")

def yatirimci(y, m):
    g = son_gun(y, m)
    for kaydir in (0, 1, 2):
        t, veri = (g - timedelta(days=kaydir)).strftime("%Y%m%d"), {}
        for bas in (1, 1001, 2001):
            s = cek("fonGnlBlgSiraliGetir", {"fonTipi": "YAT", "fonKodu": None, "aramaMetni": None, "fonTurKod": None,
                    "fonGrubu": None, "sfonTurKod": None, "basTarih": t, "bitTarih": t, "basSira": bas, "bitSira": bas + 999,
                    "fonTurAciklama": None, "dil": "TR", "kurucuKod": None})
            veri.update({x["fonKodu"]: x.get("kisiSayisi") or 0 for x in s})
            if len(s) < 1000:
                break
        if veri:
            return veri
    raise RuntimeError(f"{y}-{m} yatırımcı sayısı boş")

GOREVLER = [(f"k:{y}-{m:02d}", yatirimci, y, m) for y, m in ANLIK] + [(f"g:{y}-{m:02d}", getiri, y, m) for y, m in AYLAR]

def hesapla(d):
    from karne import FAIZ
    faiz = lambda y, m: [r for t, r in FAIZ if t <= f"{y}-{m:02d}-15"][-1]
    ayrim = {"Para piyasası fonu": {}, "Sitedeki sinyal: en iyi türün en iyisi": {}, "AL sinyalli fonların ortalaması": {}, "Mevduat (politika faizi tahmini)": {}}
    for i in range(3, len(AYLAR)):
        y, m = AYLAR[i]
        kisi = d[[f"k:{a}-{b:02d}" for a, b in ANLIK if (a, b) < (y, m)][-1]]
        onceki = [d[f"g:{a}-{b:02d}"] for a, b in AYLAR[i - 3:i]]
        sonraki = d[f"g:{y}-{m:02d}"]
        turler = {}
        for kod, (ad, _) in onceki[-1].items():
            ad = (ad or "").upper()
            rs = [o.get(kod, [None, None])[1] for o in onceki]
            tur = next((t for t, k in fon.TURLER if any(x in ad for x in k)), None)
            if not tur or "SERBEST" in ad or kisi.get(kod, 0) < 1000 or None in rs:
                continue
            g3 = (1 + rs[0] / 100) * (1 + rs[1] / 100) * (1 + rs[2] / 100) - 1
            turler.setdefault(tur, []).append(dict(kod=kod, g1=rs[2] / 100, g3=g3, kisi=kisi[kod], yogun="HİSSE SENEDİ YOĞUN" in ad))
        pp = turler.get("Para piyasası")
        if not pp:
            continue

        def net(f):  # vergi sonrası aylık getiri; o ay verisi olmayan fon 0 sayılır
            r = (sonraki.get(f["kod"], [None, 0])[1] or 0) / 100
            return r - max(r, 0) * (0 if f["yogun"] else STOPAJ)

        en_iyi = max(turler.values(), key=lambda l: statistics.median(f["g3"] for f in l))
        aday = [f for f in en_iyi if f["kisi"] >= 10000] or en_iyi
        m3, m1 = statistics.median(f["g3"] for f in pp), statistics.median(f["g1"] for f in pp)
        al = [f for t, l in turler.items() for f in l if f["g3"] >= m3 and (t == "Para piyasası" or f["g1"] >= m1)]
        sonuc = [net(max(pp, key=lambda f: f["kisi"])), net(max(aday, key=lambda f: f["g3"])),
                 statistics.mean(net(f) for f in al) if al else 0, faiz(y, m) / 100 / 12 * (1 - STOPAJ)]
        for ad, r in zip(ayrim, sonuc):
            ayrim[ad][(y, m)] = r
    satirlar = []
    for ad, seri in ayrim.items():
        deger, tepe, dusus, yil = 1.0, 1.0, 0.0, {}
        for (y, m), r in seri.items():
            deger *= 1 + r
            tepe = max(tepe, deger)
            dusus = min(dusus, deger / tepe - 1)
            yil[y] = yil.get(y, 1.0) * (1 + r)
        satirlar.append(dict(ad=ad, yil={str(y): round((v - 1) * 100) for y, v in yil.items()},
                             toplam=round((deger - 1) * 100), dusus=round(dusus * 100, 1)))
    return dict(tarih=str(date.today()), ay=len(seri), satirlar=satirlar)

def calistir():
    d, basla = rpc("bot_fon_oku"), time.time()
    for anahtar, islev, y, m in GOREVLER:
        if anahtar in d:
            continue
        if time.time() - basla > 200:
            break
        d[anahtar] = islev(y, m)
        rpc("bot_fon_yaz", p_ay=anahtar, p_veri=d[anahtar])
    kalan = sum(a not in d for a, *_ in GOREVLER)
    if kalan:
        return f"kalan {kalan}"
    sonuc = hesapla(d)
    veri = rpc("bot_oku")["data"]
    veri.setdefault("karne", {})["fontest"] = sonuc
    rpc("bot_yaz", p_data=veri)
    return "bitti " + json.dumps(sonuc, ensure_ascii=False)

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("authorization") != "Bearer " + os.environ["CRON_SECRET"]:
            self.send_response(401); self.end_headers(); return
        try:
            kod, metin = 200, calistir()
        except Exception as e:
            kod, metin = 500, f"Hata: {type(e).__name__}: {e}"[:300]
        self.send_response(kod)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(metin.encode())
