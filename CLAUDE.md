# Projet : Agent DER (Charlie Club)

## Le but
Application locale pour CGP (conseillers en gestion de patrimoine), distribuée aux membres de Charlie Club. Le CGP dépose le compte rendu de son rendez-vous. L'application remplit automatiquement le DER (document d'entrée en relation) de son cabinet, en PDF, et crée un brouillon d'e-mail avec le PDF joint. Rien n'est jamais envoyé sans lui : l'application prépare, le CGP décide. La lettre de mission viendra plus tard (V2).

## Qui je suis
Gauthier. Ingénieur, mais débutant en code. Windows. Explique chaque étape en une ou deux phrases simples, en français. Avant chaque commande, dis ce qu'elle fait. Réponses courtes.

## Règles de travail
- Toujours présenter un plan avant de coder, et attendre mon accord.
- Une étape à la fois. Chaque étape se termine par un test que je peux faire moi-même.
- Ne jamais supprimer un fichier sans me demander.
- Le dépôt GitHub est PUBLIC : uniquement des données fictives. Jamais de vraie donnée client.
- Aucun mot de passe, aucune clé, aucun e-mail réel dans le code ou sur GitHub.
- Après chaque étape réussie : commit avec un message clair en français, puis push.
- Si quelque chose n'est pas clair, me poser la question plutôt que deviner.

## Exigences non négociables
- Le CGP ne ressaisit rien : pas d'Excel, pas de tableau à remplir.
- Entrée : compte rendu rédigé de n'importe quelle façon (.pdf, .docx, .txt ou texte collé). Pas de format imposé.
- Sortie : le DER du cabinet rempli, en PDF. Le modèle n'est jamais modifié.
- Pas d'IA en V1. Aucune donnée client envoyée à une IA.
- Moins de 3 secondes entre le dépôt du compte rendu et le PDF prêt.
- Jamais d'envoi, de signature ou de décision sans validation humaine.
- Ne jamais écrire « données 100 % sécurisées » dans l'application.
- Le DER généré reproduit exactement le modèle du cabinet (même mise en page, même texte, mêmes polices). Seuls les passages choisis changent. On part toujours du PDF du cabinet, jamais d'un modèle à nous.
- Le nom « Charlie » n'apparaît jamais dans le DER généré.
- Aucune case n'est obligatoire : une case vide (rouge) ne bloque jamais la création du DER ni du brouillon.
- Installation très facile : un dossier .exe à télécharger, double-clic, ça marche. Aucun Python ni réglage à installer chez le CGP.
- Rapide et fiable dès le dépôt du compte rendu : moins de 3 secondes jusqu'au PDF, viser moins d'1 seconde pour l'extraction.
- Pas de bibliothèque lourde (pas de spaCy, pandas, torch…). Chaque nouvelle dépendance est justifiée. Les bibliothèques lentes à charger se chargent une fois au démarrage, jamais à chaque dépôt. Dates, noms, montants : regex seulement pour l'instant (pas de dateparser ni de rapidfuzz).
- Un fichier illisible ou bizarre ne fait jamais planter l'appli : message clair, champs modifiables à la main.

## Les écrans (fidèles à docs/maquette/maquette.pdf)
Menu à gauche : Préparer un DER, Mon modèle, E-mail, Connexion et réglages.
(La maquette montre aussi « Clients » et « Journal » : ils viendront à l'étape 9, pas avant.)

1. Préparer un DER (écran principal)
   - Zone 1 « Le compte rendu » : on dépose un fichier (.pdf, .docx, .txt) ou on colle le texte.
   - Zone 2 « Dans le DER » : pas de liste fixe, une case par passage défini dans « Mon modèle » (même vide). Rubrique Objectifs (lignes Objectif · Horizon · Montant, ajout / suppression) seulement si le modèle en a une. « À ajouter au DER » (texte libre) utilisé seulement si le modèle prévoit un passage d'informations complémentaires. Lieu, conseiller et support de remise viennent des réglages (lecture seule).
   - Zone 3 « Pour l'e-mail » : E-mail du client, Date du rendez-vous.
   - Chaque champ a un point de confiance : vert = sûr, orange = à vérifier, rouge = à compléter. Survoler un champ montre la phrase du compte rendu d'où il vient. Tout champ reste modifiable à la main.
   - À droite : Contrôles (RC Pro et ORIAS à jour…), Aperçu du DER, Le brouillon (destinataire, objet, message, pièce jointe), bouton « Créer le brouillon ».
2. Mon modèle : le CGP dépose son DER vierge (PDF). L'application propose « Ce qui change d'un client à l'autre ». Il peut corriger ou ajouter un passage.
3. E-mail : modèles (Envoi du DER, Relance, + Nouveau), Objet, Message, boutons pour insérer des cases ([civilité], [prénom], [nom], [date], [conseiller], [lieu]), signature, option « Joindre le DER en PDF », aperçu.
4. Connexion et réglages : messagerie (Outlook / Gmail / autre), infos du cabinet (lieu, conseiller, échéances RC Pro et ORIAS, support de remise par défaut : Électronique / Papier).
   Attention : la maquette parle de connexion « par la page officielle de Google ». C'est faux pour nous (pas d'OAuth). Adapter le texte au mot de passe d'application Gmail.

