"""Sinyal karnesi: her gösterge AL/SAT dedikten 5 ve 20 gün sonra ne oldu? Giriş ertesi günün açılışı."""
import numpy as np
import pandas as pd
import yfinance as yf
import bot, teknik

def hesapla(kodlar, ham=None):
    if ham is None:
        ham = yf.download([k + ".IS" for k in kodlar], period="5y", auto_adjust=True, group_by="ticker", progress=False)
    parcalar = []
    for k in kodlar:
        if k + ".IS" not in ham.columns.get_level_values(0):
            continue
        d = bot.gostergeler(ham[k + ".IS"])
        if len(d) < 300:
            continue
        oy = teknik.oy_serisi(d)[0]
        puan = oy.sum(axis=1)
        oy["Birleşik puan (6+)"] = np.where(puan >= 6, 1, np.where(puan <= -6, -1, 0))
        oy["Botun alış kuralı"] = d.al.astype(int)
        olay = oy.where(oy.ne(oy.shift()), 0)  # yalnızca sinyalin yeni çıktığı gün
        giris = d.Open.shift(-1)
        olay["r5"], olay["r20"] = d.Close.shift(-5) / giris - 1, d.Close.shift(-20) / giris - 1
        parcalar.append(olay.iloc[210:])
    t = pd.concat(parcalar).dropna(subset=["r20"])
    eski = t.index < "2025-01-01"
    satirlar = []
    for ad in t.columns.drop(["r5", "r20"]):
        for yon, deger in (("AL", 1), ("SAT", -1)):
            m = (t[ad] == deger).to_numpy()
            if not m.sum():
                continue
            def fark(secim, a):
                if (m & secim).sum() < 30:
                    return None
                return round(float(t[m & secim][a].mean() - t[secim][a].mean()) * 100, 2)
            hep = np.ones(len(t), bool)
            f5, f20, d1, d2 = fark(hep, "r5"), fark(hep, "r20"), fark(eski, "r20"), fark(~eski, "r20")
            if d1 is None or d2 is None:
                yorum = "Veri az"
            elif d1 * deger > 0 and d2 * deger > 0 and f20 * deger > 0.6:
                yorum = "İşe yarıyor olabilir"
            elif d1 * deger < 0 and d2 * deger < 0 and f20 * deger < -0.6:
                yorum = "Ters çalışıyor"
            else:
                yorum = "Belirsiz"
            satirlar.append(dict(ad=ad, yon=yon, sayi=int(m.sum()), f5=f5, f20=f20, d1=d1, d2=d2,
                                 isabet=round(float((t[m]["r20"] > 0).mean()) * 100), yorum=yorum))
    return dict(tarih=str(pd.Timestamp.today().date()), hisse=len(parcalar), taban=round(float((t.r20 > 0).mean()) * 100), satirlar=satirlar)

FAIZ = [("2022-01-01", 14), ("2022-08-18", 13), ("2022-09-22", 12), ("2022-10-20", 10.5), ("2022-11-24", 9),
        ("2023-02-23", 8.5), ("2023-06-22", 15), ("2023-07-20", 17.5), ("2023-08-24", 25), ("2023-09-21", 30),
        ("2023-10-26", 35), ("2023-11-23", 40), ("2023-12-21", 42.5), ("2024-01-25", 45), ("2024-03-21", 50),
        ("2024-12-26", 47.5), ("2025-01-23", 45), ("2025-03-06", 42.5), ("2025-04-17", 46), ("2025-07-24", 43),
        ("2025-09-11", 40.5), ("2025-10-23", 39.5), ("2025-12-11", 38), ("2026-01-22", 37), ("2026-10-22", 36)]

