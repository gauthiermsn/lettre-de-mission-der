# Journal de la nuit (étapes 3 à 10)

Tenu au fil de l'eau. Chaque étape : plan, ce qui est fait, choix faits seul, incertitudes, test à faire.

## Décisions à valider

(Prises seul, en choisissant l'option la plus prudente et la plus simple à défaire.)

1. **Données du CGP** : rangées dans un dossier `donnees/` (ignoré par git). Pour le .exe : `donnees/` à côté du programme. Simple à sauvegarder ou à effacer.
2. **Comment les pointillés disparaissent** : ils sont *cachés* sous un rectangle de la couleur du fond, puis la valeur est écrite par-dessus. Le texte du modèle n'est jamais retouché. Conséquence : si on copie-colle le texte du PDF, les pointillés réapparaissent derrière la valeur. L'autre méthode (« caviardage » MuPDF) décalait le mot suivant d'une lettre : refusée.
3. **« Fait à Paris            , le … »** : la virgule du modèle reste à sa place, d'où un blanc après « Paris ». Respecte « seuls les passages changent ». Si vous préférez, on pourra rapprocher le texte (mais cela toucherait au modèle).
4. **Exemple de DER** : un DER fictif d'un cabinet inventé (« Cabinet Exemple Patrimoine ») est livré avec l'appli et sert tant que vous n'avez pas déposé le vôtre. L'ancien `app/exemple/modele.json` (Thomas Patrimoine, schéma de l'étape 1) a été remplacé par celui du DER fictif (pas de fichier supprimé).
5. **Le mot « Charlie » dans une case** (ex. client prénommé Charlie) : le DER est créé, avec un avertissement à l'écran. Plus prudent serait de bloquer, mais cela empêcherait de servir un vrai client nommé Charlie. À vous de dire.
6. **Historique (étape 9)** : aucun bouton pour l'effacer (règle « ne rien supprimer »). Les écrans Clients et Journal ne sont pas dessinés dans la maquette : je les ai faits simples, dans le même style.
7. **.exe non signé (étape 10)** : Windows prévient au premier lancement (« Exécuter quand même »). Un certificat de signature coûte de l'argent : à vous de décider.
8. **Fenêtre noire** visible quand l'application tourne (la fermer l'arrête). On pourra la cacher plus tard.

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

---

## Étape 4 : Mon modèle (repérer les passages à changer dans le PDF)

**Plan**
- Créer un DER vierge fictif (`outils/creer_der_exemple.py` → `app/exemple/DER_vierge_exemple.pdf`), 2 pages, police Arial, pointillés, tableau d'objectifs, cases à cocher.
- Lire le PDF déposé : pointillés (`.....`, `____`), cases `[Nom]`, `{nom}`, `JJ/MM/AAAA`, avec le libellé juste devant (« Remis à : », « Demeurant : », « par », « Fait à »…) pour deviner ce que devient chaque passage.
- Repérer le tableau Objectif · Horizon · Montant, le passage « Informations complémentaires », les cases Électronique / Papier.
- Écran : aperçu réel des pages avec les passages en jaune, tableau « Ce qui change », liste « Devient » modifiable, ✕ pour retirer, « + Ajouter un passage » (on tape le texte exact du PDF), « Enregistrer le modèle ».

**Fait**
- `app/der/analyse.py` (lecture du modèle, sans rien modifier), `app/der/champs.py` (catalogue « devient »), `app/der/stockage.py`, `app/api_modele.py`, écran `modele.html` + `modele.js`.
- Un passage au libellé inconnu (ex. « Téléphone : ..... ») devient une case vide (rouge) sur l'écran Préparer, à remplir à la main.
- En remplaçant le modèle, l'ancien PDF est gardé (`donnees/modele_precedent.pdf`) : rien n'est supprimé.
- Vérifié dans Edge : dépôt, ajout d'un passage, enregistrement, l'écran Préparer s'adapte. Aucune erreur.
- `tests/test_der.py` (sert aussi à l'étape 5) : 28 vérifications, toutes bonnes.

**Choix faits seul**
- Le libellé décide du champ (« Remis à » → civilité prénom nom ; « par » → conseiller ; « le » → date de remise…). À vérifier par le CGP sur l'écran, c'est fait pour ça.
- Le tableau d'objectifs est repéré par ses traits ; sans traits, 3 lignes estimées et un avertissement.

**Incertain**
- Testé sur le DER fictif, sur une variante (crochets, police Times) et sur la maquette. Votre vrai DER peut avoir une mise en page que je n'ai pas prévue (ex. champs de formulaire PDF, texte en image) : à tester avec lui en premier.

**Test à faire demain**
1. Ouvrez l'appli, menu « Mon modèle » : le DER fictif s'affiche avec 6 passages en jaune.
2. Changez un « Devient », cliquez « Enregistrer le modèle » : message de confirmation.
3. Déposez **votre** DER vierge (PDF) : regardez ce qui est repéré, corrigez, enregistrez.
4. `.venv\Scripts\python tests	est_der.py` : tout en ✅.

---

## Étape 5 : remplissage du PDF

**Plan**
- Remplir le DER du cabinet à partir des cases de l'écran : chaque passage reçoit sa valeur, même police, même taille, même couleur ; tableau des objectifs, informations complémentaires, croix dans la case du support.
- Aperçu exact (images du vrai PDF) à droite, mis à jour un instant après chaque modification.
- « Ouvrir le PDF » crée le fichier dans `donnees/DER créés/` et l'ouvre. Jamais d'écrasement : un 2e DER le même jour devient `…_2.pdf`.
- Contrôle « Texte réglementaire inchangé » calculé pour de vrai : on compare l'image des pages au modèle, en dehors des passages remplis.

**Fait**
- `app/der/remplir.py`, `app/der/polices.py`, `app/api_der.py` ; écran Préparer branché (aperçu, contrôles, « Ouvrir le PDF »).
- Police : celle du PDF si elle y est complète ; sinon la même police installée sur l'ordinateur (Arial, Calibri, Times…) ; sinon Helvetica, et le contrôle « Police du modèle remplacée » s'affiche.
- Texte trop long : écrit un peu plus petit (signalé si la réduction dépasse 10 %), ou signalé s'il dépasse.
- Du dépôt d'un .docx au PDF prêt : 0,98 s (test automatique, limite 3 s).
- Tests : `tests/test_der.py` (28 ✅) et `tests/test_ecrans.py` (28 ✅).

**Choix faits seul**
- Les DER créés vont dans `donnees/DER créés/`, nommés `DER_NOM_AAAA-MM-JJ.pdf`.
- Si une case contient le mot « Charlie » (ex. un client prénommé Charlie), le DER est créé mais un avertissement s'affiche. Voir « Décisions à valider ».
- Un objectif en trop (plus que de lignes dans le tableau) n'est pas écrit ; l'écran le signale déjà.

**Incertain**
- La vérification « pixel près » compare le rendu à 72 dpi à l'écran (144 dpi dans le test) : très fiable, mais ce n'est pas une comparaison du fichier octet par octet (impossible, puisqu'on ajoute du texte).

**Test à faire demain**
1. Lancez l'appli, déposez `tests\comptes_rendus\cr05.docx`.
2. À droite, l'aperçu montre le vrai DER rempli ; modifiez une case : l'aperçu suit.
3. Cliquez « Ouvrir le PDF » : le DER s'ouvre dans un nouvel onglet.
4. Comparez-le à `app\exemple\DER_vierge_exemple.pdf` : seuls les pointillés ont changé.
5. `.venv\Scripts\python tests\test_ecrans.py` : tout en ✅.

---

## Étape 6 : onglet E-mail (modèles)

**Plan**
- Modèles « Envoi du DER » et « Relance si non signé », + « Nouveau modèle » ; objet, message, cases à insérer au curseur ([civilité] [prénom] [nom] [date] [conseiller] [lieu]), signature, « Joindre le DER en PDF », aperçu avec un client d'exemple.
- Enregistrement local (`donnees/emails.json`) ; « Revenir au texte par défaut ».
- Le panneau « Le brouillon » de l'écran Préparer utilise le modèle choisi (liste déroulante s'il y en a plusieurs).

**Fait**
- `app/courriel/gabarit.py` (remplissage côté serveur, pour le vrai brouillon) et `app/static/js/courriel.js` (même règle, pour les aperçus).
- `app/api_email.py`, écran `email.html` + `email.js`. Vérifié dans Edge : insertion au curseur, nouveau modèle, enregistrement, brouillon à jour sur l'écran Préparer.

**Choix faits seul**
- [date] = date du rendez-vous. [nom] est écrit « Moreau » (et non « MOREAU ») dans l'e-mail ; « de la Tour » garde sa particule en minuscule.
- Les deux modèles fournis ne peuvent pas être retirés (seulement remis au texte par défaut) ; les modèles ajoutés peuvent l'être.
- Un modèle est « utilisé par défaut pour le brouillon » (bouton rond en haut du modèle).

**Incertain**
- Avec Outlook, la signature vient d'Outlook ; la signature collée ici sert pour Gmail et « autre messagerie » (réglé à l'étape 7).

**Test à faire demain**
1. Menu « E-mail » : modifiez le message, cliquez dans le texte puis sur « [prénom] » : la case s'insère au curseur.
2. L'aperçu à droite se met à jour (Monsieur Dupont, en vert).
3. « + Nouveau modèle », donnez-lui un nom, « Enregistrer le modèle ».
4. Écran Préparer : déposez un compte rendu ; le brouillon reprend votre texte et votre signature.

---

## Étape 7 : brouillon Outlook / Gmail avec le PDF joint

**Plan**
- Outlook (pywin32) : créer le mail, l'afficher (Outlook y ajoute la signature par défaut), placer le message avant la signature, joindre le PDF, l'enregistrer dans Brouillons. Jamais `Send`.
- Gmail : IMAP + mot de passe d'application rangé dans le coffre Windows (keyring) ; dépôt du brouillon dans le dossier « Brouillons ». Pas de SMTP : rien ne peut partir.
- Repli « Autre messagerie » : lien `mailto:` prérempli + ouverture du dossier du PDF (le PDF est sélectionné dans l'explorateur).
- Tout tester avec des simulations : aucune vraie boîte mail, aucun envoi.

**Fait**
- `app/courriel/messagerie.py`, `app/api_messagerie.py` ; écran « Connexion et réglages » (partie boîte mail) vivant ; bouton « Créer le brouillon » branché ; pastille en haut de l'écran Préparer (« Outlook · brouillons », « Gmail connecté · brouillons », « Messagerie : à choisir »…).
- Si Gmail ou Outlook échoue : message clair + bouton « Ouvrir avec ma messagerie par défaut ».
- `tests/test_messagerie.py` : 28 vérifications, avec faux Outlook, faux Gmail, faux coffre Windows. Toutes bonnes. Notamment : jamais d'envoi, PDF joint, message avant la signature d'Outlook, mot de passe jamais écrit dans un fichier ni renvoyé à l'écran, « Déconnecter » le retire du coffre.
- Nouvelles bibliothèques : `pywin32` (seul moyen fiable de piloter Outlook installé) et `keyring` (coffre Windows). Chargées seulement au moment de s'en servir.

**Choix faits seul**
- Tant qu'aucune messagerie n'est choisie : « Autre messagerie » (la plus sûre : aucune connexion).
- Gmail : le mot de passe est vérifié (connexion à Gmail) **avant** d'être rangé dans le coffre.
- Outlook : le brouillon s'ouvre à l'écran **et** est enregistré dans Brouillons.
- Avec Outlook, la signature collée dans l'onglet E-mail n'est pas ajoutée (celle d'Outlook suffit).

**Incertain / bloqué**
- Outlook n'est pas installé sur cet ordinateur : code testé seulement en simulation. **À tester demain pour de vrai.**
- Gmail : jamais connecté pour de vrai (consigne). Le nom du dossier Brouillons est lu dans Gmail (marque « \Drafts »), donc il marche en français comme en anglais ; à confirmer demain.
- Un lien `mailto:` ne peut pas joindre de fichier : c'est pourquoi le dossier du PDF s'ouvre.

**Test à faire demain** (avec une boîte de test si possible)
1. « Connexion et réglages » › Gmail : votre adresse + un mot de passe d'application › « Connecter Gmail ».
2. Écran Préparer : déposez `cr05.docx`, « Créer le brouillon » : le brouillon apparaît dans Gmail › Brouillons, avec le PDF. **Rien n'est envoyé.**
3. Si Outlook est installé : « Utiliser Outlook », recommencez : le brouillon s'ouvre dans Outlook avec votre signature.
4. « Autre messagerie » : votre messagerie s'ouvre et l'explorateur montre le PDF.
5. `.venv\Scripts\python tests\test_messagerie.py` : tout en ✅.

---

## Étape 8 : réglages et contrôles

**Plan**
- Rendre modifiables les infos du cabinet : lieu, conseiller, fin de RC Pro, fin d'ORIAS, support de remise par défaut. Bouton « Enregistrer ».
- Contrôles RC Pro / ORIAS : vert si à jour, orange 60 jours avant l'échéance, alerte si expiré ou date illisible.
- Contrôles en plus sur l'écran Préparer : e-mail du client mal écrit, date de remise illisible, lieu ou conseiller vide, messagerie pas choisie.

**Fait**
- `app/api_reglages.py`, `app/static/js/controles.js` (règles communes aux deux écrans), écran réglages branché.
- Dates acceptées : `31/12/2026` (ou `2026-12-31`, remise au bon format). Date impossible (31/02) refusée avec un message clair. Aucune case obligatoire.
- Tests ajoutés à `tests/test_ecrans.py` (32 ✅ au total) ; vérifié dans Edge.

**Choix faits seul**
- Alerte 60 jours avant l'échéance (modifiable : `ALERTE_JOURS` dans `controles.js`).
- Les contrôles avertissent mais ne bloquent jamais la création du DER ni du brouillon (règle « aucune case obligatoire »).

**Incertain**
- Rien de particulier.

**Test à faire demain**
1. « Connexion et réglages » : mettez une date ORIAS passée (ex. 01/01/2020) : l'alerte « expiré » apparaît tout de suite.
2. « Enregistrer », puis écran Préparer : la même alerte est dans « Contrôles ».
3. Tapez une date impossible (31/02/2027) et enregistrez : message clair, rien n'est enregistré.
4. Remettez vos vraies dates.

---

## Étape 9 : historique local (Clients, Journal)

**Plan**
- Noter chaque action dans `donnees/historique.json` (sur cet ordinateur seulement) : DER créé, brouillon préparé, modèle enregistré, réglages, messagerie, modèles d'e-mail.
- Écran « Clients » : un client par nom + prénom, avec son dernier DER (lien pour l'ouvrir) et son dernier brouillon.
- Écran « Journal » : toutes les actions, de la plus récente à la plus ancienne. Recherche sur les deux écrans.

**Fait**
- `app/historique.py`, `app/templates/clients.html`, `app/templates/journal.html`, `app/static/js/historique.js` ; les deux entrées sont ajoutées au menu (comme dans la maquette).
- L'historique ne fait jamais échouer une action : s'il ne peut pas écrire, le DER et le brouillon se créent quand même.
- Historique abîmé : il est gardé de côté (`historique_abime_<date>.json`), jamais effacé, et un nouveau repart.
- Tests ajoutés à `tests/test_ecrans.py` ; vérifié dans Edge (2 clients, 4 actions, recherche).

**Choix faits seul**
- La maquette ne dessine pas ces écrans (seulement le menu) : je les ai faits dans le même style, très simples (un tableau + une recherche).
- Le journal garde les 5 000 dernières actions.
- Un même client = même nom + prénom (accents et majuscules ignorés).

**Incertain**
- Deux clients homonymes seraient regroupés. Rare, à revoir si besoin (ajouter l'e-mail dans la clé).
- Pas de bouton pour effacer l'historique (règle : ne rien supprimer). **Décision à valider** si vous en voulez un.

**Test à faire demain**
1. Préparez deux DER (ex. `cr05.docx` puis `cr01.txt`) et créez les brouillons.
2. Menu « Clients » : les deux clients apparaissent, avec le lien vers leur PDF.
3. Menu « Journal » : les actions sont là ; tapez « brouillon » dans la recherche.

---

## Étape 10 : .exe, GitHub Actions, mise en ligne

**Plan**
- Construire un dossier `Agent DER` avec `Agent DER.exe` (PyInstaller, version dossier), sans Python à installer.
- Un mode `--auto-test` : le programme démarre, ouvre chaque écran, lit un texte d'exemple, remplit le DER d'exemple, vérifie qu'Outlook et le coffre Windows sont présents, puis s'arrête.
- GitHub Actions (Windows, Python 3.13) : tests, construction, auto-test du .exe, puis le dossier est gardé comme « artifact » (30 jours). **Aucune release publique.**

**Fait**
- `outils/construire_exe.py` (la recette de construction), `requirements-construction.txt` (PyInstaller 6.16), `.github/workflows/construire.yml`, `lancer.py --auto-test`, section « Installer » dans le README.
- Construit et vérifié sur cet ordinateur : `dist\Agent DER\Agent DER.exe --auto-test` → OK, en 2,4 s au total (démarrage 0,1 s, DER rempli 0,2 s).
- Taille : 136 Mo (dont 94 Mo pour PyMuPDF). Les bibliothèques d'IA que PyMuPDF installe sans s'en servir (onnxruntime, numpy, networkx…) sont **exclues** du .exe.
- Les données du CGP vont dans `donnees\` à côté du .exe ; si ce dossier n'est pas modifiable (ex. Program Files), dans `%LOCALAPPDATA%\Agent DER\donnees`.

**Choix faits seul**
- Fenêtre noire (console) visible : la fermer arrête l'application. Simple et clair ; on pourra la cacher plus tard (icône près de l'horloge).
- Le .exe n'est pas signé : Windows affichera « Windows a protégé votre ordinateur » au premier lancement (expliqué dans le README). Signer demande un certificat payant : **décision à valider**.
- Pas d'icône personnalisée pour l'instant.

**Incertain**
- **Construction GitHub : réussie** (exécution 47943729725) : tests, construction, auto-test du .exe, tout est vert. Artifact `Agent-DER-windows` : 89 Mo (zip). Aucune release (vérifié : la liste des releases est vide).
- Correction faite en route : « Mon modèle » répondait avant d'avoir lu le fichier déposé, ce qui coupait parfois la connexion sous Windows (1 fois sur 6 dans les tests). Corrigé, 10 sur 10 ensuite.
- Le .exe n'a été essayé qu'en mode `--auto-test` (sans ouvrir de navigateur). Le vrai double-clic reste à faire demain.

**Test à faire demain**
1. Sur GitHub : onglet « Actions » › « Construire le .exe » › dernière exécution verte › en bas, « Artifacts » › téléchargez `Agent-DER-windows`.
2. Décompressez le zip dans Documents, double-cliquez sur `Agent DER.exe` (« Exécuter quand même » si Windows prévient).
3. Le navigateur s'ouvre : déposez `tests\comptes_rendus\cr05.docx`, vérifiez l'aperçu, créez le PDF.
4. Fermez la fenêtre noire : l'application s'arrête. Le dossier `donnees` est à côté du .exe.

---

## À savoir en arrivant

- Votre serveur lancé le 7 décembre à 20 h 54 (`lancer.py`, port 8765) tourne toujours : je n'y ai pas touché. Il utilise l'ancien code : fermez-le puis relancez `lancer.py` pour voir la nouvelle version.
- Tous mes serveurs de test ont été arrêtés.
- Score extracteur à la fin de la nuit : 100 % de champs justes, 0 « sûr » faux, aucun plantage. Dossier `lot_c` non touché.

---

## Résumé de la nuit

1. **Tout est fait (étapes 3 à 10)** et envoyé sur GitHub, un commit par étape. Tous les tests sont verts, ici et sur GitHub.
2. **Marche** : dépôt du compte rendu → cases remplies → aperçu → PDF du DER en moins d'1 s, rien d'autre ne change dans le modèle (vérifié au pixel près).
3. **Marche** : Mon modèle (passages repérés tout seuls), onglet E-mail, réglages avec alertes RC Pro / ORIAS, écrans Clients et Journal.
4. **Marche** : le .exe se construit sur GitHub et démarre (auto-test), téléchargeable dans l'onglet Actions (artifact, pas de release).
5. **Non testé pour de vrai** : Gmail et Outlook (simulations seulement ; Outlook absent de ce PC). C'est le plus important à tester.
6. **Limites** : .exe non signé (alerte Windows au 1er lancement) ; pointillés seulement cachés sous la valeur ; Clients/Journal faits sans maquette.
7. **Décisions à valider** : les 8 points en haut de ce journal (surtout : « Charlie » dans une case = avertissement, .exe non signé, pas de bouton pour effacer l'historique).
8. **Tests demain, dans l'ordre** : ① Gmail : connecter puis « Créer le brouillon » avec `cr05.docx` → brouillon + PDF dans Gmail, rien d'envoyé.
9. ② Votre vrai DER vierge dans « Mon modèle », puis un DER rempli : comparez au modèle. ③ Télécharger l'artifact et double-cliquer sur le .exe. ④ Outlook si vous l'avez.
10. ⑤ Réglages (date ORIAS passée → alerte). ⑥ Clients et Journal. ⑦ `tests	est_messagerie.py` et les autres tests en ligne de commande.

---

## « Mon modèle » par comparaison de 2 DER remplis (demande du 8 décembre)

**Plan**
1. **Banc de tests** : ajouter le compte rendu fictif MAR-07 (`cr21.pdf`). Extracteur : un tableau lu cellule par cellule (Objectif / Horizon / Montant puis les valeurs, une par ligne) donne des objectifs complets ; « garde une épargne de précaution » n'est pas un objectif.
2. **2 DER fictifs** (`tests/der_paire/`), même structure que le vôtre, imprimés par Edge comme le vôtre (polices Type3) : un client avec 1 objectif, une cliente avec 3 objectifs, nom dans le texte (« Je soussigné / soussignée »), date en couverture et dans l'attestation, adresse, e-mail, phrase sur le support, signatures « Lu et approuvé, le ..... / ..... / ..... ».
3. **Comparaison** (`app/der/comparaison.py`) : les mots des 2 DER, dans l'ordre de lecture, comparés d'un bloc (une page qui déborde ne gêne pas). Identique = texte du cabinet, jamais touché. Différent = une case. Dates, noms (avec civilité), adresses, e-mails reconnus par regex ; « soussigné / soussignée » s'accorde tout seul. Une même valeur à plusieurs endroits = une seule case. Le tableau d'objectifs = un seul tableau, même avec un nombre de lignes différent. Doute = case « Autre » nommée « Passage page N ».
4. **Base du DER généré** : celui des 2 DER qui a le plus de lignes d'objectifs. Ses passages client sont **vraiment effacés** du PDF (et pas seulement cachés : sinon on pourrait copier-coller le nom de l'ancien client). Vérifié sur votre DER : l'effacement ne bouge rien d'autre, au pixel près.
5. **Sécurité** : après chaque DER créé, on cherche dans le PDF (texte, titre, propriétés) les valeurs des anciens clients. S'il en reste une : contrôle rouge « Le nom de l'ancien client apparaît encore page X ».
6. **Polices** : police embarquée en partie (ex. Playfair) réutilisée si toutes les lettres y sont ; sinon, et pour les polices Type3, la police installée la plus proche (mesurée sur la largeur des lettres du modèle). Contrôle orange « Police du modèle remplacée ».
7. **Écran Mon modèle** : dépôt de 2 DER (ou d'un DER vierge, comme avant) ; aperçu des 2 DER côte à côte, différences surlignées ; à droite, les cases en langage simple (renommer, changer le type, retirer) ; « + Ajouter un passage » en cliquant ou en entourant le texte dans l'aperçu ; « C'est bon, enregistrer ».
8. **Écran Préparer** : les cases du modèle, avec leur nom, remplies depuis le compte rendu quand c'est possible. Jamais bloquant.
9. **Tests** : bons passages, bon type, signatures intactes, aucun reste de l'ancien client, comparaison en moins de 3 s, reste du PDF identique au pixel près.

**Données réelles** : vos 2 DER restent dans `donnees/` (jamais sur GitHub). Votre DER n'est jamais copié dans le dépôt ; je l'ai seulement lu pour comprendre sa structure.

### Résultat (8 décembre)

Fait :
- **Mon modèle** demande 2 DER remplis pour 2 clients. Le DER vierge à pointillés reste possible (lien sous les dépôts).
- **Comparaison** (`app/der/comparaison.py`) : les 2 PDF sont lus mot à mot, toutes pages. Ce qui est identique ne bouge jamais ; ce qui diffère devient une case. Types reconnus par regex : client (civilité · prénom · nom), date de remise, date du rendez-vous, adresse, e-mail, conseiller, lieu, support de remise, sinon « Autre » (« Passage page 6 »). Une même valeur à plusieurs endroits = une seule case. Le tableau d'objectifs est reconnu comme un seul tableau, même avec 1 ligne d'un côté et 3 de l'autre.
- **Écran** : les 2 DER côte à côte, différences surlignées ; à droite les cases en langage simple (renommer, changer le type, retirer) ; « + Ajouter un passage » par clic ou en entourant le texte dans l'aperçu (saisie du texte en secours) ; « C'est bon, enregistrer ».
- **Remplissage** : le texte de l'ancien client est réellement retiré du PDF (pas juste caché), puis la nouvelle valeur est écrite. Les propriétés du PDF sont nettoyées.
- **Sécurité** : après chaque DER créé, on cherche les valeurs des anciens clients. S'il en reste une : bandeau rouge « Le nom de l'ancien client apparaît encore page X ».
- **Polices Type3** : impossible de les réutiliser ; l'application choisit la police la plus proche (largeur + épaisseur du trait) et affiche « Police du modèle remplacée par … ».
- **Préparer** : si le DER contient l'e-mail du client, une seule case sert au DER et au brouillon.
- **Compte rendu MAR-07** : tableau lu cellule par cellule, « garde une épargne de précaution » n'est plus un objectif. Ajouté au banc (cr21).

Tests : `tests/test_comparaison.py` (2 DER fictifs dans `tests/der_paire`, créés par `outils/creer_der_paire.py`) : comparaison 0,2 s, bons types, signatures intactes, aucun reste, pages identiques au pixel près hors des passages. Banc : 100 %, 0 « sûr » faux. Tous les autres tests au vert.

Limites connues :
- Si la nouvelle valeur est plus courte que l'ancienne, un blanc reste avant le texte qui suit (« Remis le 5 janvier 2027   par ») : on ne déplace jamais le texte du cabinet.
- Le DER de base est celui qui a le plus de lignes d'objectifs.
- Une différence présente dans un seul DER (ex. une ligne en plus ailleurs que dans le tableau) est signalée « non reprise ».
- Vérifié aussi sur le vrai DER de Gauthier, en local seulement (rien copié dans le dépôt).
