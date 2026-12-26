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
x = yf.Ticker("XU100.IS").history(period="10y")["Close"]
x.index = x.index.tz_localize(None).normalize()
zayif = set(x.index[x <= x.rolling(200).mean()])
artis, once = {}, gunler[0]
for g in gunler:
    artis[g] = (1 + faiz.asof(g) / 100) ** ((g - once).days / 365)
    once = g

def kos(poz, risk, filtre=False, iz=False, nakit_faizi=False):
    bot.MAKS_POZ, bot.RISK, bot.IZ_SUREN = poz, risk, iz
    bot.YASAK_GUN = zayif if filtre else set()
    p = dict(nakit=bot.SERMAYE, pozisyon={}, bekleyen=[], islemler=[])
    egri = {}
    for g in gunler:
        if nakit_faizi:
            p["nakit"] *= artis[g]
        bot.gun_isle(p, veri, g)
        bot.sinyal_uret(p, veri, g)
        egri[g] = p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values())
    return pd.Series(egri), sum(i["islem"] == "SAT" for i in p["islemler"])

def satir(ad, s, islem="-"):
    a, b = s[:"2024-12-31"], s["2025-01-01":]
    return {"Seçenek": ad, "2022-24 %": round((a.iloc[-1] / s.iloc[0] - 1) * 100),
            "2025-26 %": round((b.iloc[-1] / a.iloc[-1] - 1) * 100),
            "En büyük düşüş %": round((s / s.cummax() - 1).min() * 100), "İşlem": str(islem)}

SECENEK = [("A: mevcut (2 poz, 50 TL)", (2, 50)), ("B: 5 poz, 150 TL", (5, 150)),
           ("C: B + piyasa filtresi", (5, 150, True)), ("D: C + yükselen stop", (5, 150, True, True)),
           ("E: D + boş nakit faizde", (5, 150, True, True, True))]
tablo, egriler = [], {}
for ad, ayar in SECENEK:
    s, n = kos(*ayar)
    tablo.append(satir(ad, s, n))
    egriler[ad[0]] = s
endeks = x.reindex(gunler).ffill().bfill()
tablo.append(satir("BIST 100", endeks))
tablo.append(satir("Parayı faizde tutmak (brüt)", pd.Series(artis).cumprod()))
# TÜFE: 2022-24 (Kas 2022'den) ve 2025 - Kas 2026
tablo.append({"Seçenek": "Enflasyon (yaklaşık)", "2022-24 %": round((1.0288 * 1.0118 * 1.6477 * 1.4438 - 1) * 100),
              "2025-26 %": round((1.3089 * 1.2894 - 1) * 100), "En büyük düşüş %": 0, "İşlem": "-"})
egriler["BIST 100"] = endeks / endeks.iloc[0] * bot.SERMAYE
e = pd.DataFrame(egriler).round(0)
e.index = e.index.strftime("%Y-%m-%d")
json.dump({"tablo": tablo, "egri": e.to_dict()}, open("data/karsilastirma.json", "w", encoding="utf-8"), ensure_ascii=False)
print(pd.DataFrame(tablo).to_string(index=False))
