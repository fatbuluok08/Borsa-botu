import json, os
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import yfinance as yf

DOSYA = "data/portfoy.json"
SERMAYE, KOMISYON, MAKS_POZ = 5_000, 0.002, 2
RISK, KAYMA = 50, 0.001  # işlem başı azami risk (TL), fiyat kayması

def gostergeler(d):
    d = d.dropna().copy()
    c = d.Close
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
    return d

def teknik(d):
    if len(d) < 200:
        return False
    x, o = d.iloc[-1], d.iloc[-4]
    return bool(x.Close > x.s50 > x.s200 and x.macd > x.msin and o.macd <= o.msin
                and 45 <= x.rsi <= 70 and x.hacim > 1)

def temel(kod):
    """Güncel bilanço oranları. Veri yoksa eleme yapmaz, not düşer."""
    try:
        i = yf.Ticker(kod + ".IS").info
    except Exception:
        i = {}
    fk, pddd, roe = i.get("trailingPE"), i.get("priceToBook"), i.get("returnOnEquity")
    if (fk is not None and not 0 < fk <= 25) or (pddd is not None and pddd > 8) or (roe is not None and roe < 0):
        return False, ""
    yaz = lambda v: "veri yok" if v is None else f"{v:.2f}"
    return True, f"F/K {yaz(fk)}, PD/DD {yaz(pddd)}, ÖK kârlılığı {yaz(roe)}"

def gun_isle(p, veri, gun):
    bar = {k: d.loc[gun] for k, d in veri.items() if gun in d.index}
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
    for s in p["bekleyen"]:
        k = s["hisse"]
        if k not in bar or len(p["pozisyon"]) >= MAKS_POZ:
            continue
        f = float(bar[k].Open) * (1 + KAYMA)
        stop = f * (1 - 2 * s["atr"])
        maliyet, net = f * (1 + KOMISYON), (1 - KAYMA) * (1 - KOMISYON)
        risk = maliyet - stop * net  # hisse başı risk, masraflar dahil
        hedef = (maliyet + 2 * risk) / net  # masraflardan sonra 1:2
        deger = p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values())
        adet = int(min(RISK / risk, min(deger / MAKS_POZ, p["nakit"]) / maliyet))
        if stop <= 0 or adet < 1:
            continue
        p["nakit"] -= adet * maliyet
        p["pozisyon"][k] = dict(tarih=tarih, adet=adet, giris=f, son=f, ref=float(bar[k].Close),
                                stop=stop, hedef=hedef)
        kaydet("AL", k, adet, f, s["temel"])
    p["bekleyen"] = []
    # Çıkışlar (aynı gün ikisi de görülürse kötümser davran: önce stop)
    for k, z in list(p["pozisyon"].items()):
        if k not in bar:
            continue
        b, f = bar[k], None
        if b.Low <= z["stop"]:
            f, neden = min(float(b.Open), z["stop"]), "zarar-kes"
        elif b.High >= z["hedef"]:
            f, neden = max(float(b.Open), z["hedef"]), "hedef"
        if f:
            f *= 1 - KAYMA
            p["nakit"] += z["adet"] * f * (1 - KOMISYON)
            kaydet("SAT", k, round(z["adet"], 2), f, neden)
            del p["pozisyon"][k]
        else:
            z["son"] = float(b.Close)

def sinyal_uret(p, veri, gun):
    adaylar = [(float(d.loc[gun].hacim), k, d.loc[:gun]) for k, d in veri.items()
               if gun in d.index and k not in p["pozisyon"] and teknik(d.loc[:gun])]
    for _, k, d in sorted(adaylar, key=lambda a: -a[0]):
        if len(p["pozisyon"]) + len(p["bekleyen"]) >= MAKS_POZ:
            break
        uygun, ozet = temel(k)
        if uygun:
            x = d.iloc[-1]
            p["bekleyen"].append(dict(hisse=k, kapanis=round(float(x.Close), 2), atr=float(x.atr / x.Close), temel=ozet))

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
    yeni = [g for g in gunler if str(g.date()) > p["son_gun"]] if p["son_gun"] else gunler[-1:]
    for g in yeni:
        gun_isle(p, veri, g)
        sinyal_uret(p, veri, g)
        p["son_gun"] = str(g.date())
        p["egri"][p["son_gun"]] = round(p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values()), 2)
    os.makedirs("data", exist_ok=True)
    json.dump(p, open(DOSYA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Son gün:", p["son_gun"], "| Sinyal:", [s["hisse"] for s in p["bekleyen"]])

if __name__ == "__main__":
    main()
