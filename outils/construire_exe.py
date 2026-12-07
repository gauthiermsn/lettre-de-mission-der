"""Construit l'Agent DER en dossier .exe (PyInstaller, version « dossier »).

Lancer : .venv\Scripts\python outils\construire_exe.py
Résultat : dist\Agent DER\Agent DER.exe  (dist/ et build/ sont ignorés par git)

Utilisé aussi par GitHub Actions (.github/workflows/construire.yml).
"""

from __future__ import annotations

import sys
from pathlib import Path

import PyInstaller.__main__

RACINE = Path(__file__).resolve().parent.parent
SEP = ";" if sys.platform == "win32" else ":"

# PyMuPDF 2.2 installe ces bibliothèques (mise en page par IA) sans s'en servir ici : on ne les embarque pas.
# Pas d'IA, programme plus léger et plus rapide à ouvrir.
EXCLUS = ["onnxruntime", "numpy", "networkx", "pymupdf4llm", "pymupdf_layout", "yaml",
          "tkinter", "unittest", "pydoc", "test", "smtplib"]

DONNEES = [
    ("app/templates", "app/templates"),
    ("app/static", "app/static"),
    ("app/exemple", "app/exemple"),
    ("app/extraction/prenoms.txt", "app/extraction"),
]


def main() -> None:
    args = [
        str(RACINE / "lancer.py"),
        "--name", "Agent DER",
        "--onedir",
        "--console",  # une fenêtre noire : la fermer arrête l'application
        "--noconfirm", "--clean",
        "--distpath", str(RACINE / "dist"),
        "--workpath", str(RACINE / "build"),
        "--specpath", str(RACINE / "build"),
        "--collect-submodules", "uvicorn",
        "--collect-submodules", "app",
        "--hidden-import", "win32timezone",
        "--copy-metadata", "keyring",
    ]
    for source, cible in DONNEES:
        args += ["--add-data", f"{RACINE / source}{SEP}{cible}"]
    for module in EXCLUS:
        args += ["--exclude-module", module]
    PyInstaller.__main__.run(args)


if __name__ == "__main__":
    main()
