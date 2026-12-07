"""Extracteur par règles (V1, sans IA).

Règle d'or : un champ « sûr » ne doit jamais être faux. Dans le doute : « à vérifier ».
"""

from __future__ import annotations

import re

from .dates import DateTrouvee, formater, trouver_dates
from .interface import A_VERIFIER, SUR, Champ, Contexte, Resultat
from .objectifs import trouver_objectifs
from .personnes import PRENOMS, identifier_client
from .texte import Phrase, cle, ligne_autour, normaliser, phrase_a, phrases

# ---------- Dates ----------
RE_FUTUR = re.compile(
    r"prochain|prochaine|enverra|enverrai|\bsera\b|seront|à envoyer|à transmettre|à remettre|avant le|relance|"
    r"rappeler|fixé|suivant|transmettra|jusqu'au|après signature|envoyer\b|remettre\b|après (?:la réunion|le r)|"
    r"☐|\[ \]", re.IGNORECASE)
# « initialement prévu le 3/12 », « décalé du 3/12 » : ce n'est plus la date du rendez-vous.
RE_ANCIENNE_DATE = re.compile(
    r"(?:initialement|au départ|d'abord)\s+(?:prévu|fixé)e?\s*(?:le|au|pour)?\s*$|"
    r"(?:décalé|reporté|déplacé|avancé)e?\s+(?:du|depuis le)\s*$", re.IGNORECASE)
RE_DECALAGE = re.compile(r"décal|report|déplac", re.IGNORECASE)
RE_PAS_RDV = re.compile(r"contact|téléphon|appel|orienté|\bnée?\b|depuis|naissance", re.IGNORECASE)
RE_RDV_AVANT = re.compile(
    r"(?:\brdv\b|rendez-vous|entretien|réunion|\bvue?\b|reçue?|rencontrée?|visio|compte[ -]rendu)[^.;]*$",
    re.IGNORECASE)
RE_DATE_SEULE = re.compile(r"^\s*(?:[-•*]\s*)?date(?: du rdv| rdv| du rendez-vous)?\s*:?\s*$", re.IGNORECASE)
RE_RDV_APRES = re.compile(r"^\s*[·—–\-,:]?\s*(?:\brdv\b|rendez-vous|entretien|réunion)", re.IGNORECASE)
RE_DER = re.compile(r"\bD\.?E\.?R\b|document d'entrée en relation", re.IGNORECASE)
RE_DER_FAIT = re.compile(r"remis|envoy|transmis|donné|\bok\b|fait|signé", re.IGNORECASE)

# ---------- E-mail, adresse ----------
RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_VOIES = (r"rue|av\.?|avenue|bd|boulevard|place|pl\.|allée|allee|chemin|impasse|quai|route|cours|square|"
          r"passage|résidence|lotissement|faubourg|chaussée|sentier|cité|villa|esplanade|promenade|hameau|lieu-dit")
RE_ADRESSE = re.compile(
    rf"\b(\d{{1,4}}(?:\s?(?:bis|ter))?,?\s+(?:{_VOIES})\s[^\n,;:]{{1,60}}?)\s*[,–-]?\s+(\d{{5}})\s+"
    # La ville commence par une majuscule (sensible à la casse : « Marseille mail … » s'arrête à « Marseille »).
    r"(?-i:([A-ZÀ-Ý][\w'-]*(?:[ -](?:[A-ZÀ-Ý][\w'-]*|sur|sous|en|lès|les))*))",
    re.IGNORECASE)
RE_ADRESSE_ETIQUETTE = re.compile(r"adresse|domicile|demeurant|habite|coordonnées|réside", re.IGNORECASE)


class ExtracteurRegles:
    """Extracteur V1 : regex et règles, aucune donnée envoyée nulle part."""

    def extraire(self, texte: str, modele: dict, contexte: Contexte) -> Resultat:
        texte = normaliser(texte or "")
        analyse = _Analyse(texte, contexte)
        resultat = Resultat()

        for passage in modele.get("passages", []):
            champ = passage.get("champ", passage.get("id"))
            fonction = CATALOGUE.get(champ)
            resultat.valeurs[passage["id"]] = fonction(analyse) if fonction else Champ()

        if (modele.get("objectifs") or {}).get("present"):
            resultat.objectifs = trouver_objectifs(texte, analyse.phrases, contexte.date_depot)

        resultat.email = {"email": analyse.email(), "date_rdv": analyse.date_rdv()}
        return resultat


