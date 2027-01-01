"""Mum grafiği verisi (6 ay). Yalnızca iki doğrulamalı oturuma verilir."""
import base64, json, re, urllib.request
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        token = self.headers.get("authorization", "").removeprefix("Bearer ")
        try:
            r = urllib.request.Request("https://tmmurjgycedfxjjmmqya.supabase.co/auth/v1/user",
                                       headers={"apikey": "sb_publishable_6vAowyl5ziLMBa9YLWyqXQ_7EotY6CG", "Authorization": "Bearer " + token})
            urllib.request.urlopen(r, timeout=15).read()  # imzayı Supabase doğrular
            assert json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))["aal"] == "aal2"
        except Exception:
            return self.yanit(401, "[]")
        kod = parse_qs(urlparse(self.path).query).get("k", [""])[0]
        if not re.fullmatch(r"[A-Z0-9]{3,6}", kod):
            return self.yanit(400, "[]")
        try:
            import yfinance as yf
            yf.set_tz_cache_location("/tmp")
            h = yf.Ticker(kod + ".IS").history(period="6mo")[["Open", "High", "Low", "Close"]].dropna()
            self.yanit(200, json.dumps([{"time": str(i.date()), "open": round(float(x.Open), 2), "high": round(float(x.High), 2),
                                         "low": round(float(x.Low), 2), "close": round(float(x.Close), 2)} for i, x in h.iterrows()]))
        except Exception:
            self.yanit(500, "[]")

    def yanit(self, kod, govde):
        self.send_response(kod)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "private, no-store")
        self.end_headers()
        self.wfile.write(govde.encode())
