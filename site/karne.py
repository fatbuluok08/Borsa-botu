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