class _Analyse:
    """Calculs partagés entre les champs, faits une seule fois par compte rendu."""

    def __init__(self, texte: str, contexte: Contexte):
        self.texte = texte
        self.contexte = contexte
        self.phrases: list[Phrase] = phrases(texte)
        self.dates: list[DateTrouvee] = trouver_dates(texte, contexte.date_depot)
        self._identite = None
        self._rdv = None

    # ----- Identité -----
    def identite(self):
        if self._identite is None:
            self._identite = identifier_client(self.texte, self.phrases, self.contexte.conseiller,
                                               self.contexte.cabinet)
        return self._identite

    def source(self, position: int) -> str:
        p = phrase_a(self.phrases, position)
        return p.texte if p else ""

    # ----- Date du rendez-vous -----
    def _rdv_candidats(self) -> list[tuple[int, DateTrouvee]]:
        candidats = []
        for d in self.dates:
            avant, apres = ligne_autour(self.texte, d.debut, d.fin)
            avant = avant[-50:]
            phrase = phrase_a(self.phrases, d.debut)
            phrase_txt = phrase.texte if phrase else ""
            if RE_FUTUR.search(avant) or RE_FUTUR.search(apres[:20]):
                continue
            if RE_DER.search(phrase_txt) and not RE_RDV_AVANT.search(avant):
                continue  # c'est la date de remise du DER
            if RE_PAS_RDV.search(avant[-30:]) or RE_ANCIENNE_DATE.search(avant):
                continue
            score = 0
            if RE_RDV_AVANT.search(avant) or RE_DATE_SEULE.match(avant):
                score = 2
            elif RE_RDV_APRES.match(apres):
                score = 2
            candidats.append((score, d))
        return candidats

    def date_rdv_trouvee(self) -> tuple[DateTrouvee | None, str]:
        if self._rdv is None:
            candidats = self._rdv_candidats()
            forts = [c for c in candidats if c[0] == 2]
            if forts:
                d = forts[0][1]
                distinctes = {c[1].valeur for c in forts}
                confiance = SUR if (d.annee_ecrite and not d.relative and len(distinctes) == 1) else A_VERIFIER
                self._rdv = (d, confiance)
            elif candidats:
                self._rdv = (candidats[0][1], A_VERIFIER)
            else:
                self._rdv = (None, "")
        return self._rdv

    def date_rdv(self) -> Champ:
        d, confiance = self.date_rdv_trouvee()
        if not d:
            return Champ()
        return Champ.trouve(formater(d.valeur), confiance, self.source(d.debut))

    def _rdv_certain(self) -> DateTrouvee | None:
        """Date du rendez-vous seulement s'il n'y a aucun doute (pas de décalage, une seule date forte)."""
        rdv, _ = self.date_rdv_trouvee()
        if not rdv or RE_DECALAGE.search(self.texte):
            return None
        forts = {d.valeur for score, d in self._rdv_candidats() if score == 2}
        return rdv if len(forts) <= 1 else None

    # ----- Date de remise du DER -----
    def date_remise(self) -> Champ:
        """Mieux vaut vide que faux : au moindre doute, la case reste à compléter."""
        der_cite = False
        for phrase in self.phrases:
            if not RE_DER.search(phrase.texte):
                continue
            der_cite = True
            dates = [d for d in self.dates if phrase.debut <= d.debut < phrase.fin and not d.relative]
            futur = RE_FUTUR.search(phrase.texte)
            if dates:
                d = dates[0]
                sur = d.annee_ecrite and not futur and RE_DER_FAIT.search(phrase.texte)
                return Champ.trouve(formater(d.valeur), SUR if sur else A_VERIFIER, phrase.texte)
            if futur:
                return Champ()  # « DER à envoyer », « sera envoyé » : pas encore remis
            if RE_DER_FAIT.search(phrase.texte) or re.search(r"main propre|jour même|ce jour|lors du|pendant",
                                                               phrase.texte, re.IGNORECASE):
                rdv = self._rdv_certain()
                if rdv:
                    return Champ.trouve(formater(rdv.valeur), A_VERIFIER, phrase.texte)
                return Champ()
        if der_cite:
            return Champ()  # DER cité sans qu'on sache s'il est remis : on ne devine pas
        # Aucune mention du DER : on propose la date du rendez-vous, à vérifier.
        rdv = self._rdv_certain()
        if rdv:
            return Champ.trouve(formater(rdv.valeur), A_VERIFIER, "Proposé : date du rendez-vous")
        return Champ()

    # ----- E-mail -----
    def email(self) -> Champ:
        exclus = {cle(x) for x in re.findall(r"[\w-]+", self.contexte.conseiller) if len(x) > 2}
        trouves = []
        for m in RE_EMAIL.finditer(self.texte):
            adresse = m.group().rstrip(".").lower()
            locale = cle(adresse.split("@")[0])
            if any(x in locale for x in exclus):
                continue
            if adresse not in [t[0] for t in trouves]:
                trouves.append((adresse, m.start()))
        if not trouves:
            return Champ()
        ident = self.identite()
        nom = cle(ident.nom.valeur).replace(" ", "")
        prenom = cle(ident.prenom.valeur).replace(" ", "")
        avec_nom = [t for t in trouves if nom and nom in cle(t[0].split("@")[0]).replace("-", "")]
        if len(trouves) == 1:
            adresse, pos = trouves[0]
            return Champ.trouve(adresse, SUR if avec_nom else A_VERIFIER, self.source(pos))
        complets = [t for t in avec_nom if prenom and prenom.split("-")[0] in cle(t[0])]
        if len(complets) == 1:
            return Champ.trouve(complets[0][0], SUR, self.source(complets[0][1]))
        if len(avec_nom) > 1:
            # « antoine.girard@ » (le fils) : un autre prénom que celui du client est écarté.
            def autre_prenom(adr: str) -> bool:
                return any(len(x) > 2 and x != prenom and x in PRENOMS
                           for x in re.split(r"[._-]+", cle(adr.split("@")[0])))
            avec_nom = [t for t in avec_nom if not autre_prenom(t[0])]
        if len(avec_nom) == 1:
            return Champ.trouve(avec_nom[0][0], A_VERIFIER, self.source(avec_nom[0][1]))
        if avec_nom or len(trouves) > 1:
            return Champ()  # plusieurs adresses possibles : on ne choisit pas
        return Champ.trouve(trouves[0][0], A_VERIFIER, self.source(trouves[0][1]))

    # ----- Adresse -----
    def adresse(self) -> Champ:
        candidats = []
        for m in RE_ADRESSE.finditer(self.texte):
            avant, _ = ligne_autour(self.texte, m.start(), m.end())
            if re.search(r"cabinet|notaire|notari|office|banque|agence|bureau|maître", avant, re.IGNORECASE):
                continue
            rue = " ".join(m.group(1).split()).rstrip(",")
            ville = re.sub(r"[ -](?:sur|sous|en|lès|les)$", "", m.group(3))
            if ville.isupper():  # « PESSAC » -> « Pessac »
                ville = "-".join(x.capitalize() for x in ville.split("-"))
                ville = " ".join(x[:1].upper() + x[1:] for x in ville.split(" "))
            etiquette = bool(RE_ADRESSE_ETIQUETTE.search(avant))
            candidats.append((f"{rue}, {m.group(2)} {ville}", etiquette, m.start()))
        if not candidats:
            return Champ()
        valeur, etiquette, pos = candidats[0]
        sur = etiquette and len({c[0] for c in candidats}) == 1
        return Champ.trouve(valeur, SUR if sur else A_VERIFIER, self.source(pos))


# Catalogue des champs que l'extracteur sait chercher. Un passage du modèle
# dont le champ n'est pas ici reste vide (rouge, « à compléter »).
CATALOGUE = {
    "civilite": lambda a: a.identite().civilite,
    "prenom": lambda a: a.identite().prenom,
    "nom": lambda a: a.identite().nom,
    "date_remise": lambda a: a.date_remise(),
    "adresse": lambda a: a.adresse(),
    "email": lambda a: a.email(),
    "date_rdv": lambda a: a.date_rdv(),
}
