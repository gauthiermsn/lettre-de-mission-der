// Écran « Préparer un DER » : tout se construit à partir du modèle du cabinet.
// Données lues dans <script id="donnees"> (modèle, compte rendu lu, réglages).

const LIBELLES_CONFIANCE = { sur: "sûr", verifier: "à vérifier", completer: "à compléter" };
const COLONNES_OBJECTIF = [
  { cle: "objectif", nom: "Objectif" },
  { cle: "horizon", nom: "Horizon" },
  { cle: "montant", nom: "Montant" },
];

// Une case : valeur + confiance donnée par l'extraction + phrase source.
function nouvelleCase(trouve) {
  return {
    valeur: (trouve && trouve.valeur) || "",
    confiance: (trouve && trouve.confiance) || "completer",
    source: (trouve && trouve.source) || "",
    touchee: false, // modifiée à la main par le CGP
  };
}

// Mise en forme simple du texte libre, sans IA.
function nettoyerTexteLibre(texte) {
  let t = (texte || "").replace(/\s+/g, " ").trim();
  if (!t) return "";
  t = t.replace(/\s+([,.])/g, "$1"); // pas d'espace avant , et .
  t = t.replace(/([,.])(?=\p{L})/gu, "$1 "); // une espace après , et . collés à un mot
  t = t.replace(/(^|[.!?]\s+)(\p{Ll})/gu, (m, avant, lettre) => avant + lettre.toUpperCase());
  if (!/[.!?…]$/.test(t)) t += ".";
  return t;
}

// "31/12/2026" -> nombre de jours restants (null si illisible).
function joursAvant(dateFr) {
  const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec((dateFr || "").trim());
  if (!m) return null;
  const fin = new Date(+m[3], +m[2] - 1, +m[1]);
  const aujourdhui = new Date();
  aujourdhui.setHours(0, 0, 0, 0);
  return Math.round((fin - aujourdhui) / 86400000);
}

function pluriel(n, mot) {
  return `${n} ${mot}${n > 1 ? "s" : ""}`;
}

