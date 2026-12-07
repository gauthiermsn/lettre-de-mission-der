"""Lance l'Agent DER sur cet ordinateur et ouvre le navigateur."""

import socket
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


def main() -> None:
    if port_occupe():
        if est_agent_der():
            print(f"L'Agent DER est déjà ouvert : {ADRESSE}")
            webbrowser.open(ADRESSE)
        else:
            print(f"Le port {PORT} est utilisé par un autre programme. Fermez-le, puis relancez l'Agent DER.")
        return

    import uvicorn  # chargé seulement si on démarre vraiment le serveur

    threading.Timer(1.0, lambda: webbrowser.open(ADRESSE)).start()
    print(f"Agent DER ouvert sur {ADRESSE}  (Ctrl+C pour arrêter)")
    uvicorn.run("app.main:app", host=HOTE, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
