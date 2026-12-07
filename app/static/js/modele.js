// Écran « Mon modèle » : déposer le DER vierge, vérifier les passages repérés, enregistrer.

document.addEventListener("alpine:init", () => {
  Alpine.data("monModele", () => {
    const d = JSON.parse(document.getElementById("donnees").textContent);
    return {
      modele: d.modele,
      source: d.source,
      devient: d.devient,
      page: 0,
      survol: false,
      survolee: "",
      enCours: false,
      erreur: "",
      message: "",
      nonEnregistre: false,
      modifie: false,
      ajout: false,
      ajoutTexte: "",
      ajoutDevient: "{civilite} {prenom} {nom}",
      version: Date.now(), // force le rechargement de l'image après un dépôt

      get imagePage() {
        const enCours = this.modele.pdf === "modele_en_cours.pdf" ? 1 : 0;
        return `/api/modele/page?n=${this.page}&en_cours=${enCours}&dpi=80&v=${this.version}`;
      },
      // Repères jaunes, en % de la page (l'image s'adapte à la largeur de l'écran)
      get reperesPage() {
        const t = (this.modele.tailles_pages || [])[this.page];
        if (!t) return [];
        const [w, h] = t;
        const rep = (cle, r, titre, inconnu) => ({
          cle, titre, inconnu,
          style: `left:${(r[0] / w) * 100}%;top:${(r[1] / h) * 100}%;width:${((r[2] - r[0]) / w) * 100}%;height:${((r[3] - r[1]) / h) * 100}%`,
        });
        const liste = (this.modele.zones || []).filter((z) => z.page === this.page)
          .map((z) => rep(z.id, z.rect, this.nomGabarit(z.texte), /\{autre_/.test(z.texte)));
        const o = this.modele.objectifs || {};
        if (o.present && o.page === this.page) {
          const c = o.colonnes;
          liste.push(rep("objectifs", [c.objectif[0], o.lignes[0][0], c.montant[1], o.lignes[o.lignes.length - 1][1]], "Vos objectifs"));
        }
        const inf = this.modele.informations_complementaires || {};
        if (inf.present && inf.page === this.page) {
          (inf.lignes || []).forEach((l, k) => liste.push(rep(`infos${k}`, l.rect, "Informations complémentaires")));
          if (inf.zone) liste.push(rep("infos", inf.zone, "Informations complémentaires"));
        }
        const s = this.modele.support_remise || {};
        Object.entries(s.cases || {}).forEach(([nom, c]) => {
          if (c.page === this.page) liste.push(rep(`support-${nom}`, c.rect, `Support : ${nom}`));
        });
        return liste;
      },
      nomGabarit(g) {
        const trouve = this.devient.find((x) => x[0] === g);
        if (trouve) return trouve[1];
        const libre = /^\{(autre_\d+)\}$/.exec(g || "");
        if (libre) return `Autre : ${(this.modele.libres || {})[libre[1]] || "à remplir à la main"}`;
        return g;
      },
      optionsPour(z) {
        const liste = this.devient.slice();
        if (!liste.some((x) => x[0] === z.texte)) liste.push([z.texte, this.nomGabarit(z.texte)]);
        return liste;
      },

      async envoyer(adresse, corps, type) {
        this.enCours = true;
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
          this.enCours = false;
        }
      },
      async lire(fichier) {
        if (!fichier) return;
        const res = await this.envoyer(`/api/modele/analyser?nom=${encodeURIComponent(fichier.name)}`, fichier, "application/octet-stream");
        if (!res) return;
        this.modele = res;
        this.page = 0;
        this.version = Date.now();
        this.nonEnregistre = true;
        this.message = `${res.zones.length} passage(s) repéré(s). Vérifiez-les, puis cliquez sur « Enregistrer le modèle ».`;
      },
      choisir(evt) { this.lire(evt.target.files[0]); evt.target.value = ""; },
      deposer(evt) { this.survol = false; this.lire(evt.dataTransfer.files[0]); },
      retirer(i) { this.modele.zones.splice(i, 1); this.modifie = true; },

      async ajouter() {
        const res = await this.envoyer("/api/modele/chercher", JSON.stringify({ texte: this.ajoutTexte, modele: this.modele }), "application/json");
        if (!res) return;
        let gabarit = this.ajoutDevient;
        if (gabarit === "autre") {
          this.modele.libres = this.modele.libres || {};
          let n = 1;
          while (this.modele.libres[`autre_${n}`]) n++;
          this.modele.libres[`autre_${n}`] = this.ajoutTexte.slice(0, 40);
          gabarit = `{autre_${n}}`;
        }
        let n = this.modele.zones.length;
        res.zones.forEach((z) => {
          n += 1;
          this.modele.zones.push({ ...z, id: `m${Date.now()}_${n}`, texte: gabarit, libelle: "", original: this.ajoutTexte });
        });
        this.page = res.zones[0].page;
        this.modifie = true;
        this.ajout = false;
        this.ajoutTexte = "";
        this.message = `Passage trouvé ${res.zones.length} fois.`;
      },
      async enregistrer() {
        const res = await this.envoyer("/api/modele/enregistrer", JSON.stringify(this.modele), "application/json");
        if (!res) return;
        this.modele = res;
        this.source = "cabinet";
        this.nonEnregistre = false;
        this.modifie = false;
        this.version = Date.now();
        this.message = "Modèle enregistré. L'écran « Préparer un DER » l'utilise dès maintenant.";
      },
    };
  });
});
