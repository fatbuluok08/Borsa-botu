"""5.000 TL sanal fon cüzdanı."""
BASLANGIC = "20261228"

def islet(c, f):
    turler = f.get("turler") or []
    fiyatlar, gun = f.get("fiyatlar") or {}, f.get("tarih")
    if not turler:
        return c
    pp = next((t for t in turler if t["ad"] == "Para piyasası"), None)
    def sec(t):
        adaylar = [s for s in t["secim"] if s["kisi"] >= 10000] or t["secim"]
        return max(adaylar, key=lambda s: s["g3"])
    if c is None:
        if not pp:
            return None
        diger = next((t for t in turler if t is not pp and (t["g3"] or 0) > 0), pp)
        c = dict(sermaye=5000, nakit=5000, pozisyon=[], islemler=[],
                 bekleyen=[dict(kod=sec(t)["kod"], ad=sec(t)["ad"], tur=t["ad"], tutar=m) for t, m in ((pp, 3000), (diger, 2000))])
    if gun >= BASLANGIC:
        kalan = []
        for e in c["bekleyen"]:
            fiyat = fiyatlar.get(e["kod"])
            adet = int(min(e["tutar"], c["nakit"]) // fiyat) if fiyat else 0
            if not adet:
                kalan.append(e)
                continue
            c["nakit"] = round(c["nakit"] - adet * fiyat, 2)
            c["pozisyon"].append(dict(kod=e["kod"], ad=e["ad"], tur=e["tur"], adet=adet, giris=fiyat, son=fiyat, tarih=gun))
            c["islemler"].append(dict(tarih=gun, islem="AL", kod=e["kod"], adet=adet, fiyat=fiyat, kz=None))
        c["bekleyen"] = kalan
    sinyal = {s["kod"]: s["sinyal"] for t in turler for s in t["secim"]}
    sinyal.update(f.get("sinyaller") or {})  # elde tutulan fon öne çıkanlarda olmasa da
    for z in list(c["pozisyon"]):
        z["son"] = fiyatlar.get(z["kod"]) or z["son"]
        if sinyal.get(z["kod"]) == "UZAK DUR" and pp and z["tur"] != pp["ad"]:
            tutar = round(z["adet"] * z["son"], 2)
            c["nakit"] = round(c["nakit"] + tutar, 2)
            c["islemler"].append(dict(tarih=gun, islem="SAT", kod=z["kod"], adet=z["adet"], fiyat=z["son"],
                                      kz=round(z["adet"] * (z["son"] - z["giris"]), 2)))
            c["bekleyen"].append(dict(kod=sec(pp)["kod"], ad=sec(pp)["ad"], tur=pp["ad"], tutar=tutar))
            c["pozisyon"].remove(z)
    return c
