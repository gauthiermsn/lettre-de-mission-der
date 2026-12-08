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

// "12 novembre 2026", "1er décembre 2026" ou "12/11/2026" : date lisible ?
const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
function dateLisible(t) {
  const s = String(t || "").trim().toLowerCase();
  const m = /^(\d{1,2})(?:er)? ([a-zéû]+) (\d{4})$/.exec(s);
  if (m) return MOIS.includes(m[2]) && +m[1] >= 1 && +m[1] <= 31;
  return /^\d{1,2}\/\d{1,2}\/\d{4}$/.test(s);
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
      // Une case par passage du modèle (même si rien n'a été trouvé).
      const champs = (modele.passages || []).map((p) => ({ ...p, ...nouvelleCase(valeurs[p.id]) }));
      // Si le DER contient déjà l'e-mail ou la date du rendez-vous : une seule case, partagée avec l'e-mail.
      const duDer = (id) => champs.find((c) => c.id === id);
      return {
        cr,
        champs,
        objectifs: (cr.objectifs || []).map((o) => ({
          objectif: nouvelleCase(o.objectif),
          horizon: nouvelleCase(o.horizon),
          montant: nouvelleCase(o.montant),
        })),
        email: {
          email: duDer("email") || nouvelleCase(cr.email && cr.email.email),
          date_rdv: duDer("date_rdv") || nouvelleCase(cr.email && cr.email.date_rdv),
        },
      };
    }

    return {
      modele,
      reglages: d.reglages,
      emails: d.emails || { modeles: [], signature: "" },
      messagerie: d.messagerie || {},
      brouillonEnCours: false,
      erreurBrouillon: "",
      repliMailto: "",
      modeleMail: (d.emails && d.emails.par_defaut) || "",
      colonnes: COLONNES_OBJECTIF,
      ...etatDepuis(d.compte_rendu),

      texteLibre: "",
      messageBrouillon: "",
      survol: false,
      enCours: false,
      apercuPages: [],
      apercuInfos: null,
      apercuEnCours: false,
      erreurApercu: "",
      messagePdf: "",
      dernierPdf: null,
      _minuteur: null,

      init() {
        // L'aperçu se met à jour tout seul, un instant après chaque modification.
        this.$watch(() => JSON.stringify(this.donneesDer()), () => this.planifierApercu());
        this.planifierApercu(0);
      },

      // ---------- Le vrai DER (PDF) ----------
      donneesDer() {
        const valeurs = {};
        this.champs.forEach((c) => { valeurs[c.id] = String(c.valeur || "").trim(); });
        return {
          valeurs,
          objectifs: this.aObjectifs ? this.objectifs.map((o) => ({
            objectif: o.objectif.valeur, horizon: o.horizon.valeur, montant: o.montant.valeur,
          })) : [],
          informations: this.aInfosCompl ? this.texteLibreNettoye : "",
          email: { email: this.email.email.valeur, date_rdv: this.email.date_rdv.valeur },
          support: this.aSupport ? (this.reglages.support_defaut || "") : "",
        };
      },
      planifierApercu(delai = 500) {
        if (!this.modele.pdf) return;
        clearTimeout(this._minuteur);
        this._minuteur = setTimeout(() => this.rafraichirApercu(), delai);
      },
      async rafraichirApercu() {
        this.apercuEnCours = true;
        try {
          const rep = await fetch("/api/der/apercu", { method: "POST", body: JSON.stringify(this.donneesDer()), headers: { "Content-Type": "application/json" } });
          const res = await rep.json();
          if (!rep.ok || res.erreur) { this.erreurApercu = res.erreur || "Aperçu indisponible."; return; }
          this.erreurApercu = "";
          this.apercuPages = res.pages;
          this.apercuInfos = res;
        } catch (e) {
          this.erreurApercu = "Aperçu indisponible : l'application ne répond pas.";
        } finally {
          this.apercuEnCours = false;
        }
      },
      async creerPdf() {
        const rep = await fetch("/api/der/creer", { method: "POST", body: JSON.stringify(this.donneesDer()), headers: { "Content-Type": "application/json" } });
        const res = await rep.json();
        if (!rep.ok || res.erreur) throw new Error(res.erreur || "Le DER n'a pas pu être créé.");
        this.dernierPdf = res;
        this.apercuInfos = { ...(this.apercuInfos || {}), ...res, pages: undefined };
        return res;
      },
      async ouvrirPdf() {
        const fenetre = window.open("", "_blank"); // ouverte tout de suite, sinon le navigateur la bloque
        try {
          const res = await this.creerPdf();
          this.messagePdf = `DER créé : ${res.fichier} (dossier « DER créés »).`;
          if (fenetre) fenetre.location = `/api/der/fichier?nom=${encodeURIComponent(res.fichier)}`;
        } catch (e) {
          if (fenetre) fenetre.close();
          this.messagePdf = e.message;
        }
      },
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
          this.dernierPdf = null;
          this.messagePdf = "";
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
        const emailRemplies = [this.email.email, this.email.date_rdv].filter((c) => !this.dansDer(c) && this.etat(c) !== "completer").length;
        return this.nbCasesDer - this.nbVidesDer + emailRemplies;
      },

      dansDer(c) { return this.champs.includes(c); },
      // Données d'un ancien client encore présentes dans le DER créé (contrôle rouge très visible)
      get restesAnciens() { return (this.apercuInfos && this.apercuInfos.restes_anciens) || []; },

      // ---------- Contrôles ----------
      get controles() {
        const a = this.apercuInfos;
        const liste = [
          !this.modele.pdf
            ? { ok: false, texte: "Aucun DER vierge : voir « Mon modèle »" }
            : (this.modele.zones || []).length
              ? { ok: true, texte: "Passages du modèle trouvés" }
              : { ok: false, texte: "Aucun passage repéré dans le modèle" },
          !a ? { ok: true, texte: "Texte réglementaire : vérification…" }
            : a.reste_identique ? { ok: true, texte: "Texte réglementaire inchangé" }
              : { ok: false, texte: `Texte du modèle modifié (page ${a.pages_differentes.join(", ")})` },
          this.nbVidesDer === 0
            ? { ok: true, texte: "Aucune case vide dans le DER" }
            : { ok: false, texte: `${pluriel(this.nbVidesDer, "case")} ${this.nbVidesDer > 1 ? "vides" : "vide"} dans le DER` },
        ];
        liste.push(...controlesCabinet(this.reglages));
        const mail = String(this.email.email.valeur || "").trim();
        if (mail && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(mail)) liste.push({ ok: false, texte: "E-mail du client mal écrit" });
        const remise = this.champs.find((c) => c.id === "date_remise");
        if (remise && String(remise.valeur).trim() && !dateLisible(remise.valeur)) {
          liste.push({ ok: false, texte: "Date de remise à vérifier (ex. 12 novembre 2026)" });
        }
        if (!this.messagerie.messagerie) liste.push({ ok: false, texte: "Messagerie à choisir dans les réglages" });
        if (this.objectifsEnTrop) liste.push({ ok: false, texte: "Trop d'objectifs pour le tableau du modèle" });
        const avertPolice = ((a && a.avertissements) || []).some((t) => /^Police du modèle remplacée/.test(t));
        if (a && a.polices_exactes === false && !avertPolice) liste.push({ ok: false, texte: "Police du modèle remplacée" });
        ((a && a.avertissements) || []).forEach((t) => {
          if (!/n'a que \d+ lignes/.test(t)) liste.push({ ok: false, texte: t });
        });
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
        const n = new Date();
        const jour = `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, "0")}-${String(n.getDate()).padStart(2, "0")}`;
        if (this.dernierPdf) return this.dernierPdf.fichier;
        const nom = (this.valeurApercu("nom") || "client").normalize("NFD").replace(/[^A-Za-z0-9-]+/g, "");
        return `DER_${(nom || "client").toUpperCase()}_${jour}.pdf`;
      },
      // ---------- Le courriel ----------
      get mailModele() {
        return this.emails.modeles.find((m) => m.id === this.modeleMail) || this.emails.modeles[0] || { objet: "", message: "" };
      },
      get valeursMail() {
        return {
          civilite: this.valeurApercu("civilite"), prenom: this.valeurApercu("prenom"), nom: this.valeurApercu("nom"),
          date_rdv: String(this.email.date_rdv.valeur || "").trim(), conseiller: this.reglages.conseiller || "",
          lieu: this.reglages.lieu || "",
        };
      },
      get mailObjet() { return remplirCourriel(this.mailModele.objet, this.valeursMail); },
      get mailCorps() {
        const corps = remplirCourriel(this.mailModele.message, this.valeursMail).trimEnd();
        // Avec Outlook, c'est la signature d'Outlook qui est ajoutée.
        const sig = this.messagerie.messagerie === "outlook" ? "" : (this.emails.signature || "").trim();
        return sig ? `${corps}

${sig}` : corps;
      },
      get salutation() {
        const civ = this.valeurApercu("civilite");
        const nom = this.valeurApercu("nom");
        const nomJoli = nom ? nom.charAt(0).toUpperCase() + nom.slice(1).toLowerCase() : "";
        return ["Bonjour", civ, nomJoli].filter(Boolean).join(" ") + ",";
      },
      get pastilleMessagerie() {
        const m = this.messagerie || {};
        if (m.messagerie === "outlook") return "Outlook · brouillons";
        if (m.messagerie === "gmail") return m.gmail_connecte ? "Gmail connecté · brouillons" : "Gmail à reconnecter";
        if (m.messagerie === "autre") return "Autre messagerie · mail prérempli";
        return "Messagerie : à choisir";
      },
      async creerBrouillon() {
        this.brouillonEnCours = true;
        this.messageBrouillon = "";
        this.erreurBrouillon = "";
        this.repliMailto = "";
        try {
          const rep = await fetch("/api/brouillon", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ der: this.donneesDer(), modele_mail: this.mailModele.id }),
          });
          const res = await rep.json();
          if (!rep.ok || res.erreur) {
            this.erreurBrouillon = res.erreur || "Le brouillon n'a pas pu être créé.";
            if (res.repli) this.repliMailto = res.repli.mailto;
            return;
          }
          if (res.fichier) this.dernierPdf = { ...(this.dernierPdf || {}), fichier: res.fichier };
          this.messageBrouillon = res.message + (res.fichier ? ` PDF : ${res.fichier}.` : "");
          if (res.mailto) window.location.href = res.mailto; // ouvre la messagerie par défaut
        } catch (e) {
          this.erreurBrouillon = "L'application ne répond pas. Relancez l'Agent DER, puis réessayez.";
        } finally {
          this.brouillonEnCours = false;
        }
      },
    };
  });
});