## Style (Charlie Club)
Fond #07100c, panneaux #0d1c15, bordures #1f3b2d, texte #eef5f1, texte secondaire #a9bdb3, accent vert #3ec088. Police Inter, titres avec Instrument Serif italique en accent. Champs alignés, hauteur identique, peu de texte. Reproduire la maquette au plus près.

## Choix techniques (V1)
- Python 3.13 + FastAPI, serveur sur localhost, ouvert automatiquement dans le navigateur.
- Interface : HTML/CSS + Alpine.js. Pas de framework lourd.
- Extraction par code : regex seulement (pas de dateparser ni de rapidfuzz pour l'instant). Bibliothèques actuelles : python-docx (.docx) et PyMuPDF (.pdf). L'extracteur donne un niveau de confiance par champ.
- Règle de l'extracteur : mieux vaut vide que faux. Au moindre doute (objectif écarté, plusieurs dates, rendez-vous décalé, plusieurs e-mails), la case reste vide ; un champ « sûr » ne doit jamais être faux.
- L'extraction est rangée derrière une interface simple, pour pouvoir ajouter plus tard une IA (clé API, par exemple Mistral) sans toucher au reste.
- Le modèle du cabinet est décrit dans un fichier JSON (passages, rubrique objectifs, informations complémentaires, support de remise) ; l'écran « Préparer un DER » se construit à partir de ce fichier.
- PDF avec PyMuPDF : seuls les passages choisis changent, même police et même taille ; le reste est identique au modèle.
- Brouillon d'e-mail, sans OAuth (pas de limite de 100 utilisateurs) :
  - Outlook classique via pywin32 (signature par défaut incluse) ;
  - Gmail via IMAP + mot de passe d'application, stocké dans le coffre Windows avec keyring (signature collée une fois dans l'onglet E-mail) ;
  - sinon, ouverture de la messagerie avec le mail prérempli et le dossier du PDF.
- Données locales dans donnees/ (ignoré par git).
- Livraison finale : .exe PyInstaller (version dossier), construit par GitHub Actions (Python 3.13).

## Tests
- tests/comptes_rendus/ : 20 comptes rendus fictifs, rédigés de façons très différentes (notes en vrac, phrases, puces, dates écrites autrement…), avec pour chacun les bonnes réponses attendues. 3 d'entre eux au style d'un compte rendu automatique Gemini.
- Un script affiche le score (champs justes / total) et le temps de chaque étape (lecture, extraction, total), et signale tout dépassement.
- Pour le PDF : un test compare le DER généré au modèle et vérifie que rien d'autre que les passages choisis n'a changé.

## Plan des étapes
1. Squelette : serveur + 4 écrans en HTML/CSS, sans logique.
2. Extracteur de champs + banc de 20 tests.
3. Écran « Préparer un DER » branché sur l'extracteur.
4. Mon modèle : repérer les passages à changer dans le PDF.
5. Remplissage du PDF.
6. Onglet E-mail (modèles).
7. Brouillon Outlook / Gmail avec PDF joint.
8. Réglages et contrôles (RC Pro, ORIAS).
9. Historique local (Clients, Journal).
10. .exe, GitHub Actions, mise en ligne.
