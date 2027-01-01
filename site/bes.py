"""BES fonlarını aynı şirketin aynı türdeki fonlarıyla karşılaştırır. Kaynak: TEFAS (EMK)."""
import statistics, time
import fon

TURLER = [("Devlet katkısı", ("KATKI",)), ("Fon sepeti", ("FON SEPET",)), ("Başlangıç", ("BAŞLANGIÇ",)), ("Para piyasası", ("PARA PİYASASI",)),
          ("Altın ve kıymetli maden", ("ALTIN", "KIYMETLİ MADEN")), ("Döviz ve dış borçlanma", ("DÖVİZ", "DIŞ BORÇLANMA", "EUROBOND")),
          ("Yabancı hisse", ("YABANCI",)), ("Hisse ve endeks", ("HİSSE", "ENDEKS")), ("Borçlanma araçları", ("BORÇLANMA",)),
          ("Kira sertifikası", ("KİRA SERTİFİKA",)), ("Katılım", ("KATILIM",)), ("Değişken ve dengeli", ("DEĞİŞKEN", "DENGELİ", "KARMA")), ("Standart", ("STANDART",))]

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
                        g6=s.get("getiri6a"), y1=s.get("getiri1y"), y3=s.get("getiri3y"), y5=s.get("getiri5y"))
    sonuc, turler = {}, set()
    for kod in kodlar:
        f = tum.get(kod)
        if not f and kod in bilgi:  # katkı fonları getiri listesinde yok: yalnızca fiyat
            sonuc[kod] = dict(kod=kod, ad=bilgi[kod].get("fonUnvan"), tur="Devlet katkısı", fiyat=bilgi[kod].get("fiyat"),
                              oneri="Katkı fonu: getiri karşılaştırması yok")
            continue
        if not f:
            sonuc[kod] = dict(hata="TEFAS emeklilik fonlarında bulunamadı")
            continue
        turler.add(f["tur"])
        akran = [x for x in tum.values() if x["tur"] == f["tur"] and x["y1"] is not None]
        genel = statistics.median(x["y1"] for x in akran) if akran else None
        if f["y1"] is None:
            oneri = "1 yıllık veri yok"
        elif f["y1"] < genel:
            oneri = "Tüm BES fonlarında türünün ortancasının altında"
        else:
            oneri = "Türünün ortancasında veya üstünde"
        alternatif = []
        if f["y1"] is not None and f["y1"] < genel:
            # Aynı türde hem 3 hem 5 yılda ortancanın üstünde kalanlar
            uzun = [x for x in akran if x["y3"] is not None and x["y5"] is not None]
            if uzun:
                o3, o5 = (statistics.median(x[a] for x in uzun) for a in ("y3", "y5"))
                alternatif = sorted((x for x in uzun if x["y3"] > o3 and x["y5"] > o5 and x["kod"] != kod), key=lambda x: -x["y5"])[:3]
        sonuc[kod] = dict(f, alternatif=alternatif, genel=genel, genel_sayi=len(akran), oneri=oneri)
    en_iyi = [x for t, _ in TURLER if t in turler for x in sorted((y for y in tum.values() if y["tur"] == t and y["y1"] is not None), key=lambda y: -y["y1"])[:3]]
    return dict(tarih=gun, fonlar=sonuc, en_iyi=en_iyi)
