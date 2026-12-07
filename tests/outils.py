"""Outils communs aux tests : un serveur temporaire, toujours arrêté à la fin.

Les données vont dans un dossier temporaire : vos vrais réglages (donnees/) ne sont jamais touchés.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def dossier_donnees_temporaire():
    ancien = os.environ.get("AGENT_DER_DONNEES")
    with tempfile.TemporaryDirectory() as d:
        os.environ["AGENT_DER_DONNEES"] = d
        try:
            yield Path(d)
        finally:
            if ancien is None:
                os.environ.pop("AGENT_DER_DONNEES", None)
            else:
                os.environ["AGENT_DER_DONNEES"] = ancien


@contextmanager
def serveur():
    """Démarre l'Agent DER sur un port libre (jamais 8765), puis l'arrête."""
    import uvicorn

    from app.main import app

    port = port_libre()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    srv = uvicorn.Server(config)
    fil = threading.Thread(target=srv.run, daemon=True)
    fil.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    try:
        yield Client(f"http://127.0.0.1:{port}")
    finally:
        srv.should_exit = True
        fil.join(timeout=5)


class Client:
    def __init__(self, base: str):
        self.base = base

    def requete(self, chemin: str, corps: bytes | None = None, type_: str = "application/json",
                methode: str | None = None) -> tuple[int, bytes, dict]:
        req = urllib.request.Request(self.base + chemin, data=corps, method=methode or ("POST" if corps is not None else "GET"))
        if corps is not None:
            req.add_header("Content-Type", type_)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def get(self, chemin: str) -> tuple[int, bytes]:
        code, corps, _ = self.requete(chemin)
        return code, corps

    def post_json(self, chemin: str, donnees) -> tuple[int, dict]:
        code, corps, _ = self.requete(chemin, json.dumps(donnees).encode("utf-8"))
        return code, json.loads(corps or b"{}")

    def post_octets(self, chemin: str, octets: bytes) -> tuple[int, dict]:
        code, corps, _ = self.requete(chemin, octets, "application/octet-stream")
        return code, json.loads(corps or b"{}")


class Bilan:
    def __init__(self):
        self.echecs = 0

    def verifie(self, ok: bool, texte: str) -> None:
        print(("✅ " if ok else "❌ ") + texte)
        if not ok:
            self.echecs += 1

    def fin(self) -> int:
        print("\n" + ("✅ Tout est bon." if not self.echecs else f"❌ {self.echecs} vérification(s) en échec."))
        return 1 if self.echecs else 0
