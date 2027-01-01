import json, os
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import yfinance as yf

MAKS_GUN = 0         # 0: süre sınırı yok
DURDUR = "dusus"     # zarar freni: None, "zarar" veya "dusus"
IZ_SUREN = False      # True: sabit hedef yerine yükselen zarar-kes
YASAK_GUN = set()     # yeni sinyal üretilmeyen günler (piyasa filtresi)
# TCMB PPK karar günleri (2027 ilk yarı): karar günü ve önceki gün yeni alım yapılmaz
PPK = [pd.Timestamp(t) for t in ("2027-01-21", "2027-03-18", "2027-04-22", "2027-06-10")]
DOSYA = "data/portfoy.json"
SERMAYE, KOMISYON, MAKS_POZ = 5_000, 0.002, 2
FREN = False           # zirveden %5 düşünce işlem riskini yarıya indir
FAIZ_NET = 0.36 * 0.85  # boştaki nakit için varsayılan yıllık net faiz
GUC = None            # BIST 100'ün 3 aylık getirisi
MIN_CIRO = 50_000_000  # son 20 günde ortalama günlük işlem tutarı (TL)
RISK, KAYMA = 50, 0.001  # işlem başı azami risk (TL), fiyat kayması

def gostergeler(d):
    d = d.dropna().copy()
    # BIST günlük sınırı ±%10: %25'i aşan sıçramalar veri hatası veya düzeltilmemiş bölünmedir
    c = d.Close
    d = d[~(((c / c.shift() - 1).abs() > 0.25) & ((c.shift(-1) / c.shift() - 1).abs() < 0.15))]
    r = d.Close / d.Close.shift()
    kat = r.where((r - 1).abs() > 0.25, 1).fillna(1)[::-1].cumprod()[::-1].shift(-1).fillna(1)
    for a in ("Open", "High", "Low", "Close"):
        d[a] = d[a] * kat
    d["Volume"] = d.Volume / kat
    c = d.Close
    d["guc"] = c / c.shift(63) - 1
    d["s50"], d["s200"] = c.rolling(50).mean(), c.rolling(200).mean()
    fark = c.diff()
    art = fark.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    az = (-fark.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    d["rsi"] = 100 - 100 / (1 + art / az)
    d["macd"] = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    d["msin"] = d.macd.ewm(span=9, adjust=False).mean()
    tr = pd.concat([d.High - d.Low, (d.High - c.shift()).abs(), (d.Low - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()
    d["hacim"] = d.Volume / d.Volume.rolling(20).mean()
    d["al"] = ((c > d.s50) & (d.s50 > d.s200) & (d.macd > d.msin) & (d.macd.shift(3) <= d.msin.shift(3))
               & d.rsi.between(45, 70) & (d.hacim > 1) & ((c * d.Volume).rolling(20).mean() >= MIN_CIRO))
    return d

def temel(kod):
    """Temel analiz puanı (0-1). Alınmayacak hisse için puan None döner."""
    try:
        i = yf.Ticker(kod + ".IS").info or {}
    except Exception:
        i = {}
    # Bilançosu döviz olan şirkette Yahoo'nun F/K ve PD/DD oranı yanıltıcı olabilir
    ayni_kur = i.get("financialCurrency") in (None, i.get("currency"))
    olcutler = [
        ("F/K", i.get("trailingPE") if ayni_kur else None, lambda v: 0 < v <= 15),
        ("PD/DD", i.get("priceToBook") if ayni_kur else None, lambda v: 0 < v <= 3),
        ("ÖK kârlılığı", i.get("returnOnEquity"), lambda v: v >= 0.20),
        ("kâr marjı", i.get("profitMargins"), lambda v: v >= 0.08),
        ("satış büyümesi", i.get("revenueGrowth"), lambda v: v > 0),
        ("borç/özkaynak", i.get("debtToEquity"), lambda v: v <= 150),
        ("FD/FAVÖK", i.get("enterpriseToEbitda"), lambda v: 0 < v <= 10),
        ("aktif kârlılığı", i.get("returnOnAssets"), lambda v: v >= 0.05),
        ("serbest nakit akışı", i.get("freeCashflow"), lambda v: v > 0),
        ("cari oran", i.get("currentRatio"), lambda v: v >= 1),
    ]
    sonuc = [(ad, gecti(v)) for ad, v, gecti in olcutler if v is not None]
    roe = i.get("returnOnEquity")
    if len(sonuc) < 3 or (roe is not None and roe < 0):
        return None, ""  # veri yetersiz veya zarar ediyor
    puan = sum(g for _, g in sonuc) / len(sonuc)
    if puan < 0.6:
        return None, ""
    kalan = ", ".join(ad for ad, g in sonuc if not g) or "yok"
    return puan, f"Temel {sum(g for _, g in sonuc)}/{len(sonuc)}, geçemediği: {kalan}"

def gun_isle(p, veri, gun):
    gerekli = set(p["pozisyon"]) | {x["hisse"] for x in p["bekleyen"]}
    bar = {k: veri[k].loc[gun] for k in gerekli if k in veri and gun in veri[k].index}
    tarih = str(gun.date())
    def kaydet(tur, kod, adet, fiyat, neden):
        p["islemler"].append(dict(tarih=tarih, islem=tur, hisse=kod, adet=adet, fiyat=round(float(fiyat), 2), neden=neden))
    # Bölünme/temettü düzeltmesi: açık pozisyonları yeni fiyat ölçeğine çevir
    for k, z in p["pozisyon"].items():
        g = pd.Timestamp(z["tarih"])
        if k in veri and g in veri[k].index:
            o = float(veri[k].Close.loc[g]) / z["ref"]
            if abs(o - 1) > 0.005:
                for a in ("giris", "stop", "hedef", "son", "ref"):
                    z[a] *= o
                z["adet"] /= o
    # Dünkü sinyalleri bugünün açılışından al
    ppk = any((t - gun).days in (0, 1) for t in PPK)
    for s in [] if ppk else p["bekleyen"]:
        k = s["hisse"]
        if k not in bar or len(p["pozisyon"]) >= MAKS_POZ:
            continue
        f = float(bar[k].Open) * (1 + KAYMA)
        stop = f * (1 - 2 * s["atr"])
        maliyet, net = f * (1 + KOMISYON), (1 - KAYMA) * (1 - KOMISYON)
        risk = maliyet - stop * net  # hisse başı risk, masraflar dahil
        hedef = (maliyet + 2 * risk) / net  # masraflardan sonra 1:2
        deger = p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values())
        p["zirve"] = max(p.get("zirve", SERMAYE), deger)
        butce = RISK / 2 if FREN and deger < 0.95 * p["zirve"] else RISK
        adet = int(min(butce / risk, min(deger / MAKS_POZ, p["nakit"]) / maliyet))
        if stop <= 0 or adet < 1:
            continue
        p["nakit"] -= adet * maliyet
        p["pozisyon"][k] = dict(tarih=tarih, adet=adet, giris=f, son=f, ref=float(bar[k].Close),
                                stop=stop, hedef=hedef, atr=s["atr"])
        kaydet("AL", k, adet, f, s["temel"])
    p["bekleyen"] = []
    # Çıkışlar (aynı gün ikisi de görülürse kötümser davran: önce stop)
    for k, z in list(p["pozisyon"].items()):
        if k not in bar:
            continue
        b, f = bar[k], None
        if b.Low <= z["stop"]:
            f, neden = min(float(b.Open), z["stop"]), "zarar-kes"
        elif not IZ_SUREN and b.High >= z["hedef"]:
            f, neden = max(float(b.Open), z["hedef"]), "hedef"
        elif MAKS_GUN and (gun - pd.Timestamp(z["tarih"])).days >= MAKS_GUN:
            f, neden = float(b.Close), "süre"
        if f:
            f *= 1 - KAYMA
            p["nakit"] += z["adet"] * f * (1 - KOMISYON)
            kaydet("SAT", k, round(z["adet"], 2), f, neden)
            p["islemler"][-1].update(giris=round(float(z["giris"]), 2),
                                     kz=round(float(z["adet"] * (f * (1 - KOMISYON) - z["giris"] * (1 + KOMISYON))), 2))
            del p["pozisyon"][k]
        else:
            z["son"] = float(b.Close)
            if IZ_SUREN:
                z["stop"] = max(z["stop"], z["son"] * (1 - 3 * z["atr"]))

def frenli(p, gun):
    """Zarar freni: yeni alım durdurulmalı mı?"""
    if DURDUR == "zarar":  # son 14 günde 2 veya daha fazla zarar-kes
        return sum(i["islem"] == "SAT" and i["neden"] == "zarar-kes" and (gun - pd.Timestamp(i["tarih"])).days <= 14 for i in p["islemler"]) >= 2
    if DURDUR == "dusus":  # portföy zirvesinin %3 altında
        deger = p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values())
        p["tepe"] = max(p.get("tepe", deger), deger)
        return deger < 0.97 * p["tepe"]
    return False

def sinyal_uret(p, veri, gun):
    if frenli(p, gun):
        return
    if gun in YASAK_GUN:
        return
    adaylar = [(float(d.loc[gun].hacim), k, d.loc[:gun]) for k, d in veri.items()
               if gun in d.index and k not in p["pozisyon"] and d.al.at[gun] and (GUC is None or d.guc.at[gun] > GUC.asof(gun))]
    if len(p["pozisyon"]) + len(p["bekleyen"]) >= MAKS_POZ:
        return
    puanli = []
    for _, k, d in sorted(adaylar, key=lambda a: -a[0]):
        puan, ozet = temel(k)
        if puan is not None:
            puanli.append((puan, k, d, ozet))
    # Önce temel puanı yüksek olan, eşitse hacmi güçlü olan
    for _, k, d, ozet in sorted(puanli, key=lambda a: -a[0]):
        if len(p["pozisyon"]) + len(p["bekleyen"]) >= MAKS_POZ:
            break
        x = d.iloc[-1]
        p["bekleyen"].append(dict(hisse=k, kapanis=round(float(x.Close), 2), atr=float(x.atr / x.Close), temel=ozet))

def endeks_ayarla():
    """Piyasa filtresi ve güç kıyası için BIST 100 verisini yükler."""
    global YASAK_GUN, GUC
    x = yf.Ticker("XU100.IS").history(period="10y")["Close"].dropna()
    x.index = x.index.tz_localize(None).normalize()
    if len(x) < 200:
        raise SystemExit("BIST 100 verisi alınamadı")
    YASAK_GUN = set(x.index[x <= x.rolling(200).mean()])
    GUC = x / x.shift(63) - 1
    return x

def main():
    kodlar = open("hisseler.txt").read().split()
    ham = yf.download([k + ".IS" for k in kodlar], period="2y", auto_adjust=True, group_by="ticker", progress=False)
    veri = {k: gostergeler(ham[k + ".IS"]) for k in kodlar if k + ".IS" in ham.columns.get_level_values(0)}
    veri = {k: d for k, d in veri.items() if len(d)}
    if not veri:
        raise SystemExit("Veri alınamadı")
    if os.path.exists(DOSYA):
        p = json.load(open(DOSYA, encoding="utf-8"))
    else:
        p = dict(sermaye=SERMAYE, nakit=SERMAYE, son_gun=None, pozisyon={}, bekleyen=[], islemler=[], egri={})
    gunler = sorted(set().union(*[d.index for d in veri.values()]))
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    if gunler[-1].date() == simdi.date() and (simdi.hour, simdi.minute) < (18, 25):
        gunler = gunler[:-1]  # gün henüz kapanmadı
    # Elinizdeki veya alınacak bir hissenin verisi henüz gelmediyse o günü sonraya bırak (en çok 3 gün)
    gerekli = set(p["pozisyon"]) | {x["hisse"] for x in p["bekleyen"]}
    while gunler and (simdi.date() - gunler[-1].date()).days < 3 and any(k in veri and gunler[-1] not in veri[k].index for k in gerekli):
        gunler = gunler[:-1]
    yeni = [g for g in gunler if str(g.date()) > p["son_gun"]] if p["son_gun"] else gunler[-1:]
    for g in yeni:
        if p["son_gun"]:
            p["nakit"] *= (1 + FAIZ_NET) ** ((g - pd.Timestamp(p["son_gun"])).days / 365)
        gun_isle(p, veri, g)
        sinyal_uret(p, veri, g)
        p["son_gun"] = str(g.date())
        p["egri"][p["son_gun"]] = round(p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values()), 2)
    os.makedirs("data", exist_ok=True)
    json.dump(p, open(DOSYA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Son gün:", p["son_gun"], "| Sinyal:", [s["hisse"] for s in p["bekleyen"]])

if __name__ == "__main__":
    main()
