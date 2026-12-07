# Journal de la nuit (étapes 3 à 10)

Tenu au fil de l'eau. Chaque étape : plan, ce qui est fait, choix faits seul, incertitudes, test à faire.

## Décisions à valider

(Prises seul, en choisissant l'option la plus prudente et la plus simple à défaire.)

1. **Données du CGP** : rangées dans un dossier `donnees/` (ignoré par git). Pour le .exe : `donnees/` à côté du programme. Simple à sauvegarder ou à effacer.

---

## Étape 3 : écran « Préparer un DER » branché sur l'extracteur

**Plan**
- Deux adresses côté serveur : `/api/extraire` (fichier déposé, envoyé tel quel) et `/api/extraire-texte` (texte collé).
- Pas de nouvelle bibliothèque : le fichier est envoyé brut, sans formulaire « multipart » (qui demanderait `python-multipart`).
- L'écran démarre vide (toutes les cases rouges), puis se remplit au dépôt. Glisser-déposer, bouton « Choisir un fichier », lien « coller le texte ».
- Un fichier illisible affiche un message clair ; les cases restent modifiables à la main.
- Tests automatiques : dépôt .txt / .docx / .pdf, texte collé, fichier abîmé, temps < 1 s.

**Fait**
- `app/main.py` : adresses `/api/extraire` et `/api/extraire-texte` ; l'extracteur est chargé une fois au démarrage.
- `app/donnees.py` : lecture/écriture des données locales (`donnees/`), avec repli sur l'exemple fictif.
- Écran : glisser-déposer, bouton « Choisir », « coller le texte », message clair si le fichier est illisible, temps de lecture affiché.
- `tests/test_ecrans.py` : 14 vérifications (écrans, 3 formats, texte collé, 5 fichiers bizarres). Tout passe ; dépôt d'un .docx en ~50 ms.
- Vérifié dans un vrai navigateur (Edge sans fenêtre) : dépôt de `cr05.docx`, 11 cases remplies sur 13, aucune erreur JavaScript.

**Choix faits seul**
- L'écran démarre vide (cases rouges) au lieu de l'exemple « Jean Dupont » : on voit tout de suite ce qui vient du compte rendu.
- Nom du PDF : `DER_<NOM>_<date>.pdf`.
- Découverte : PyMuPDF 2.2 installe aussi des bibliothèques lourdes (onnxruntime, numpy) qu'il **n'utilise pas** à l'import. Elles seront exclues du .exe (étape 10).

**Incertain**
- Dans la ligne d'objectifs, un libellé long (« Épargne de précaution ») est coupé dans sa case, car les 3 colonnes ont la même largeur (demandé à l'étape 1). Le texte complet apparaît dans l'aperçu.

**Test à faire demain**
1. `.venv\Scripts\python lancer.py` (le navigateur s'ouvre).
2. Glissez `tests\comptes_rendus\cr05.docx` dans la zone « Le compte rendu ».
3. Les cases se remplissent (Madame Isabelle MOREAU…), avec leurs pastilles vert/orange/rouge.
4. Cliquez « coller le texte », collez quelques lignes, cliquez « Lire ce texte ».
5. Déposez une image (.png) : un message clair s'affiche, rien ne plante.
