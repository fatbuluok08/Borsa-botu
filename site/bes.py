"""BES fonlarını aynı şirketin aynı türdeki fonlarıyla karşılaştırır. Kaynak: TEFAS (EMK)."""
import statistics, time
import fon

TURLER = [("Devlet katkısı", ("KATKI",)), ("Başlangıç", ("BAŞLANGIÇ",)), ("Para piyasası", ("PARA PİYASASI",)),
          ("Altın ve kıymetli maden", ("ALTIN", "KIYMETLİ MADEN")), ("Döviz ve dış borçlanma", ("DÖVİZ", "DIŞ BORÇLANMA", "EUROBOND")),
          ("Yabancı hisse", ("YABANCI",)), ("Hisse ve endeks", ("HİSSE", "ENDEKS")), ("Borçlanma araçları", ("BORÇLANMA",)),
          ("Katılım", ("KATILIM",)), ("Değişken ve dengeli", ("DEĞİŞKEN", "DENGELİ", "KARMA")), ("Standart", ("STANDART",))]

def degerlendir(kodlar):
    gun, bilgi = fon.bilgiler("EMK")
    time.sleep(11)  # TEFAS istek sınırı
    getiri = fon.getiriler("EMK")
    time.sleep(11)
    try:
        ucret = {s.get("fonKodu"): fon.ucret_oku(s) for s in fon.ucretler(gun, "EMK")}
    except Exception:
        ucret = {}
    tum = {}
    for s in getiri:
        kod, ad = s.get("fonKodu"), (s.get("fonUnvan") or "").upper()
        if not ad:
            continue
        tum[kod] = dict(kod=kod, ad=s.get("fonUnvan"), sirket=ad.split()[0], ucret=ucret.get(kod),
                        tur=next((t for t, k in TURLER if any(x in ad for x in k)), "Diğer"),
                        fiyat=(bilgi.get(kod) or {}).get("fiyat"), g1=s.get("getiri1a"), g3=s.get("getiri3a"),
                        g6=s.get("getiri6a"), y1=s.get("getiri1y"))
    sonuc = {}
    for kod in kodlar:
        f = tum.get(kod)
        if not f:
            sonuc[kod] = dict(hata="TEFAS emeklilik fonlarında bulunamadı")
            continue
        akran = [x for x in tum.values() if x["sirket"] == f["sirket"] and x["tur"] == f["tur"] and x["y1"] is not None]
        ortanca = statistics.median(x["y1"] for x in akran) if akran else None
        en_iyi = max(akran, key=lambda x: x["y1"]) if akran else None
        if f["y1"] is None:
            oneri = "1 yıllık veri yok, karşılaştırılamadı"
        elif f["y1"] < ortanca and en_iyi["kod"] != kod:
            oneri = f"Türünde geride. İncelenebilir: {en_iyi['kod']} (1 yıl %{en_iyi['y1']:.1f})"
        else:
            oneri = "Türünde ortada veya üstünde: tutulabilir"
        sonuc[kod] = dict(f, ortanca=ortanca, akran=len(akran), oneri=oneri)
    sirketler = {f["sirket"] for f in sonuc.values() if "sirket" in f}
    en_iyiler = []
    for s in sirketler:
        for tur, _ in TURLER:
            grup = [x for x in tum.values() if x["sirket"] == s and x["tur"] == tur and x["y1"] is not None]
            if grup:
                en_iyiler.append(max(grup, key=lambda x: x["y1"]))
    return dict(tarih=gun, fonlar=sonuc, en_iyi=sorted(en_iyiler, key=lambda x: -x["y1"]))
