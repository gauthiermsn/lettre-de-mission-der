// Écran « Mon modèle » : 2 DER remplis (ou un DER vierge), les cases qui changent, enregistrer.

const SOURCES = {
  "compte rendu": "rempli depuis le compte rendu",
  "réglages": "rempli depuis vos réglages",
  "écran Préparer": "choisi sur l'écran Préparer",
  "à la main": "à remplir à la main",
};

document.addEventListener("alpine:init", () => {
  Alpine.data("monModele", () => {
    const d = JSON.parse(document.getElementById("donnees").textContent);
    return {
      modele: d.modele,
      source: d.source,
      types: d.types,
      deposes: d.modele.deposes || {},
      page: 0,
      survol: "",
      survolee: "",
      enCours: "",
      erreur: "",
      message: "",
      nonEnregistre: false,
      modifie: false,
      retraitAncien: false,
      ajout: false,
      ajoutTexte: "",
      choix: null,        // passage cliqué ou entouré, en attente d'ajout
      trace: "",          // rectangle en cours de tracé (style CSS)
      depart: null,
      version: Date.now(), // force le rechargement des images après un dépôt

      get comparaison() { return this.modele.mode === "comparaison"; },
      get deuxApercus() { return !!this.modele.pdf_autre && (this.modele.tailles_pages_autre || []).length > 0; },
      get etat() {
        if (this.nonEnregistre) return "à vérifier, puis enregistrer";
        if (this.source === "exemple") return "exemple fictif : déposez vos DER";
        return this.comparaison ? "modèle enregistré (2 DER)" : "modèle enregistré";
      },
      get pagesAvecCases() {
        return [...new Set((this.modele.zones || []).map((z) => z.page))];
      },
      image(pdf) {
        return pdf ? `/api/modele/page?pdf=${encodeURIComponent(pdf)}&n=${this.page}&dpi=80&v=${this.version}` : "";
      },
      styleRect(r, tailles) {
        const t = (tailles || [])[this.page];
        if (!t) return "";
        const [w, h] = t;
        return `left:${(r[0] / w) * 100}%;top:${(r[1] / h) * 100}%;width:${((r[2] - r[0]) / w) * 100}%;height:${((r[3] - r[1]) / h) * 100}%`;
      },
      nomCase(id) {
        const c = (this.modele.cases || []).find((x) => x.id === id);
        return c ? c.nom : "";
      },
      // Surlignages, en % de la page (l'image s'adapte à la largeur de l'écran)
      reperes(autre) {
        const liste = [];
        const tailles = autre ? this.modele.tailles_pages_autre : this.modele.tailles_pages;
        if (!autre) {
          (this.modele.zones || []).filter((z) => z.page === this.page).forEach((z) => {
            const c = (this.modele.cases || []).find((x) => x.id === z.case) || {};
            liste.push({ cle: z.id, case: z.case, titre: c.nom, inconnu: c.type === "autre", style: this.styleRect(z.rect, tailles) });
          });
          const o = this.modele.objectifs || {};
          if (o.present && o.page === this.page && o.lignes && o.lignes.length) {
            const c = o.colonnes;
            liste.push({ cle: "objectifs", case: "objectifs", titre: "Vos objectifs",
              style: this.styleRect([c.objectif[0], o.lignes[0][0], c.montant[1], o.lignes[o.lignes.length - 1][1]], tailles) });
          }
        } else {
          (this.modele.cases || []).forEach((c) => (c.reperes_autre || []).forEach((r, k) => {
            if (r.page === this.page) liste.push({ cle: `${c.id}-${k}`, case: c.id, titre: c.nom, inconnu: c.type === "autre", style: this.styleRect(r.rect, tailles) });
          }));
        }
        return liste;
      },
      detailCase(c) {
        const pages = (c.pages || []).length ? `page${c.pages.length > 1 ? "s" : ""} ${c.pages.join(" et ")}` : "";
        const n = (c.zones || []).length;
        const endroits = n > 1 ? `${n} endroits` : "";
        const type = this.types.find((t) => t[0] === c.type);
        return [pages, endroits, type ? SOURCES[type[2]] : ""].filter(Boolean).join(" · ");
      },
      allerA(c) {
        if ((c.pages || []).length && !c.pages.includes(this.page + 1)) this.page = c.pages[0] - 1;
      },

      // ---------- envoi au serveur ----------
      async envoyer(adresse, corps, type, quoi) {
        this.enCours = quoi || "1";
        this.erreur = "";
        this.message = "";
        try {
          const rep = await fetch(adresse, { method: "POST", body: corps, headers: { "Content-Type": type } });
          const res = await rep.json();
          if (!rep.ok || res.erreur) {
            this.erreur = res.erreur || "L'opération a échoué.";
            return null;
          }
          return res;
        } catch (e) {
          this.erreur = "L'application ne répond pas. Relancez l'Agent DER, puis réessayez.";
          return null;
        } finally {
          this.enCours = "";
        }
      },
      nouveauModele(res, message) {
        this.modele = res;
        this.page = 0;
        this.version = Date.now();
        this.nonEnregistre = true;
        this.modifie = false;
        this.retraitAncien = false;
        this.choix = null;
        this.message = message;
      },
      async lireRempli(fichier, cote) {
        if (!fichier) return;
        const res = await this.envoyer(`/api/modele/deposer?cote=${cote}&nom=${encodeURIComponent(fichier.name)}`, fichier, "application/octet-stream", cote);
        if (!res) return;
        this.deposes = res.deposes || { ...this.deposes, [cote]: fichier.name };
        if (res.attente) {
          this.message = `DER du client ${cote} lu. Déposez maintenant le DER du client ${res.attente}.`;
          return;
        }
        const n = (res.cases || []).length;
        this.nouveauModele(res, `${n} case${n > 1 ? "s" : ""} trouvée${n > 1 ? "s" : ""}. Vérifiez, puis « C'est bon, enregistrer ».`);
      },
      choisir(evt, cote) { this.lireRempli(evt.target.files[0], cote); evt.target.value = ""; },
      deposer(evt, cote) { this.survol = ""; this.lireRempli(evt.dataTransfer.files[0], cote); },
      async choisirVierge(evt) {
        const fichier = evt.target.files[0];
        evt.target.value = "";
        if (!fichier) return;
        const res = await this.envoyer(`/api/modele/analyser?nom=${encodeURIComponent(fichier.name)}`, fichier, "application/octet-stream", "vierge");
        if (!res) return;
        this.deposes = {};
        this.nouveauModele(res, `${(res.cases || []).length} case(s) repérée(s) dans le DER vierge. Vérifiez, puis enregistrez.`);
      },
      async recalculer() {
        const res = await this.envoyer("/api/modele/types", JSON.stringify(this.modele), "application/json");
        if (res) this.modele = res;
      },
      changerType(c, type) {
        const ancien = this.types.find((t) => t[0] === c.type);
        if (!c.nom || (ancien && c.nom === ancien[1])) {
          const t = this.types.find((x) => x[0] === type);
          c.nom = type === "autre" ? `Passage page ${(c.pages || []).join(" et ")}` : t[1];
        }
        c.type = type;
        this.modifie = true;
        this.recalculer();
      },
      retirer(i) {
        const c = this.modele.cases[i];
        this.modele.cases.splice(i, 1);
        this.modele.zones = this.modele.zones.filter((z) => z.case !== c.id);
        if (this.comparaison) this.retraitAncien = true;
        this.modifie = true;
      },

      // ---------- « + Ajouter un passage » : clic ou rectangle dans l'aperçu ----------
      basculerAjout() { this.ajout = !this.ajout; this.choix = null; this.trace = ""; },
      point(evt) {
        const r = this.$refs.base.getBoundingClientRect();
        const [w, h] = this.modele.tailles_pages[this.page];
        return [((evt.clientX - r.left) / r.width) * w, ((evt.clientY - r.top) / r.height) * h];
      },
      debutSelection(evt) {
        if (!this.ajout) return;
        this.depart = this.point(evt);
      },
      suiteSelection(evt) {
        if (!this.ajout || !this.depart) return;
        const [x, y] = this.point(evt);
        const r = [Math.min(x, this.depart[0]), Math.min(y, this.depart[1]), Math.max(x, this.depart[0]), Math.max(y, this.depart[1])];
        this.trace = this.styleRect(r, this.modele.tailles_pages);
      },
      annulerTrace() { this.depart = null; this.trace = ""; },
      async finSelection(evt) {
        if (!this.ajout || !this.depart) return;
        const [x, y] = this.point(evt);
        const r = [Math.min(x, this.depart[0]), Math.min(y, this.depart[1]), Math.max(x, this.depart[0]), Math.max(y, this.depart[1])];
        this.annulerTrace();
        const res = await this.envoyer("/api/modele/zone", JSON.stringify({ pdf: this.modele.pdf, page: this.page, rect: r, effacer: this.comparaison }), "application/json");
        if (res) this.choix = { zone: res.zone, type: "autre", nom: `Passage page ${res.zone.page + 1}` };
      },
      async chercherTexte() {
        const res = await this.envoyer("/api/modele/chercher", JSON.stringify({ texte: this.ajoutTexte, pdf: this.modele.pdf }), "application/json");
        if (!res) return;
        const z = res.zones[0];
        if (this.comparaison) {
          const r = z.rect;
          z.effacer = [r[0] + 0.2, r[1] + 0.4, r[2] - 0.2, r[3] - 0.4];
        }
        z.cadre = "{X}";
        this.page = z.page;
        this.choix = { zone: z, type: "autre", nom: `Passage page ${z.page + 1}`, autres: res.zones.slice(1) };
        this.ajoutTexte = "";
      },
      ajouterChoix() {
        const c = this.choix;
        const id = `c${Date.now()}`;
        const zones = [c.zone, ...(c.autres || [])];
        let premiere = null;
        const nouvelles = [];
        zones.forEach((z, k) => {
          const { _suites, ...propre } = z;
          const zid = `m${Date.now()}_${k}`;
          nouvelles.push({ ...propre, id: zid, case: id, type_origine: "", gabarit_origine: "", cadre: "{X}" });
          (_suites || []).forEach((s, j) => nouvelles.push({ ...s, id: `${zid}_${j}`, case: id, suite_de: zid, original: "" }));
          premiere = premiere || zid;
        });
        this.modele.zones = [...(this.modele.zones || []), ...nouvelles];
        this.modele.cases = [...(this.modele.cases || []), { id, type: c.type, nom: c.nom, champ: "", zones: nouvelles.map((z) => z.id) }];
        this.choix = null;
        this.ajout = false;
        this.modifie = true;
        this.message = "Passage ajouté.";
        this.recalculer();
      },

      async enregistrer() {
        const res = await this.envoyer("/api/modele/enregistrer", JSON.stringify(this.modele), "application/json");
        if (!res) return;
        this.modele = res;
        this.source = "cabinet";
        this.nonEnregistre = false;
        this.modifie = false;
        this.retraitAncien = false;
        this.version = Date.now();
        this.message = "Modèle enregistré. L'écran « Préparer un DER » l'utilise dès maintenant.";
      },
    };
  });
});
