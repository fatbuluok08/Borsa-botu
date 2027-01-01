import base64, json, os, runpy, shutil, sys, urllib.request
from http.server import BaseHTTPRequestHandler

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
SB = "https://tmmurjgycedfxjjmmqya.supabase.co"
ANAHTAR = "sb_publishable_6vAowyl5ziLMBa9YLWyqXQ_7EotY6CG"  # herkese açık anahtar

def istek(yol, veri=None, token=None):
    h = {"apikey": ANAHTAR, "Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    r = urllib.request.Request(SB + yol, None if veri is None else json.dumps(veri).encode(), h)
    with urllib.request.urlopen(r, timeout=20) as y:
        govde = y.read()
    return json.loads(govde) if govde else None

def rpc(ad, **p):
    return istek("/rest/v1/rpc/" + ad, {"p_secret": os.environ["CRON_SECRET"], **p})

def bildir(metin):
    konu = os.environ.get("NTFY_TOPIC")
    if not konu or not metin:
        return
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + konu, metin.encode(), {"Title": "Borsa Sinyal"}), timeout=10)
    except Exception:
        pass

def haberler(once, p, cz, rapor, hafta=None):
    """Yeni işlem ve emirleri, cuma günü de haftalık özeti metne döker."""
    if "rapor" not in once:
        return "Bildirimler açıldı. Yeni sanal alım-satım ve cuma raporu buraya gelecek."
    eski_p, eski_c = once.get("portfoy") or {}, once.get("cuzdan") or {}
    s = [f"{i['islem']} {i['hisse']} {i['fiyat']} TL" for i in p["islemler"][len(eski_p.get("islemler", [])):]]
    s += [f"Fon {i['islem']} {i['kod']} {i['fiyat']}" for i in (cz or {}).get("islemler", [])[len(eski_c.get("islemler", [])):]]
    bekleyen = [x["hisse"] for x in p["bekleyen"]]
    if bekleyen and bekleyen != [x["hisse"] for x in eski_p.get("bekleyen", [])]:
        s.append("Sonraki açılışta alınacak: " + ", ".join(bekleyen))
    gunler = sorted(rapor)
    if hafta and once.get("haftalik") != hafta:
        ilk, simdi = rapor[gunler[0]], rapor[gunler[-1]]
        deg = lambda a: f"{(simdi[a] / ilk[a] - 1) * 100:+.2f}%"
        s.append(f"Haftalık rapor (başlangıçtan beri): hisse {deg('b')}, fon {deg('f')}, BIST 100 {deg('x')}")
    return "\n".join(s)

def sapmalar(bes, sonuc):
    """Hedef dağılımdan 5 puandan fazla sapan BES hesaplarını metne döker (devlet katkısı hariç)."""
    fiyat = {k: v.get("fiyat") for k, v in (sonuc or {}).get("fonlar", {}).items()}
    mesaj = []
    for h in (bes or {}).get("hesaplar", []):
        deger = {}
        for x in h.get("fonlar", []):
            if not x.get("devlet"):
                d = x["adet"] * fiyat[x["kod"]] if x.get("adet") and fiyat.get(x["kod"]) else x.get("tutar") or 0
                deger[x["kod"]] = deger.get(x["kod"], 0) + d
        hedef, toplam = h.get("hedef"), sum(deger.values())
        if not hedef or not toplam:
            continue
        fark = {k: deger.get(k, 0) / toplam * 100 - hedef.get(k, 0) for k in set(deger) | set(hedef)}
        sapan = [f"{k} {v:+.0f} puan" for k, v in sorted(fark.items(), key=lambda a: -abs(a[1])) if abs(v) > 5]
        if sapan:
            mesaj.append(f"BES {h['ad']} hedeften saptı: " + ", ".join(sapan))
    return "\n".join(mesaj)

