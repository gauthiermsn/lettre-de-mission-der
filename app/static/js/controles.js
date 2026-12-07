// Contrôles communs (écran Préparer et réglages) : échéances RC Pro / ORIAS, infos du cabinet.

// "31/12/2026" -> nombre de jours restants (null si illisible).
function joursAvant(dateFr) {
  const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec((dateFr || "").trim());
  if (!m) return null;
  const fin = new Date(+m[3], +m[2] - 1, +m[1]);
  if (fin.getMonth() !== +m[2] - 1 || fin.getDate() !== +m[1]) return null; // 31/02 n'existe pas
  const aujourdhui = new Date();
  aujourdhui.setHours(0, 0, 0, 0);
  return Math.round((fin - aujourdhui) / 86400000);
}

const ALERTE_JOURS = 60; // prévenir deux mois avant l'échéance

function controlesCabinet(r) {
  const liste = [];
  for (const [nom, date] of [["RC Pro", r.rc_pro_fin], ["ORIAS", r.orias_fin]]) {
    const j = joursAvant(date);
    if (j === null) liste.push({ ok: false, texte: `${nom} : date à renseigner (JJ/MM/AAAA)` });
    else if (j < 0) liste.push({ ok: false, texte: `${nom} : expiré le ${date}` });
    else if (j <= ALERTE_JOURS) liste.push({ ok: false, texte: `${nom} : fin le ${date}, pensez à renouveler` });
    else liste.push({ ok: true, texte: `${nom} à jour` });
  }
  if (!String(r.lieu || "").trim()) liste.push({ ok: false, texte: "Lieu à renseigner dans les réglages" });
  if (!String(r.conseiller || "").trim()) liste.push({ ok: false, texte: "Conseiller à renseigner dans les réglages" });
  return liste;
}