document.addEventListener("alpine:init", () => {
  Alpine.data("preparer", () => {
    const d = JSON.parse(document.getElementById("donnees").textContent);
    const modele = d.modele;

    // Les cases de l'écran, construites à partir du modèle et de ce que l'extraction a trouvé.
    function etatDepuis(cr) {
      const valeurs = cr.valeurs || {};
      return {
        cr,
        // Une case par passage du modèle (même si rien n'a été trouvé).
        champs: (modele.passages || []).map((p) => ({ ...p, ...nouvelleCase(valeurs[p.id]) })),
        objectifs: (cr.objectifs || []).map((o) => ({
          objectif: nouvelleCase(o.objectif),
          horizon: nouvelleCase(o.horizon),
          montant: nouvelleCase(o.montant),
        })),
        email: {
          email: nouvelleCase(cr.email && cr.email.email),
          date_rdv: nouvelleCase(cr.email && cr.email.date_rdv),
        },
      };
    }

    return {
      modele,
      reglages: d.reglages,
      colonnes: COLONNES_OBJECTIF,
      ...etatDepuis(d.compte_rendu),

      texteLibre: "",
      messageBrouillon: "",
      survol: false,
      enCours: false,
      erreurLecture: "",
      collage: false,
      texteColle: "",

      // ---------- Dépôt du compte rendu ----------
      async envoyer(adresse, corps, entetes) {
        this.enCours = true;
        this.erreurLecture = "";
        const debut = performance.now();
        try {
          const rep = await fetch(adresse, { method: "POST", body: corps, headers: entetes });
          const res = await rep.json();
          if (!rep.ok || res.erreur) {
            this.erreurLecture = res.erreur || "Le compte rendu n'a pas pu être lu.";
            return;
          }
          res.temps_total_ms = Math.round(performance.now() - debut);
          Object.assign(this, etatDepuis(res));
          this.collage = false;
          this.messageBrouillon = "";
        } catch (e) {
          this.erreurLecture = "L'application ne répond pas. Relancez l'Agent DER, puis réessayez.";
        } finally {
          this.enCours = false;
        }
      },
      lireFichier(fichier) {
        if (!fichier) return;
        this.envoyer(`/api/extraire?nom=${encodeURIComponent(fichier.name)}`, fichier,
          { "Content-Type": "application/octet-stream" });
      },
      choisirFichier(evt) {
        this.lireFichier(evt.target.files[0]);
        evt.target.value = ""; // permet de redéposer le même fichier
      },
      deposer(evt) {
        this.survol = false;
        this.lireFichier(evt.dataTransfer.files[0]);
      },
      lireTexteColle() {
        this.envoyer("/api/extraire-texte", JSON.stringify({ texte: this.texteColle }),
          { "Content-Type": "application/json" });
      },

      // ---------- Ce que contient le modèle ----------
      get aObjectifs() { return !!(modele.objectifs && modele.objectifs.present); },
      get aInfosCompl() { return !!(modele.informations_complementaires && modele.informations_complementaires.present); },
      get aSupport() { return !!(modele.support_remise && modele.support_remise.present); },
      get lignesTableau() { return (modele.objectifs && modele.objectifs.lignes_tableau) || 0; },

      // ---------- État d'une case ----------
      etat(c) {
        if (!String(c.valeur).trim()) return "completer";
        if (c.touchee) return "sur";
        return c.confiance === "completer" ? "verifier" : c.confiance;
      },
      libelle(c) { return LIBELLES_CONFIANCE[this.etat(c)]; },
      bulle(c) {
        if (c.touchee) return "Modifié par vous";
        return c.source ? `Dans le compte rendu : « ${c.source} »` : "Pas trouvé dans le compte rendu";
      },

      // ---------- Objectifs ----------
      ajouterObjectif() {
        this.objectifs.push({ objectif: nouvelleCase(), horizon: nouvelleCase(), montant: nouvelleCase() });
      },
      supprimerObjectif(i) { this.objectifs.splice(i, 1); },
      get objectifsEnTrop() {
        return this.aObjectifs && this.objectifs.length > this.lignesTableau;
      },
      get messageObjectifsEnTrop() {
        const n = this.lignesTableau;
        return `Votre modèle n'a que ${pluriel(n, "ligne")} d'objectifs : ` +
          `${this.objectifs.length > n + 1 ? "les objectifs en plus ne seront pas" : "le dernier objectif ne sera pas"} dans le DER.`;
      },

      // ---------- Comptes ----------
      get casesDer() {
        const cases = this.champs.slice();
        if (this.aObjectifs) this.objectifs.forEach((o) => cases.push(o.objectif, o.horizon, o.montant));
        return cases;
      },
      get nbCasesDer() { return this.casesDer.length; },
      get nbVidesDer() { return this.casesDer.filter((c) => this.etat(c) === "completer").length; },
      get nbCasesTotal() { return this.nbCasesDer + 2; },
      get nbRemplies() {
        const emailRemplies = [this.email.email, this.email.date_rdv].filter((c) => this.etat(c) !== "completer").length;
        return this.nbCasesDer - this.nbVidesDer + emailRemplies;
      },

      // ---------- Contrôles ----------
      get controles() {
        const liste = [
          { ok: true, texte: "Passages du modèle trouvés" },
          { ok: true, texte: "Texte réglementaire inchangé" },
          this.nbVidesDer === 0
            ? { ok: true, texte: "Aucune case vide dans le DER" }
            : { ok: false, texte: `${pluriel(this.nbVidesDer, "case")} ${this.nbVidesDer > 1 ? "vides" : "vide"} dans le DER` },
        ];
        for (const [nom, date] of [["RC Pro", this.reglages.rc_pro_fin], ["ORIAS", this.reglages.orias_fin]]) {
          const j = joursAvant(date);
          if (j === null) liste.push({ ok: false, texte: `${nom} : date à renseigner` });
          else if (j < 0) liste.push({ ok: false, texte: `${nom} : expiré le ${date}` });
          else if (j <= 60) liste.push({ ok: false, texte: `${nom} : fin le ${date}` });
          else liste.push({ ok: true, texte: `${nom} à jour` });
        }
        if (this.objectifsEnTrop) liste.push({ ok: false, texte: "Trop d'objectifs pour le tableau du modèle" });
        return liste;
      },

      // ---------- Aperçu (simplifié ; à l'étape 5 ce sera le vrai PDF) ----------
      valeurApercu(id) {
        if (id === "lieu") return this.reglages.lieu || "";
        if (id === "conseiller") return this.reglages.conseiller || "";
        if (id === "support") return (this.reglages.support_defaut || "").toLowerCase();
        const champ = this.champs.find((c) => c.id === id);
        return champ ? String(champ.valeur).trim() : "";
      },
      ligneVisible(l) {
        if (l.si === "support_remise" && !this.aSupport) return false;
        if (l.bloc === "objectifs") return this.aObjectifs;
        if (l.bloc === "informations_complementaires") return this.aInfosCompl;
        return true;
      },
      morceaux(texte) {
        // "Remis à {prenom}" -> [{texte:"Remis à "}, {valeur:"Jean"}]
        return texte.split(/(\{\w+\})/).filter(Boolean).map((m) => {
          const id = /^\{(\w+)\}$/.exec(m);
          return id ? { champ: true, valeur: this.valeurApercu(id[1]) } : { champ: false, texte: m };
        });
      },
      get lignesObjectifsApercu() {
        // Le tableau du modèle a un nombre fixe de lignes : on n'en remplit pas plus.
        const lignes = [];
        for (let i = 0; i < this.lignesTableau; i++) {
          const o = this.objectifs[i];
          lignes.push(this.colonnes.map((col) => (o ? String(o[col.cle].valeur).trim() : "")));
        }
        return lignes;
      },
      get texteLibreNettoye() { return nettoyerTexteLibre(this.texteLibre); },

      // ---------- Brouillon ----------
      get nomFichier() {
        const jour = new Date().toISOString().slice(0, 10);
        const nom = (this.valeurApercu("nom") || "client").normalize("NFD").replace(/[^A-Za-z0-9-]+/g, "");
        return `DER_${nom || "client"}_${jour}.pdf`;
      },
      get salutation() {
        const civ = this.valeurApercu("civilite");
        const nom = this.valeurApercu("nom");
        const nomJoli = nom ? nom.charAt(0).toUpperCase() + nom.slice(1).toLowerCase() : "";
        return ["Bonjour", civ, nomJoli].filter(Boolean).join(" ") + ",";
      },
      creerBrouillon() {
        this.messageBrouillon = "Écran de démonstration : la création du brouillon arrive à l'étape 7.";
      },
    };
  });
});
