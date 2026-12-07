// Écrans « Clients » et « Journal » : l'historique local, avec une recherche.

const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];

function dateLisible(iso, avecHeure) {
  const d = new Date(iso);
  if (isNaN(d)) return iso || "";
  const jour = `${d.getDate()} ${MOIS_COURTS[d.getMonth()]} ${d.getFullYear()}`;
  return avecHeure ? `${jour} · ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}` : jour;
}

function contient(objet, texte) {
  const t = texte.trim().toLowerCase();
  return !t || JSON.stringify(objet).toLowerCase().includes(t);
}

document.addEventListener("alpine:init", () => {
  const d = JSON.parse(document.getElementById("donnees").textContent);
  Alpine.data("ecranClients", () => ({
    clients: d.clients || [],
    recherche: "",
    get filtres() { return this.clients.filter((f) => contient(f, this.recherche)); },
  }));
  Alpine.data("ecranJournal", () => ({
    journal: d.journal || [],
    recherche: "",
    get filtres() { return this.journal.filter((e) => contient(e, this.recherche)); },
    detail(e) {
      if (e.type === "der") return [e.client, e.fichier].filter(Boolean).join(" · ");
      if (e.type === "brouillon") return [e.client, e.messagerie && `via ${e.messagerie}`, e.email].filter(Boolean).join(" · ");
      return e.detail || "";
    },
  }));
});
