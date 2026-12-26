import json
import pandas as pd
import yfinance as yf
import bot

bot.temel = lambda k: (0, "")  # geçmiş bilanço verisi yok: temel analiz testte kapalı
FAIZ = [("2022-01-01", 14), ("2022-08-18", 13), ("2022-09-22", 12), ("2022-10-20", 10.5), ("2022-11-24", 9),
        ("2023-02-23", 8.5), ("2023-06-22", 15), ("2023-07-20", 17.5), ("2023-08-24", 25), ("2023-09-21", 30),
        ("2023-10-26", 35), ("2023-11-23", 40), ("2023-12-21", 42.5), ("2024-01-25", 45), ("2024-03-21", 50),
        ("2024-12-26", 47.5), ("2025-01-23", 45), ("2025-03-06", 42.5), ("2025-04-17", 46), ("2025-07-24", 43),
        ("2025-09-11", 40.5), ("2025-10-23", 39.5), ("2025-12-11", 38), ("2026-01-22", 37), ("2026-10-22", 36)]
faiz = pd.Series({pd.Timestamp(t): r for t, r in FAIZ})

kodlar = open("hisseler.txt").read().split()
ham = yf.download([k + ".IS" for k in kodlar], period="5y", auto_adjust=True, group_by="ticker", progress=False)
veri = {k: bot.gostergeler(ham[k + ".IS"]) for k in kodlar if k + ".IS" in ham.columns.get_level_values(0)}
veri = {k: d for k, d in veri.items() if len(d) > 200}
gunler = sorted(set().union(*[d.index for d in veri.values()]))[200:]
x = bot.endeks_ayarla()
zayif, guc = bot.YASAK_GUN, bot.GUC
artis, once = {}, gunler[0]
for g in gunler:
    artis[g] = (1 + 0.85 * faiz.asof(g) / 100) ** ((g - once).days / 365)
    once = g

def kos(poz, risk, filtre, guclu, iz, fren):
    bot.MAKS_POZ, bot.RISK, bot.IZ_SUREN, bot.FREN = poz, risk, iz, fren
    bot.YASAK_GUN, bot.GUC = (zayif if filtre else set()), (guc if guclu else None)
    p = dict(nakit=bot.SERMAYE, pozisyon={}, bekleyen=[], islemler=[])
    egri = {}
    for g in gunler:
        p["nakit"] *= artis[g]
        bot.gun_isle(p, veri, g)
        bot.sinyal_uret(p, veri, g)
        egri[g] = p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values())
    return pd.Series(egri)

def satir(ad, s):
    yil = s.groupby(s.index.year).last()
    r = (yil / yil.shift().fillna(s.iloc[0]) - 1) * 100
    return {"Seçenek": ad, **{str(y): round(float(r.get(y, 0))) for y in (2023, 2024, 2025, 2026)},
            "En büyük düşüş %": round(float((s / s.cummax() - 1).min() * 100))}

SECENEK = [("A: ilk kurallar (botta aktif)", (2, 50, False, False, False, False)),
           ("E: önceki en iyi", (5, 150, True, False, True, False)),
           ("F: koruma", (3, 50, True, True, True, True)),
           ("G: koruma, 5 pozisyon", (5, 75, True, True, True, True))]
tablo, egriler = [], {}
for ad, ayar in SECENEK:
    s = kos(*ayar)
    tablo.append(satir(ad, s))
    egriler[ad[0]] = s
endeks = x.reindex(gunler).ffill().bfill()
mevduat = pd.Series(artis).cumprod()
tablo.append(satir("BIST 100", endeks))
tablo.append(satir("Faiz (tahmini net)", mevduat))
tablo.append({"Seçenek": "Enflasyon (2026: Kasım'a kadar)", "2023": 65, "2024": 44, "2025": 31, "2026": 29, "En büyük düşüş %": 0})
egriler["Faiz"] = mevduat * bot.SERMAYE
e = pd.DataFrame(egriler).round(0)
e.index = e.index.strftime("%Y-%m-%d")
json.dump({"tablo": tablo, "egri": e.to_dict()}, open("data/karsilastirma.json", "w", encoding="utf-8"), ensure_ascii=False)
