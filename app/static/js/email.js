// Onglet « E-mail » : modèles du courriel qui accompagne le DER.

const CLIENT_EXEMPLE = {
  civilite: "Monsieur", prenom: "Jean", nom: "DUPONT", date_rdv: "12 novembre 2026",
  conseiller: "Thomas HIGADÈRE", lieu: "Paris",
};

document.addEventListener("alpine:init", () => {
  Alpine.data("ecranEmail", () => {
    const d = JSON.parse(document.getElementById("donnees").textContent);
    const copie = (x) => JSON.parse(JSON.stringify(x));
    return {
      modeles: copie(d.emails.modeles || []),
      parDefaut: d.emails.par_defaut,
      signature: d.emails.signature || "",
      defaut: d.defaut,
      choisi: 0,
      cases: ["[civilité]", "[prénom]", "[nom]", "[date]", "[conseiller]", "[lieu]"],
      dernierChamp: "message",
      message: "",
      erreur: "",

      get modele() { return this.modeles[this.choisi] || this.modeles[0]; },
      get aujourdhui() {
        const n = new Date();
        return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, "0")}-${String(n.getDate()).padStart(2, "0")}`;
      },
      morceaux(t) { return morceauxCourriel(t, CLIENT_EXEMPLE); },

      // Insère la case à l'endroit du curseur, dans l'objet ou le message.
      inserer(c) {
        const champ = this.$refs[this.dernierChamp] || this.$refs.message;
        const cle = this.dernierChamp === "objet" ? "objet" : "message";
        const texte = this.modele[cle] || "";
        const debut = champ.selectionStart ?? texte.length;
        const fin = champ.selectionEnd ?? texte.length;
        this.modele[cle] = texte.slice(0, debut) + c + texte.slice(fin);
        this.$nextTick(() => { champ.focus(); champ.setSelectionRange(debut + c.length, debut + c.length); });
      },
      nouveau() {
        let n = 1;
        while (this.modeles.some((m) => m.id === `perso${n}`)) n++;
        this.modeles.push({
          id: `perso${n}`, nom: "Nouveau modèle", objet: "", joindre_pdf: true, fixe: false,
          message: "Bonjour [civilité] [nom],\n\n\n\nBien cordialement,",
        });
        this.choisi = this.modeles.length - 1;
      },
      supprimer() {
        if (this.modele.fixe) return;
        if (this.parDefaut === this.modele.id) this.parDefaut = this.modeles[0].id;
        this.modeles.splice(this.choisi, 1);
        this.choisi = 0;
        this.message = "Modèle retiré. Cliquez sur « Enregistrer le modèle » pour confirmer.";
      },
      revenir() {
        const origine = (this.defaut.modeles || []).find((m) => m.id === this.modele.id);
        if (!origine) return;
        Object.assign(this.modele, copie(origine));
        this.message = "Texte par défaut rétabli. Cliquez sur « Enregistrer le modèle » pour le garder.";
      },
      async enregistrer() {
        this.erreur = "";
        this.message = "";
        try {
          const rep = await fetch("/api/emails/enregistrer", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ modeles: this.modeles, par_defaut: this.parDefaut, signature: this.signature }),
          });
          const res = await rep.json();
          if (!rep.ok || res.erreur) { this.erreur = res.erreur || "Enregistrement impossible."; return; }
          this.message = "Modèles enregistrés.";
        } catch (e) {
          this.erreur = "L'application ne répond pas. Relancez l'Agent DER, puis réessayez.";
        }
      },
    };
  });
});