def test(kodlar, tekrar=15, frenler=False):
    """Mevcut alış kuralı ile birleşik puan (6+) kuralını aynı risk kurallarıyla geçmişte dener."""
    ham = yf.download([k + ".IS" for k in kodlar], period="5y", auto_adjust=True, group_by="ticker", progress=False)
    mevcut, puanli = {}, {}
    for k in kodlar:
        if k + ".IS" not in ham.columns.get_level_values(0):
            continue
        d = bot.gostergeler(ham[k + ".IS"])
        if len(d) < 300:
            continue
        puan = teknik.oy_serisi(d)[0].sum(axis=1)
        likit = (d.Close * d.Volume).rolling(20).mean() >= bot.MIN_CIRO
        mevcut[k] = d
        puanli[k] = d.assign(al=(puan >= 6) & (puan.shift() < 6) & likit)
    gunler = sorted(set().union(*[d.index for d in mevcut.values()]))[210:]
    faiz = pd.Series({pd.Timestamp(t): r for t, r in FAIZ})
    artis, once = {}, gunler[0]
    for g in gunler:
        artis[g] = (1 + 0.85 * faiz.asof(g) / 100) ** ((g - once).days / 365)
        once = g

    def olc(s):
        a = s[:"2024-12-31"]
        return (a.iloc[-1] / s.iloc[0] - 1) * 100, (s.iloc[-1] / a.iloc[-1] - 1) * 100, (s / s.cummax() - 1).min() * 100

    def kos(veri, tohum, fren=None, iz=False, gun=0):
        bot.DURDUR, bot.IZ_SUREN, bot.MAKS_GUN = fren, iz, gun
        r = np.random.default_rng(tohum)
        for d in veri.values():
            d["hacim"] = r.random(len(d))  # aynı gün sinyal verenlerden hangisinin alınacağı
        p = dict(nakit=bot.SERMAYE, pozisyon={}, bekleyen=[], islemler=[])
        egri = {}
        for g in gunler:
            p["nakit"] *= artis[g]
            bot.gun_isle(p, veri, g)
            bot.sinyal_uret(p, veri, g)
            egri[g] = p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values())
        return (*olc(pd.Series(egri)), sum(i["islem"] == "SAT" for i in p["islemler"]))

    eski = bot.temel, bot.YASAK_GUN, bot.GUC, bot.DURDUR, bot.IZ_SUREN, bot.MAKS_GUN
    bot.temel, bot.YASAK_GUN, bot.GUC = (lambda k: (0, "")), set(), None
    try:
        secenek = ([("Mevcut kural", mevcut, None), ("Art arda zarar freni", mevcut, "zarar"), ("Düşüş freni (%3)", mevcut, "dusus")] if frenler
                   else [("Mevcut kural", mevcut, None), ("Birleşik puan 6+", puanli, None)])
        if frenler == "iz":
            secenek = [("Sabit hedef (mevcut)", mevcut, "dusus", False), ("Yükselen zarar-kes", mevcut, "dusus", True)]
        if frenler == "zaman":
            secenek = [("Süre sınırı yok (mevcut)", mevcut, "dusus", False, 0)] + [(f"En çok {n} işlem günü", mevcut, "dusus", False, t) for n, t in ((10, 14), (20, 28), (40, 56))]
        sonuc = {ad: np.array([kos(v, t, d, *iz) for t in range(tekrar)]) for ad, v, d, *iz in secenek}
    finally:
        bot.temel, bot.YASAK_GUN, bot.GUC, bot.DURDUR, bot.IZ_SUREN, bot.MAKS_GUN = eski
    satirlar = []
    for ad, m in sonuc.items():
        o = np.median(m, axis=0)
        satirlar.append(dict(ad=ad, d1=round(float(o[0])), d1a=[round(float(m[:, 0].min())), round(float(m[:, 0].max()))],
                             d2=round(float(o[1])), d2a=[round(float(m[:, 1].min())), round(float(m[:, 1].max()))],
                             dusus=round(float(o[2])), islem=int(o[3])))
    x = yf.Ticker("XU100.IS").history(period="10y")["Close"].dropna()
    x.index = x.index.tz_localize(None).normalize()
    for ad, s in (("BIST 100", x.reindex(gunler).ffill().bfill()), ("Faiz (tahmini net)", pd.Series(artis).cumprod())):
        a, b, c = olc(s)
        satirlar.append(dict(ad=ad, d1=round(float(a)), d2=round(float(b)), dusus=round(float(c))))
    yukari = x.tail(1250).pct_change().dropna() > 0
    once = yukari.shift().dropna().astype(bool)
    markov = dict(uu=round(float(np.nan_to_num(yukari[once.index][once].mean())) * 100), du=round(float(np.nan_to_num(yukari[once.index][~once].mean())) * 100))
    return dict(tarih=str(pd.Timestamp.today().date()), tekrar=tekrar, satirlar=satirlar, markov=markov)
