"""Lance l'Agent DER sur cet ordinateur et ouvre le navigateur.

    python lancer.py               -> ouvre l'application
    python lancer.py --auto-test   -> vérifie que l'application démarre et répond, puis s'arrête
                                      (utilisé après la construction du .exe ; n'ouvre aucune fenêtre)
"""

import socket
import sys
import threading
import urllib.request
import webbrowser

HOTE = "127.0.0.1"  # accessible uniquement depuis cet ordinateur
PORT = 8765
ADRESSE = f"http://{HOTE}:{PORT}/"


def port_occupe() -> bool:
    try:
        with socket.create_connection((HOTE, PORT), timeout=0.5):
            return True
    except OSError:
        return False


def est_agent_der() -> bool:
    """Vérifie que le programme qui occupe le port est bien l'Agent DER."""
    try:
        with urllib.request.urlopen(ADRESSE, timeout=2) as reponse:
            return "Agent DER" in reponse.read(4000).decode("utf-8", "replace")
    except OSError:
        return False


def auto_test() -> int:
    """Démarre le serveur sur un port libre, essaie les écrans et un DER d'exemple, puis s'arrête."""
    import json
    import os
    import tempfile
    import time

    os.environ["AGENT_DER_DONNEES"] = tempfile.mkdtemp(prefix="agent_der_test_")  # rien n'est écrit à côté du .exe
    import uvicorn
    from app.main import app

    with socket.socket() as s:
        s.bind((HOTE, 0))
        port = s.getsockname()[1]
    serveur = uvicorn.Server(uvicorn.Config(app, host=HOTE, port=port, log_level="warning"))
    fil = threading.Thread(target=serveur.run, daemon=True)
    debut = time.perf_counter()
    fil.start()
    base = f"http://{HOTE}:{port}"
    erreurs = []
    try:
        for _ in range(100):
            if serveur.started:
                break
            time.sleep(0.1)
        print(f"Démarrage : {time.perf_counter() - debut:.1f} s")
        for chemin in ("/", "/modele", "/email", "/clients", "/journal", "/reglages", "/static/js/preparer.js"):
            with urllib.request.urlopen(base + chemin, timeout=10) as r:
                print(f"  {chemin} : {r.status}")
        texte = "Rendez-vous avec Madame Claire Exemple le 3 mars 2026. E-mail : c.exemple@exemple.fr"
        req = urllib.request.Request(base + "/api/extraire-texte", data=json.dumps({"texte": texte}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            res = json.load(r)
        valeurs = {k: v["valeur"] for k, v in res["valeurs"].items()}
        print(f"  extraction : nom = {valeurs.get('nom')!r}")
        if valeurs.get("nom") != "EXEMPLE":
            erreurs.append("extraction")
        t0 = time.perf_counter()
        req = urllib.request.Request(base + "/api/der/apercu", data=json.dumps({"valeurs": valeurs}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            res = json.load(r)
        print(f"  DER rempli : {len(res['pages'])} page(s), reste identique = {res['reste_identique']}, "
              f"{time.perf_counter() - t0:.2f} s")
        if not res["pages"] or not res["reste_identique"]:
            erreurs.append("DER")
        # Outlook et coffre Windows : on vérifie seulement qu'ils sont présents (aucune connexion, aucun compte).
        import keyring
        print(f"  coffre Windows : {type(keyring.get_keyring()).__name__}")
        if sys.platform == "win32":
            import win32com.client  # noqa: F401
            print("  pilote Outlook : présent")
    except Exception as e:  # noqa: BLE001 - on veut tout voir dans le journal de construction
        erreurs.append(repr(e))
    finally:
        serveur.should_exit = True
        fil.join(timeout=10)
    print("AUTO-TEST : OK" if not erreurs else f"AUTO-TEST : ÉCHEC {erreurs}")
    return 0 if not erreurs else 1


def main() -> None:
    for flux in (sys.stdout, sys.stderr):  # une console Windows ancienne ne doit jamais faire planter un print
        if flux and hasattr(flux, "reconfigure"):
            flux.reconfigure(errors="replace")
    if "--auto-test" in sys.argv:
        sys.exit(auto_test())

    if port_occupe():
        if est_agent_der():
            print(f"L'Agent DER est déjà ouvert : {ADRESSE}")
            webbrowser.open(ADRESSE)
        else:
            print(f"Le port {PORT} est utilisé par un autre programme. Fermez-le, puis relancez l'Agent DER.")
            if getattr(sys, "frozen", False):
                input("Appuyez sur Entrée pour fermer.")
        return

    import uvicorn  # chargé seulement si on démarre vraiment le serveur
    from app.main import app

    threading.Timer(1.0, lambda: webbrowser.open(ADRESSE)).start()
    arret = "fermez cette fenêtre pour arrêter" if getattr(sys, "frozen", False) else "Ctrl+C pour arrêter"
    print(f"Agent DER ouvert sur {ADRESSE}  ({arret})")
    uvicorn.run(app, host=HOTE, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
