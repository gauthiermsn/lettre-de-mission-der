# lettre-de-mission-der

## Agent DER

Application locale pour CGP : déposez le compte rendu du rendez-vous, l'application remplit le DER de votre cabinet (PDF) et prépare le brouillon d'e-mail. Rien n'est envoyé sans vous. Aucune IA, tout reste sur votre ordinateur.

### Installer (CGP)

1. Téléchargez le dossier « Agent-DER-windows » (zip) et décompressez-le où vous voulez (ex. dans Documents).
2. Double-cliquez sur `Agent DER.exe`. Le navigateur s'ouvre sur l'application.
   Si Windows affiche « Windows a protégé votre ordinateur » : « Informations complémentaires », puis « Exécuter quand même » (le programme n'est pas encore signé).
3. Pour arrêter : fermez la fenêtre noire.

Vos données (réglages, modèle, DER créés, historique) sont rangées dans le dossier `donnees`, à côté du programme.

### Développer

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python lancer.py
```

Tests : `tests\score.py`, `tests\test_robustesse.py`, `tests\test_der.py`, `tests\test_ecrans.py`, `tests\test_messagerie.py`.
Construire le .exe : `pip install -r requirements-construction.txt` puis `python outils\construire_exe.py` (aussi fait automatiquement par GitHub Actions à chaque push).
