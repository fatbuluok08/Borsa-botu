"""Yapay zekâ yorumu (Vercel AI Gateway, ücretsiz aylık kredi). Tutar bilgisi gönderilmez."""
import json, urllib.request

MODELLER = ("anthropic/claude-haiku-5.5", "google/gemini-2.5-flash", "openai/gpt-oss-120b")
TALIMAT = ("Sen temkinli bir Türkçe finans yorumcususun. Yalnızca verilen verileri yorumla, veri uydurma, haber tahmini yapma. "
           "Kesin al veya sat deme; güçlü ve zayıf yanı, riski ve neye dikkat edileceğini yaz. "
           "Üç kısa başlık kullan: HİSSELER, FONLAR, BES. Her başlıkta en fazla 4 cümle, düz metin.")

def yorumla(veri, token):
    hata = "yapay zekâ anahtarı yok"
    for model in MODELLER if token else ():
        govde = dict(model=model, max_tokens=1200, messages=[{"role": "system", "content": TALIMAT},
                     {"role": "user", "content": json.dumps(veri, ensure_ascii=False)}])
        r = urllib.request.Request("https://ai-gateway.vercel.sh/v1/chat/completions", json.dumps(govde).encode(),
                                   {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=60) as y:
                metin = json.loads(y.read())["choices"][0]["message"]["content"]
            if metin:
                return dict(metin=metin.strip(), model=model)
        except urllib.error.HTTPError as e:
            hata = f"{model}: HTTP {e.code} {e.read()[:150].decode('utf-8', 'replace')}"
        except Exception as e:
            hata = f"{model}: {type(e).__name__}"
    raise RuntimeError(hata)

def kural_ozeti(v):
    """Yapay zekâ yokken verilerden otomatik üretilen kısa özet."""
    h = [f"{x['kod']} {x['fiyat']} TL: girişe göre %{(x['fiyat'] / x['pozisyon']['giris'] - 1) * 100:+.1f}, teknik görünüm {x['teknik']}, zarar-kes {x['pozisyon']['stop']}, hedef {x['pozisyon']['hedef']}."
         for x in v.get("hisseler", []) if x.get("pozisyon")]
    t = [x for x in v.get("fon_turleri", []) if x.get("g3") is not None]
    fon = f"Son 3 ayda en güçlü tür {max(t, key=lambda x: x['g3'])['ad']}, en zayıf {min(t, key=lambda x: x['g3'])['ad']}." if t else "Fon verisi yok."
    b = [x for x in v.get("bes", []) if x.get("y1") is not None and x.get("genel") is not None]
    geri = [f"{x['kod']} (%{x['y1']:.1f}, ortanca %{x['genel']:.1f})" for x in sorted(b, key=lambda x: x['y1'] - x['genel']) if x["y1"] < x["genel"]]
    iyi = [x["kod"] for x in b if x["y1"] >= x["genel"]]
    bes = ("Türünün gerisinde kalanlar: " + ", ".join(geri) + ". " if geri else "") + ("Türünde ortanca veya üstü: " + ", ".join(iyi) + "." if iyi else "")
    return "HİSSELER\n" + ("\n".join(h) or "Açık pozisyon yok.") + f"\nBIST 100: {v.get('bist100')}.\n\nFONLAR\n{fon}\n\nBES\n{bes or 'Karşılaştırılacak fon yok.'}"
