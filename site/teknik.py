"""14 yaygın teknik göstergenin AL (+1) / SAT (-1) oylaması."""
import numpy as np
import pandas as pd
import yfinance as yf

def oyla(d):
    d = d.dropna()
    if len(d) < 210:
        return None
    c, h, l, v = d.Close, d.High, d.Low, d.Volume
    x = c.iloc[-1]
    s = lambda n: c.rolling(n).mean().iloc[-1]
    e = lambda y, n: y.ewm(span=n, adjust=False).mean()
    w = lambda y: y.ewm(alpha=1/14, adjust=False).mean()
    isaret = lambda y: int(np.sign(y))
    esik = lambda y, alt, ust: 1 if y < alt else -1 if y > ust else 0
    rsi = 100 - 100 / (1 + w(c.diff().clip(lower=0)) / w((-c.diff()).clip(lower=0)))
    macd = e(c, 12) - e(c, 26)
    hh, ll = h.rolling(14).max(), l.rolling(14).min()
    stok = ((c - ll) / (hh - ll) * 100).rolling(3).mean()
    wr = -100 * (hh.iloc[-1] - x) / (hh.iloc[-1] - ll.iloc[-1])
    tp = (h + l + c) / 3
    sapma = tp.rolling(20).apply(lambda a: np.abs(a - a.mean()).mean(), raw=True)
    cci = ((tp - tp.rolling(20).mean()) / (0.015 * sapma)).iloc[-1]
    akis, yon = tp * v, tp.diff()
    mfi = 100 - 100 / (1 + akis.where(yon > 0, 0).rolling(14).sum() / akis.where(yon < 0, 0).rolling(14).sum())
    orta, std = c.rolling(20).mean().iloc[-1], c.rolling(20).std(ddof=0).iloc[-1]
    yuk, dus = h.diff(), -l.diff()
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = w(tr)
    pdi = 100 * w(yuk.where((yuk > dus) & (yuk > 0), 0)) / atr
    mdi = 100 * w(dus.where((dus > yuk) & (dus > 0), 0)) / atr
    adx = w(100 * (pdi - mdi).abs() / (pdi + mdi)).iloc[-1]
    obv = (np.sign(c.diff()).fillna(0) * v).cumsum()
    donusum = (h.rolling(9).max() + l.rolling(9).min()) / 2
    temel_cizgi = (h.rolling(26).max() + l.rolling(26).min()) / 2
    a = ((donusum + temel_cizgi) / 2).shift(26).iloc[-1]
    b = ((h.rolling(52).max() + l.rolling(52).min()) / 2).shift(26).iloc[-1]
    oy = {"SMA20/50": isaret(s(20) - s(50)), "SMA50/200": isaret(s(50) - s(200)), "EMA12/26": isaret(macd.iloc[-1]),
          "MACD": isaret((macd - e(macd, 9)).iloc[-1]), "RSI": esik(rsi.iloc[-1], 30, 70), "Stokastik": esik(stok.iloc[-1], 20, 80),
          "Williams": esik(wr, -80, -20), "CCI": esik(cci, -100, 100), "MFI": esik(mfi.iloc[-1], 20, 80),
          "Bollinger": esik(x, orta - 2 * std, orta + 2 * std), "ADX": isaret((pdi - mdi).iloc[-1]) if adx > 25 else 0,
          "Ichimoku": 1 if x > max(a, b) else -1 if x < min(a, b) else 0,
          "OBV": isaret(obv.iloc[-1] - obv.rolling(20).mean().iloc[-1]), "Momentum": isaret(x - c.iloc[-11])}
    puan = sum(oy.values())
    karar = "Güçlü AL" if puan >= 6 else "AL" if puan >= 3 else "Güçlü SAT" if puan <= -6 else "SAT" if puan <= -3 else "NÖTR"
    ust, alt = h.tail(90).max(), l.tail(90).min()
    o1, c1, o2, c2 = d.Open.iloc[-2], c.iloc[-2], d.Open.iloc[-1], x
    govde, boy = abs(c2 - o2), h.iloc[-1] - l.iloc[-1]
    mum = []
    if boy > 0 and govde <= 0.1 * boy:
        mum.append("Doji")
    if boy > 0 and min(o2, c2) - l.iloc[-1] >= 2 * govde and h.iloc[-1] - max(o2, c2) <= govde:
        mum.append("Çekiç")
    if c1 < o1 and c2 > o2 and c2 >= o1 and o2 <= c1:
        mum.append("Yutan boğa")
    if c1 > o1 and c2 < o2 and o2 >= c1 and c2 <= o1:
        mum.append("Yutan ayı")
    fib = [round(float(ust - (ust - alt) * k), 2) for k in (0.382, 0.5, 0.618)]
    return dict(mum=mum, fib=fib, seri=[round(float(y), 2) for y in c.tail(90)], karar=karar, puan=puan, fiyat=round(float(x), 2), atr=float(atr.iloc[-1] / x),
                destek=round(float(l.tail(20).min()), 2), direnc=round(float(h.tail(20).max()), 2),
                al=[k for k, o in oy.items() if o > 0], sat=[k for k, o in oy.items() if o < 0])

def tablo(kodlar):
    ham = yf.download([k + ".IS" for k in kodlar], period="2y", auto_adjust=True, group_by="ticker", progress=False)
    sonuc = []
    for k in kodlar:
        if k + ".IS" in ham.columns.get_level_values(0):
            r = oyla(ham[k + ".IS"])
            if r:
                sonuc.append(dict(hisse=k, **r))
    return sorted(sonuc, key=lambda r: -r["puan"])
