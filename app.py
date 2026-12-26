import json, os, subprocess, sys
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Sanal Portföyüm", layout="wide")
st.title("Sanal portföyüm")
st.subheader("Makro durum (25 Aralık 2026, elle girildi)")
st.write("Politika faizi %36 · Kasım yıllık TÜFE %30,08 · Sıradaki PPK kararı 21 Ocak 2027")
if st.button("Bugün tara"):
    with st.spinner("Hisseler taranıyor..."):
        r = subprocess.run([sys.executable, "tara.py"], capture_output=True, text=True)
    if r.returncode:
        st.error(r.stderr[-1500:])
if os.path.exists("data/tarama.json"):
    t = json.load(open("data/tarama.json", encoding="utf-8"))
    st.write(f"Veri günü: {t['son']} · Taranan: {t['taranan']} hisse · BIST 100: {t['trend']}")
    if t["satirlar"]:
        st.dataframe(pd.DataFrame(t["satirlar"]), hide_index=True)
    else:
        st.write("Son 5 işlem gününde sinyal veren hisse yok.")
    st.caption("Bunlar al tavsiyesi değil, kurallara uyan adaylardır. Geçmiş testte bu kurallar faizi belirgin biçimde geçemedi.")
if st.button("Seçenekleri karşılaştır"):
    with st.spinner("Test çalışıyor, birkaç dakika sürebilir..."):
        r = subprocess.run([sys.executable, "karsilastir.py"], capture_output=True, text=True)
    if r.returncode:
        st.error(r.stderr[-1500:])
if os.path.exists("data/karsilastirma.json"):
    t = json.load(open("data/karsilastirma.json", encoding="utf-8"))
    st.dataframe(pd.DataFrame(t["tablo"]), hide_index=True)
    st.line_chart(pd.DataFrame(t["egri"]))

if not os.path.exists("data/portfoy.json"):
    st.info("Henüz veri yok. GitHub'da Actions sekmesinden botu bir kez çalıştırın.")
    st.stop()
p = json.load(open("data/portfoy.json", encoding="utf-8"))
deger = list(p["egri"].values())[-1] if p["egri"] else p["nakit"]
a, b, c = st.columns(3)
a.metric("Toplam değer", f"{deger:,.0f} TL", f"%{(deger / p['sermaye'] - 1) * 100:.2f}")
b.metric("Nakit", f"{p['nakit']:,.0f} TL")
c.metric("Son veri günü", p["son_gun"])

def tablo(baslik, satirlar, bos):
    st.subheader(baslik)
    if satirlar:
        st.dataframe(pd.DataFrame(satirlar).round(2), hide_index=True)
    else:
        st.write(bos)

tablo("Sonraki açılışta alınacaklar", [{"hisse": s["hisse"], "kapanış": s["kapanis"], "temel": s["temel"]} for s in p["bekleyen"]], "Bugün sinyal yok.")
tablo("Açık pozisyonlar", [{"hisse": k, **{a: z[a] for a in ("tarih", "adet", "giris", "son", "stop", "hedef")}} for k, z in p["pozisyon"].items()], "Açık pozisyon yok.")
tablo("İşlem geçmişi", p["islemler"][::-1], "Henüz işlem yok.")
if len(p["egri"]) > 1:
    st.subheader("Portföy değeri")
    st.line_chart(pd.Series(p["egri"]))
