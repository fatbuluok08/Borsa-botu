import json
from datetime import datetime
from zoneinfo import ZoneInfo
import yfinance as yf
import bot

kodlar = open("hisseler.txt").read().split()
ham = yf.download([k + ".IS" for k in kodlar], period="2y", auto_adjust=True, group_by="ticker", progress=False)
simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
veri = {}
for k in kodlar:
    if k + ".IS" not in ham.columns.get_level_values(0):
        continue
    d = bot.gostergeler(ham[k + ".IS"])
    if len(d) and d.index[-1].date() == simdi.date() and (simdi.hour, simdi.minute) < (18, 25):
        d = d.iloc[:-1]  # gün henüz kapanmadı
    if len(d) >= 200:
        veri[k] = d
if not veri:
    raise SystemExit("Veri alınamadı, biraz sonra tekrar deneyin.")
son = max(d.index[-1] for d in veri.values())
x100 = bot.endeks_ayarla()
satirlar = []
for k, d in veri.items():
    sinyal = d.al.tail(5)
    if d.index[-1] != son or not sinyal.any() or not d.guc.iloc[-1] > bot.GUC.iloc[-1]:
        continue
    x = d.iloc[-1]
    atr = float(x.atr / x.Close)
    giris = float(x.Close) * (1 + bot.KAYMA)
    stop = giris * (1 - 2 * atr)
    maliyet, net = giris * (1 + bot.KOMISYON), (1 - bot.KAYMA) * (1 - bot.KOMISYON)
    risk = maliyet - stop * net
    puan, ozet = bot.temel(k)
    satirlar.append({"Hisse": k, "Sinyal günü": str(sinyal[sinyal].index[-1].date()), "Son kapanış": round(float(x.Close), 2),
                     "Zarar-kes": round(stop, 2), "Çıkış": "yükselen stop",
                     "Adet": max(0, int(min(bot.RISK / risk, bot.SERMAYE / bot.MAKS_POZ / maliyet))),
                     "Temel": ozet if puan is not None else "geçemedi / veri yetersiz"})
satirlar.sort(key=lambda r: (r["Temel"].startswith("geçemedi"), -int(r["Sinyal günü"].replace("-", ""))))
trend = "zayıf: bot yeni alım yapmaz" if x100.index[-1] in bot.YASAK_GUN else "yükseliş: alım serbest"
json.dump(dict(son=str(son.date()), taranan=len(veri), trend=trend, satirlar=satirlar),
          open("data/tarama.json", "w", encoding="utf-8"), ensure_ascii=False)