def calis(onceki, takip=(), bes=None, token=None):
    import yfinance as yf
    import bot
    yf.set_tz_cache_location("/tmp")
    os.makedirs("/tmp/data", exist_ok=True)
    shutil.copy(os.path.join(KOK, "hisseler.txt"), "/tmp/hisseler.txt")
    os.chdir("/tmp")
    if os.path.exists(bot.DOSYA):
        os.remove(bot.DOSYA)
    if onceki:
        json.dump(onceki["portfoy"], open(bot.DOSYA, "w"))
    bot.YASAK_GUN, bot.GUC = set(), None
    bot.main()
    runpy.run_path(os.path.join(KOK, "tara.py"))
    import cuzdan, fon, teknik
    onceki = onceki or {}
    p = json.load(open(bot.DOSYA))
    try:
        tk = teknik.tablo(open("hisseler.txt").read().split())
    except Exception:
        tk = onceki.get("teknik", [])
    # İlk deneme alımı: teknik puanı en yüksek, temel analizden geçen 2 hisse sonraki açılışta alınır
    if tk and not p.get("deneme") and not p["pozisyon"] and not p["bekleyen"]:
        for r in tk:
            if len(p["bekleyen"]) >= 2 or r["puan"] <= 0:
                break
            puan, ozet = bot.temel(r["hisse"])
            if puan is not None:
                p["bekleyen"].append(dict(hisse=r["hisse"], kapanis=r["fiyat"], atr=r["atr"], temel=ozet + " · deneme alımı"))
        if p["bekleyen"]:
            p["deneme"] = p["son_gun"]
    eski = onceki.get("cuzdan")
    try:
        fonlar = fon.topla([z["kod"] for z in (eski or {}).get("pozisyon", []) + (eski or {}).get("bekleyen", [])])
        cz = cuzdan.islet(eski, fonlar)
    except Exception as e:
        fonlar, cz = {**onceki.get("fonlar", {}), "hata": str(e)[:300]}, eski
    x = bot.endeks_ayarla()
    rapor = dict(onceki.get("rapor", {}))
    rapor[p["son_gun"]] = {"b": round(p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values()), 2),
                           "f": round(cz["nakit"] + sum(z["adet"] * z["son"] for z in cz["pozisyon"]), 2) if cz else 5000,
                           "x": round(float(x.asof(p["son_gun"])), 2)}
    from datetime import datetime, timedelta, timezone
    tsi = datetime.now(timezone.utc) + timedelta(hours=3)
    # Haftalık özet: cuma akşamı (tatil olsa da) haftada bir kez
    hafta = "%d-%d" % tsi.isocalendar()[:2] if tsi.weekday() == 4 and tsi.hour >= 18 else None
    mesaj = haberler(onceki, p, cz, rapor, hafta)
    from datetime import datetime, timezone
    import kap
    tarama = json.load(open("data/tarama.json"))
    izle = set(takip) | set(p["pozisyon"]) | {x["hisse"] for x in p["bekleyen"]} | {x["Hisse"] for x in tarama["satirlar"]}
    try:
        haber, kap_hata = kap.haberler(izle), ""
    except Exception as e:
        haber, kap_hata = onceki.get("kap", []), str(e)[:200]
    import karne
    from datetime import date, timedelta
    kr = onceki.get("karne") or {}
    if kr.get("tarih", "") < str(date.today() - timedelta(days=7)):  # haftada bir
        try:
            kr = {**karne.hesapla(open("hisseler.txt").read().split()), "test": kr.get("test"), "fontest": kr.get("fontest"), "fren": kr.get("fren"), "iz": kr.get("iz"), "zaman": kr.get("zaman")}
        except Exception as e:
            kr = {**kr, "hata": str(e)[:200]}
    try:
        kur, altin = (yf.Ticker(k).history(period="1y")["Close"].dropna() for k in ("TRY=X", "GC=F"))
        for s in (kur, altin):
            s.index = s.index.tz_localize(None).normalize()
        for g, r in rapor.items():
            r["u"] = round(float(kur.asof(g)), 4)
            r["a"] = round(float(altin.asof(g)) * r["u"] / 31.1035, 2)  # gram altın TL
    except Exception:
        pass
    bes_sonuc = onceki.get("bes")
    kodlar = sorted({x["kod"] for h in (bes or {}).get("hesaplar", []) for x in h.get("fonlar", [])} | {k for h in (bes or {}).get("hesaplar", []) for k in h.get("hedef", {})})
    if kodlar:
        import time, bes as bes_modul
        try:
            time.sleep(12)
            bes_sonuc = bes_modul.degerlendir(kodlar)
        except Exception as e:
            bes_sonuc = {**(bes_sonuc or {}), "hata": str(e)[:200]}
    yapay = onceki.get("ai") or {}
    if yapay.get("saat", "") < (tsi - timedelta(hours=4)).isoformat():
        import ai
        ozet = dict(
            bist100=tarama.get("trend"),
            hisseler=[dict(kod=r["hisse"], fiyat=r["fiyat"], teknik=r["karar"], destek=r["destek"], direnc=r["direnc"],
                           pozisyon={a: round(p["pozisyon"][r["hisse"]][a], 2) for a in ("giris", "stop", "hedef")} if r["hisse"] in p["pozisyon"] else None)
                      for r in tk if r["hisse"] in izle],
            fon_turleri=[{a: t[a] for a in ("ad", "g1", "g3", "g6")} for t in fonlar.get("turler", [])],
            fon_cuzdani=[z["kod"] + " " + z["tur"] for z in (cz or {}).get("pozisyon", [])],
            bes=[{a: f.get(a) for a in ("kod", "tur", "g3", "y1", "genel")} for f in (bes_sonuc or {}).get("fonlar", {}).values()],
            not_="Politika faizi %36, yıllık enflasyon %30,08")
        try:
            yapay = dict(ai.yorumla(ozet, token), saat=tsi.isoformat())
        except Exception as e:
            yapay = dict(metin=ai.kural_ozeti(ozet), model="Otomatik kural özeti (yapay zekâ değil)", saat=tsi.isoformat(), hata=str(e)[:250])
    bes_hafta = onceki.get("bes_sapma")
    sapma = sapmalar(bes, bes_sonuc)
    hafta_no = "%d-%d" % tsi.isocalendar()[:2]
    if sapma and bes_hafta != hafta_no:  # haftada en fazla bir hatırlatma
        mesaj, bes_hafta = (mesaj + "\n" if mesaj else "") + sapma, hafta_no
    rpc("bot_yaz", p_data={"bes_sapma": bes_hafta, "ai": yapay, "bes": bes_sonuc, "haftalik": hafta or onceki.get("haftalik"), "karne": kr, "kap": haber, "kap_hata": kap_hata, "temettu": kap.temettu(izle), "zaman": datetime.now(timezone.utc).isoformat(), "rapor": rapor, "endeks": [round(float(v), 2) for v in x.tail(90)], "portfoy": p, "tarama": json.load(open("data/tarama.json")), "teknik": tk, "fonlar": fonlar, "cuzdan": cz})
    bildir(mesaj)

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            durum = rpc("bot_oku")
            gelen = self.headers.get("authorization", "").removeprefix("Bearer ")
            # İzin: ilk kurulum (hiç veri yok), zamanlayıcı veya giriş yapmış sahip
            yetkili = durum["data"] is None or gelen == os.environ["CRON_SECRET"]
            if not yetkili and gelen:
                try:
                    kimlik = istek("/auth/v1/user", token=gelen)["id"]
                    iddia = json.loads(base64.urlsafe_b64decode(gelen.split(".")[1] + "=="))
                    yetkili = kimlik == durum["owner"] and iddia.get("aal") == "aal2"
                except Exception:
                    pass
            if not yetkili:
                return self.yanit(401, "Yetkisiz")
            calis(durum["data"], durum.get("takip") or [], durum.get("bes"), self.headers.get("x-vercel-oidc-token"))
            self.yanit(200, "Tamam")
        except BaseException as e:
            self.yanit(500, f"Hata: {type(e).__name__}: {e}"[:300])

    def yanit(self, kod, metin):
        self.send_response(kod)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(metin.encode())
