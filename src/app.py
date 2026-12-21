import json
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from alkhalil import Analyzer
from corpus import ROOT
from pipeline import ArabPOS


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data, typ="application/json"):
        if isinstance(data, dict):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", typ + "; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/status":
            return self.reply(200, {"ready": True})
        # Seuls les fichiers déclarés ici sont servis au navigateur.
        routes = {
            "/": ("index.html", "text/html"),
            "/index.html": ("index.html", "text/html"),
            "/style.css": ("style.css", "text/css"),
            "/app.js": ("app.js", "text/javascript"),
            "/data.js": ("data.js", "text/javascript"),
        }
        if self.path not in routes:
            return self.reply(404, {})
        file, typ = routes[self.path]
        self.reply(200, (ROOT / "web" / file).read_bytes(), typ)

    def do_POST(self):
        if (
            self.path != "/analyser"
            or self.headers.get("Origin") != self.server.url
            or self.headers.get_content_type() != "application/json"
        ):
            return self.reply(403, {})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            # Limiter la taille en octets avant de décoder le JSON.
            if not 0 < n <= 8192:
                raise ValueError("Taille invalide")
            body = json.loads(self.rfile.read(n))
            t = body["text"]
            if not isinstance(t, str) or not 0 < len(t.strip()) <= 600:
                raise ValueError("Saisissez de 1 à 600 caractères.")
            # Sérialiser les requêtes car les encodeurs et le processus Java sont partagés.
            with self.server.lock:
                answer = self.server.tagger.analyze(
                    t.strip(), body.get("encoder", "CAMeLBERT")
                )
        except (ValueError, KeyError, TypeError) as exc:
            return self.reply(400, {"error": str(exc)})
        except Exception:
            traceback.print_exc()
            return self.reply(
                500,
                {
                    "error": "Analyse interrompue. Consultez la console puis relancez si nécessaire."
                },
            )
        self.reply(200, answer)


def serve(tagger, launch=True):
    # Écouter sur la machine locale et laisser le système choisir un port libre.
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        http.tagger = tagger
        http.lock = threading.Lock()
        http.url = "http://127.0.0.1:" + str(http.server_port)
        print("ArabPOS prêt", http.url, flush=True)
        if launch:
            webbrowser.open(http.url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    print("Préparation du moteur et des ressources...", flush=True)
    with Analyzer() as a:
        system = ArabPOS(a)
        print("Test de démarrage CAMeLBERT...", flush=True)
        result = system.analyze("كتب محمد الدرس.")
        for head, out in result["models"].items():
            print(head, out["hybride"])
        if "--test" not in sys.argv:
            serve(system)
