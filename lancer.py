"""Lance l'Agent DER sur cet ordinateur et ouvre le navigateur."""

import threading
import webbrowser

import uvicorn

HOTE = "127.0.0.1"  # accessible uniquement depuis cet ordinateur
PORT = 8765


def main() -> None:
    adresse = f"http://{HOTE}:{PORT}/"
    threading.Timer(1.0, lambda: webbrowser.open(adresse)).start()
    print(f"Agent DER ouvert sur {adresse}  (Ctrl+C pour arrêter)")
    uvicorn.run("app.main:app", host=HOTE, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
