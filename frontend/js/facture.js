const endpoint = `/api${location.pathname.replace(/\/$/, "")}`;
const canal = "BroadcastChannel" in window ? new BroadcastChannel("factuscan") : null;
const formulaire = document.querySelector("#formulaire-facture");
const message = document.querySelector("#etat-facture");
const boutonExtraction = document.querySelector("#relancer-extraction");
const boutonSuppression = document.querySelector("#supprimer-facture");
const champs = { numero: "numéro", fournisseur: "fournisseur", date: "date", montant: "montant total" };
const champsFiscaux = { ice: "ICE", montant_ht: "montant HT", montant_tva: "TVA" };
const libelles = { ...champs, ...champsFiscaux, statut: "statut", nom_fichier: "fichier",
    message_extraction: "message d’extraction" };
const statuts = { en_attente: "En attente", traitee: "Traitée", erreur: "Erreur d’extraction" };

async function appelerApi(chemin, options) {
    const reponse = await fetch(endpoint + chemin, options);
    if (reponse.status === 204) return null;
    const donnees = await reponse.json().catch(() => ({}));
    if (!reponse.ok) {
        if (typeof donnees.detail === "string") throw new Error(donnees.detail);
        if (reponse.status === 422 && Array.isArray(donnees.detail)) {
            const invalides = [...new Set(donnees.detail.map(erreur => libelles[erreur.loc.at(-1)]).filter(Boolean))];
            if (invalides.length) {
                throw new Error(`Vérifie les champs suivants : ${invalides.join(", ")}. Les montants acceptent deux décimales.`);
            }
        }
        throw new Error("L’opération n’a pas pu être effectuée.");
    }
    return donnees;
}

function afficherFacture(facture) {
    document.querySelector("#nom-fichier").textContent = facture.nom_fichier;
    const statut = document.querySelector("#statut-facture");
    statut.textContent = statuts[facture.statut];
    statut.className = `badge ${{ en_attente: "pending", traitee: "success", erreur: "error" }[facture.statut]}`;
    statut.hidden = false;
    const manquants = [];
    for (const [champ, libelle] of Object.entries({ ...champs, ...champsFiscaux })) {
        formulaire.elements[champ].value = facture[champ] ?? "";
        if (facture[champ] == null && champ in champs) {
            manquants.push(libelle);
        }
    }
    const texteManquants = document.querySelector("#champs-manquants");
    texteManquants.hidden = manquants.length === 0;
    texteManquants.textContent = `Champs à renseigner : ${manquants.join(", ")}.`;
    const erreur = document.querySelector("#message-extraction");
    erreur.hidden = !facture.message_extraction;
    erreur.textContent = facture.message_extraction ?? "";
    const confiance = document.querySelector("#confiance-ocr");
    const scores = Object.entries(facture.confiance_ocr ?? {});
    confiance.hidden = scores.length === 0;
    confiance.textContent = `Confiance OCR · ${scores.map(([champ, score]) => `${libelles[champ]} ${score} %`).join(", ")}`;
    const anomalies = document.querySelector("#anomalies");
    anomalies.replaceChildren(...facture.anomalies.map(texte => {
        const item = document.createElement("li");
        item.textContent = texte;
        return item;
    }));
    anomalies.hidden = facture.anomalies.length === 0;
    const original = document.querySelector("#fichier-original");
    original.href = endpoint + "/original";
    original.hidden = !facture.fichier_importe;
    boutonExtraction.hidden = !facture.fichier_importe || facture.statut === "traitee";
    document.querySelector("#details-facture").hidden = false;
}

async function afficherHistorique() {
    const section = document.querySelector("#historique-facture");
    const liste = document.querySelector("#corrections");
    try {
        const corrections = await appelerApi("/historique");
        liste.replaceChildren(...corrections.map(correction => {
            const item = document.createElement("li");
            const date = new Date(correction.horodatage).toLocaleString("fr-FR");
            const valeur = (champ, texte) => (champ === "statut" ? statuts[texte] : texte) ?? "vide";
            const details = Object.entries(correction.changements).map(([champ, changement]) =>
                `${libelles[champ] ?? champ} (${valeur(champ, changement.avant)} → ${valeur(champ, changement.apres)})`);
            item.textContent = `${date} · ${details.join(", ")}`;
            return item;
        }));
        section.hidden = corrections.length === 0;
    } catch {
        const item = document.createElement("li");
        item.textContent = "Impossible de charger l’historique.";
        liste.replaceChildren(item);
        section.hidden = false;
    }
}

async function appliquerModification(chemin, options, confirmation) {
    for (const element of formulaire.elements) {
        element.disabled = true;
    }
    message.textContent = "Opération en cours…";
    message.dataset.erreur = "false";
    try {
        const facture = await appelerApi(chemin, options);
        canal?.postMessage("actualiser");
        if (options.method === "DELETE") {
            formulaire.closest("section").hidden = true;
            message.textContent = "Facture supprimée.";
            location.replace("/?suppression=1#mes-factures");
            return;
        }
        afficherFacture(facture);
        message.textContent = confirmation;
        await afficherHistorique();
    } catch (erreur) {
        afficherErreur(erreur);
    } finally {
        for (const element of formulaire.elements) {
            element.disabled = false;
        }
    }
}

function afficherErreur(erreur) {
    message.dataset.erreur = "true";
    message.textContent = erreur instanceof TypeError ? "Impossible de joindre FactuScan." : erreur.message;
}

formulaire.addEventListener("submit", evenement => {
    evenement.preventDefault();
    const saisie = new FormData(formulaire);
    const champsSaisie = Object.keys({ ...champs, ...champsFiscaux });
    const donnees = Object.fromEntries(champsSaisie.map(champ => [champ, saisie.get(champ).trim() || null]));
    for (const champ of ["montant", "montant_ht", "montant_tva"]) {
        donnees[champ] = donnees[champ]?.replace(/\s/g, "").replace(",", ".") ?? null;
    }
    const valider = evenement.submitter?.value !== "informations";
    const manquants = Object.keys(champs).filter(champ => donnees[champ] == null);
    if (valider && manquants.length) {
        afficherErreur(new Error(`Renseigne les champs suivants pour valider la facture : ${manquants.map(champ => champs[champ]).join(", ")}.`));
        formulaire.elements[manquants[0]].focus();
        return;
    }
    appliquerModification(valider ? "/validation" : "/informations", {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(donnees),
    }, valider ? "Facture validée. Les informations sont enregistrées." : "Brouillon enregistré.");
});

boutonExtraction.addEventListener("click", () => {
    appliquerModification("/extraction", { method: "POST" }, "Extraction terminée. Vérifie les informations affichées.");
});

boutonSuppression.addEventListener("click", () => {
    const nom = document.querySelector("#nom-fichier").textContent;
    if (window.confirm(`Supprimer définitivement la facture « ${nom} » ?`)) {
        appliquerModification("", { method: "DELETE" }, "");
    }
});

appelerApi("")
    .then(facture => { afficherFacture(facture); message.textContent = ""; return afficherHistorique(); })
    .catch(afficherErreur);
