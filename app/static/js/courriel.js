// Remplissage des cases d'un modèle d'e-mail ([civilité], [nom]…). Même règle que app/courriel/gabarit.py.

const CASES_COURRIEL = {
  "civilité": "civilite", civilite: "civilite", "prénom": "prenom", prenom: "prenom", nom: "nom",
  date: "date_rdv", conseiller: "conseiller", lieu: "lieu",
};
const PARTICULES = new Set(["de", "du", "des", "la", "le", "d'", "van", "von", "der", "den"]);

function nomPourCourriel(nom) {
  const mots = String(nom || "").split(/\s+/).filter(Boolean);
  return mots.map((mot, i) => {
    const bas = mot.toLowerCase();
    if ((i > 0 && PARTICULES.has(bas)) || (i === 0 && PARTICULES.has(bas) && mots.length > 1)) return bas;
    return mot.split("-").map((p) => p.charAt(0).toUpperCase() + p.slice(1).toLowerCase()).join("-");
  }).join(" ");
}

function remplirCourriel(texte, valeurs) {
  let r = String(texte || "").replace(/\[([^\]\n]{1,20})\]/g, (tout, nom) => {
    const cle = CASES_COURRIEL[nom.trim().toLowerCase()];
    if (!cle) return tout;
    const v = String(valeurs[cle] || "").trim();
    return cle === "nom" ? nomPourCourriel(v) : v;
  });
  r = r.replace(/[ \t]{2,}/g, " ").replace(/ +([,.])/g, "$1");
  return r;
}

// Découpe un texte rempli en morceaux, pour colorer en vert les valeurs insérées dans l'aperçu.
function morceauxCourriel(texte, valeurs) {
  const morceaux = [];
  let dernier = 0;
  const re = /\[([^\]\n]{1,20})\]/g;
  let m;
  while ((m = re.exec(texte || ""))) {
    if (m.index > dernier) morceaux.push({ texte: texte.slice(dernier, m.index) });
    const cle = CASES_COURRIEL[m[1].trim().toLowerCase()];
    if (cle) {
      const v = String(valeurs[cle] || "").trim();
      morceaux.push({ valeur: cle === "nom" ? nomPourCourriel(v) : v, vide: !v });
    } else {
      morceaux.push({ texte: m[0] });
    }
    dernier = re.lastIndex;
  }
  if (dernier < (texte || "").length) morceaux.push({ texte: texte.slice(dernier) });
  return morceaux;
}
