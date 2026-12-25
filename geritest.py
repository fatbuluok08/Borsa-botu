import json
import pandas as pd
import yfinance as yf
import bot

bot.temel = lambda k: (True, "")  # geçmiş bilanço verisi yok: temel eleme testte kapalı

kodlar = open("hisseler.txt").read().split()
ham = yf.download([k + ".IS" for k in kodlar], period="5y", auto_adjust=True, group_by="ticker", progress=False)
veri = {k: bot.gostergeler(ham[k + ".IS"]) for k in kodlar if k + ".IS" in ham.columns.get_level_values(0)}
veri = {k: d for k, d in veri.items() if len(d) > 200}
gunler = sorted(set().union(*[d.index for d in veri.values()]))[200:]
p = dict(nakit=bot.SERMAYE, pozisyon={}, bekleyen=[], islemler=[])
egri = {}
for g in gunler:
    bot.gun_isle(p, veri, g)
    bot.sinyal_uret(p, veri, g)
    egri[g] = p["nakit"] + sum(z["adet"] * z["son"] for z in p["pozisyon"].values())

alis, sonuc = {}, []
for i in p["islemler"]:
    if i["islem"] == "AL":
        alis[i["hisse"]] = i["fiyat"]
    else:
        sonuc.append(i["fiyat"] * (1 - bot.KOMISYON) / (alis[i["hisse"]] * (1 + bot.KOMISYON)) - 1)
s = pd.Series(egri)
x = yf.Ticker("XU100.IS").history(period="5y")["Close"]
x.index = x.index.tz_localize(None).normalize()
x = x.reindex(s.index).ffill().bfill()
yuzde = lambda v: round(float(v) * 100, 1)
dusus = lambda v: yuzde((v / v.cummax() - 1).min())
ozet = {
    "Dönem": f"{s.index[0].date()} / {s.index[-1].date()}",
    "Bot getirisi %": yuzde(s.iloc[-1] / bot.SERMAYE - 1),
    "BIST 100 getirisi %": yuzde(x.iloc[-1] / x.iloc[0] - 1),
    "Bot en büyük düşüş %": dusus(s),
    "BIST 100 en büyük düşüş %": dusus(x),
    "Kapanan işlem": len(sonuc),
    "Kazanan işlem %": yuzde(sum(r > 0 for r in sonuc) / max(len(sonuc), 1)),
    "İşlem başı ortalama %": yuzde(sum(sonuc) / max(len(sonuc), 1)),
}
egriler = pd.DataFrame({"Bot": s, "BIST 100": x / x.iloc[0] * bot.SERMAYE}).round(0)
egriler.index = egriler.index.strftime("%Y-%m-%d")
json.dump({"ozet": ozet, "egri": egriler.to_dict()}, open("data/geritest.json", "w", encoding="utf-8"), ensure_ascii=False)
print(ozet)
