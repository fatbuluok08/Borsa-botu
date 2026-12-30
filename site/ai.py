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
