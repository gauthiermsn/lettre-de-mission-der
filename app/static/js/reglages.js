// Écran « Connexion et réglages » : la messagerie (et, à l'étape 8, les infos du cabinet).

document.addEventListener("alpine:init", () => {
  Alpine.data("reglages", () => {
    const d = JSON.parse(document.getElementById("donnees").textContent);
    return {
      m: d.messagerie,
      cab: {
        lieu: d.reglages.lieu || "", conseiller: d.reglages.conseiller || "",
        rc_pro_fin: d.reglages.rc_pro_fin || "", orias_fin: d.reglages.orias_fin || "",
        support_defaut: d.reglages.support_defaut || "Électronique",
      },
      messageCabinet: "",
      erreurCabinet: "",

      dateValide(t) { return joursAvant(t) !== null; },
      get alertes() { return controlesCabinet(this.cab); },
      async enregistrerCabinet() {
        this.messageCabinet = "";
        this.erreurCabinet = "";
        try {
          const rep = await fetch("/api/reglages", { method: "POST", body: JSON.stringify(this.cab), headers: { "Content-Type": "application/json" } });
          const res = await rep.json();
          if (!rep.ok || res.erreur) { this.erreurCabinet = res.erreur || "Enregistrement impossible."; return; }
          this.cab = { ...this.cab, ...res };
          this.messageCabinet = "Réglages enregistrés.";
        } catch (e) {
          this.erreurCabinet = "L'application ne répond pas. Relancez l'Agent DER, puis réessayez.";
        }
      },
      adresse: d.messagerie.gmail_adresse || "",
      motDePasse: "",
      enCours: false,
      erreur: "",
      message: "",

      async appeler(adresse, corps) {
        this.erreur = "";
        this.message = "";
        this.enCours = true;
        try {
          const rep = await fetch(adresse, { method: "POST", body: JSON.stringify(corps || {}), headers: { "Content-Type": "application/json" } });
          const res = await rep.json();
          if (!rep.ok || res.erreur) { this.erreur = res.erreur || "L'opération a échoué."; return false; }
          this.m = res;
          return true;
        } catch (e) {
          this.erreur = "L'application ne répond pas. Relancez l'Agent DER, puis réessayez.";
          return false;
        } finally {
          this.enCours = false;
        }
      },
      async choisir(messagerie) {
        if (await this.appeler("/api/messagerie/choisir", { messagerie })) this.message = "Messagerie enregistrée.";
      },
      async connecterGmail() {
        const ok = await this.appeler("/api/messagerie/gmail", { adresse: this.adresse, mot_de_passe: this.motDePasse });
        this.motDePasse = ""; // jamais gardé à l'écran
        if (ok) this.message = "Gmail connecté : les brouillons iront dans votre Gmail.";
      },
      async deconnecter() {
        if (await this.appeler("/api/messagerie/gmail/deconnecter")) this.message = "Gmail déconnecté : mot de passe retiré du coffre Windows.";
      },
    };
  });
});
