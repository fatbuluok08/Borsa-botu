"""TEFAS fon karşılaştırması. Belgelenmemiş herkese açık uçları normal istekle okur."""
import json, statistics, time, urllib.request
from datetime import date, timedelta

# SPK'nın 17 Eylül 2026 kararıyla TEFAS'ta kapatılıp tasfiyeye alınan kurucular
KAPATILAN = ("A1 CAPITAL PORTFÖY", "A1 PORTFÖY", "ATLAS PORTFÖY", "BULLS PORTFÖY",
             "HEDEF PORTFÖY", "PARDUS PORTFÖY", "PUSULA PORTFÖY", "TERA PORTFÖY")
TURLER = [("Para piyasası", ("PARA PİYASASI",)), ("Altın ve kıymetli maden", ("ALTIN", "KIYMETLİ MADEN")),
          ("Döviz ve eurobond", ("DÖVİZ", "EUROBOND", "DIŞ BORÇLANMA")), ("Borçlanma araçları", ("BORÇLANMA",)),
          ("Yabancı hisse", ("YABANCI HİSSE",)), ("Hisse senedi", ("HİSSE",))]

def post(uc, govde):
    r = urllib.request.Request("https://www.tefas.gov.tr/api/funds/" + uc, json.dumps(govde).encode(), {
        "Content-Type": "application/json", "Accept": "application/json",
        "Referer": "https://www.tefas.gov.tr/tr/", "User-Agent": "borsa-sinyal/1.0 (kisisel)"})
    with urllib.request.urlopen(r, timeout=30) as y:
        metin = y.read().decode("utf-8", "replace")
    try:
        return json.loads(metin).get("resultList") or []
    except ValueError:
        raise RuntimeError("TEFAS veri yerine sayfa döndürdü (bot koruması olabilir)")

def getiriler(tip="YAT"):
    alan = {"donemGetiri" + d: "1" for d in ("1a", "3a", "6a", "1y", "yb", "3y", "5y")}
    return post("fonGetiriBazliBilgiGetir", {"dil": "TR", "fonTipi": tip, "kurucuKodu": None, "sfonTurKod": None,
                "fonTurAciklama": None, "islem": 1, "fonTurKod": None, "fonGrubu": None, "basTarih": None,
                "bitTarih": None, "calismaTipi": 2, "getiriOrani": "1", **alan})

def ucretler(gun, tip="YAT"):
    return post("fonYonetimBazliBilgiGetir", {"dil": "TR", "fonTipi": tip, "islem": 1, "kurucuKodu": None,
                "sfonTurKod": None, "fonTurKod": None, "fonGrubu": None, "fonTurAciklama": None,
                "basTarih": gun, "bitTarih": gun, "calismaTipi": 1})

def bilgiler(tip="YAT"):
    gun, istek = date.today(), 0
    while istek < 3:
        if gun.weekday() < 5:
            g, satirlar = gun.strftime("%Y%m%d"), []
            istek += 1
            for bas in (1, 1001, 2001):
                sayfa = post("fonGnlBlgSiraliGetir", {"fonTipi": tip, "fonKodu": None, "aramaMetni": None,
                             "fonTurKod": None, "fonGrubu": None, "sfonTurKod": None, "basTarih": g, "bitTarih": g,
                             "basSira": bas, "bitSira": bas + 999, "fonTurAciklama": None, "dil": "TR", "kurucuKod": None})
                satirlar += sayfa
                if len(sayfa) < 1000:
                    break
            if satirlar:
                return g, {s["fonKodu"]: s for s in satirlar}
        gun -= timedelta(days=1)
    raise RuntimeError("Güncel fon listesi boş geldi")

def ucret_oku(satir):
    """Uygulanan yıllık yönetim ücreti (%). TEFAS sayı ya da virgüllü metin döndürebilir."""
    try:
        v = float(str(satir.get("uygulananYu1Y")).replace("%", "").replace(",", ".").strip())
    except ValueError:
        return None
    return v if 0 < v < 15 else None

def topla(tutulan=()):
    gun, bilgi = bilgiler()
    time.sleep(2)
    getiri = getiriler()
    try:
        time.sleep(2)
        ucret = ucretler(gun)
    except Exception:
        ucret = []
    ucret_harita = {s.get("fonKodu"): ucret_oku(s) for s in ucret}
    fonlar = {}
    for s in getiri:
        kod, ad = s.get("fonKodu"), (s.get("fonUnvan") or "").upper()
        kisi = (bilgi.get(kod) or {}).get("kisiSayisi") or 0
        # Serbest fonlar nitelikli yatırımcıya özeldir; çok küçük fonlar da elenir
        if "SERBEST" in ad or kisi < 1000 or ad.startswith(KAPATILAN) or s.get("getiri1a") is None or s.get("getiri3a") is None:
            continue
        tur = next((t for t, kelimeler in TURLER if any(k in ad for k in kelimeler)), None)
        if tur:
            fonlar.setdefault(tur, []).append(dict(fiyat=(bilgi.get(kod) or {}).get("fiyat"), kod=kod, ad=s.get("fonUnvan"), kisi=int(kisi), ucret=ucret_harita.get(kod),
                                                   g1=s.get("getiri1a"), g3=s.get("getiri3a"), g6=s.get("getiri6a")))
    turler = []
    orta_deger = lambda l, a: statistics.median([f[a] for f in l])
    pp = fonlar.get("Para piyasası")
    for tur, l in fonlar.items():
        for f in l:
            if f["g1"] < 0 and f["g3"] < 0:
                f["sinyal"] = "UZAK DUR"
            elif pp and f["g3"] >= orta_deger(pp, "g3") and (tur == "Para piyasası" or f["g1"] >= orta_deger(pp, "g1")):
                f["sinyal"] = "AL"
            else:
                f["sinyal"] = "BEKLE"
    for tur, liste in fonlar.items():
        orta = lambda a: round(statistics.median(v), 2) if (v := [f[a] for f in liste if f[a] is not None]) else None
        secim = [("En çok yatırımcı", max(liste, key=lambda f: f["kisi"]))]
        if ucretli := [f for f in liste if f["ucret"] is not None]:
            secim.append(("En düşük yönetim ücreti", min(ucretli, key=lambda f: (f["ucret"], -f["kisi"]))))
        if uzun := [f for f in liste if f["g3"] is not None]:
            secim.append(("3 ayda en çok kazandıran", max(uzun, key=lambda f: f["g3"])))
        turler.append(dict(ad=tur, sayi=len(liste), g1=orta("g1"), g3=orta("g3"), g6=orta("g6"),
                           secim=[dict(neden=n, **f) for n, f in secim]))
    if not turler:
        raise RuntimeError("Fonlar sınıflandırılamadı")
    kodlar = {s["kod"] for t in turler for s in t["secim"]} | set(tutulan)
    sinyaller = {f["kod"]: f["sinyal"] for l in fonlar.values() for f in l if f["kod"] in kodlar}
    return dict(tarih=gun, sinyaller=sinyaller, fiyatlar={k: bilgi[k].get("fiyat") for k in kodlar if k in bilgi}, turler=sorted(turler, key=lambda t: -(t["g3"] or -999)),
                alanlar=dict(getiri=list(getiri[0]), ucret=list(ucret[0]) if ucret else [], durum=sorted({str(s.get("tefasDurum")) for s in getiri})))
