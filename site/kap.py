"""KAP bildirimleri (sitenin herkese açık ucu, normal istek) ve temettü bilgisi."""
import json, urllib.request
from datetime import date, datetime, timedelta, timezone

def _gun(g):
    bos = dict.fromkeys(["disclosureClass", "isLate", "mainSector", "sector", "subSector", "marketOid", "index",
                         "bdkReview", "year", "term", "ruleType", "period", "srcCategory"], "")
    govde = dict(fromDate=g.isoformat(), toDate=g.isoformat(), memberType="IGS", mkkMemberOidList=[], inactiveMkkMemberOidList=[],
                 subjectList=[], bdkMemberOidList=[], fromSrc=False, disclosureIndexList=[], **bos)
    r = urllib.request.Request("https://www.kap.org.tr/tr/api/disclosure/members/byCriteria", json.dumps(govde).encode(), {
        "Content-Type": "application/json", "Accept": "application/json", "Accept-Language": "tr",
        "User-Agent": "borsa-sinyal/1.0 (kisisel)"})
    with urllib.request.urlopen(r, timeout=30) as y:
        return json.loads(y.read())

def haberler(kodlar, gun_sayisi=4):
    bugun, sonuc = (datetime.now(timezone.utc) + timedelta(hours=3)).date(), {}
    for i in range(gun_sayisi):
        for s in _gun(bugun - timedelta(days=i)):
            ortak = set(str(s.get("stockCodes") or "").replace(",", " ").split()) & kodlar
            if ortak:
                konu, no = s.get("subject") or "", int(s["disclosureIndex"])
                sonuc[no] = dict(no=no, kod=", ".join(sorted(ortak)), tarih=s.get("publishDate"), konu=konu,
                                 ozet=(s.get("summary") or "")[:160], temettu="kar payı" in konu.lower().replace("â", "a"))
    return sorted(sonuc.values(), key=lambda h: -h["no"])[:60]

def temettu(kodlar):
    import yfinance as yf
    sonuc = []
    for k in sorted(kodlar)[:25]:
        try:
            t = yf.Ticker(k + ".IS")
            d = t.dividends
            yakin = str((t.calendar or {}).get("Ex-Dividend Date") or "")
            sonuc.append(dict(kod=k, son=str(d.index[-1].date()) if len(d) else None,
                              tutar=round(float(d.iloc[-1]), 4) if len(d) else None,
                              yaklasan=yakin if yakin >= date.today().isoformat() else None))
        except Exception:
            pass
    return sonuc
