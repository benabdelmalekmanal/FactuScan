const statuts = {
    traitee: { texte: "Traitée", classe: "success" },
    en_attente: { texte: "En attente", classe: "pending" },
    erreur: { texte: "Erreur", classe: "error" },
};

const formatDate = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeZone: "UTC" });
const formatMontant = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });
const formatMontantSansDevise = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function ligneFacture(facture, afficherFichier = false) {
    const ligne = document.createElement("tr");
    const reference = document.createElement("th");
    reference.scope = "row";
    const lien = document.createElement("a");
    lien.href = `/factures/${facture.id}`;
    lien.textContent = facture.numero ?? facture.reference ?? facture.nom_fichier;
    reference.append(lien);
    ligne.append(reference);
    const date = facture.date ? formatDate.format(new Date(facture.date)) : "—";
    const format = facture.fichier_importe ? formatMontantSansDevise : formatMontant;
    const montant = facture.montant == null ? "—" : format.format(Number(facture.montant));
    for (const valeur of [facture.fournisseur ?? "—", date, montant]) {
        ligne.insertCell().textContent = valeur;
    }
    const statut = statuts[facture.statut];
    const badge = document.createElement("span");
    badge.className = `badge ${statut.classe}`;
    badge.textContent = statut.texte;
    ligne.insertCell().append(badge);
    if (afficherFichier) {
        ligne.insertCell().textContent = facture.nom_fichier;
        const action = lien.cloneNode();
        action.textContent = "Ouvrir la fiche";
        action.setAttribute("aria-label", `Ouvrir la fiche ${lien.textContent}`);
        ligne.insertCell().append(action);
    }
    return ligne;
}

let chargementDashboard = 0;
async function afficherTableauDeBord() {
    const chargement = ++chargementDashboard;
    const message = document.querySelector("#etat-dashboard");
    try {
        const reponse = await fetch("/api/dashboard");
        if (!reponse.ok) {
            throw new Error(`Réponse HTTP ${reponse.status}`);
        }
        const donnees = await reponse.json();
        if (chargement !== chargementDashboard) return;
        for (const compteur of document.querySelectorAll("[data-compteur]")) {
            compteur.textContent = donnees.statistiques[compteur.dataset.compteur];
        }
        document.querySelector("#factures-recentes").replaceChildren(
            ...donnees.factures.map(facture => ligneFacture(facture))
        );
        document.querySelector("#factures-vides").hidden = donnees.factures.length > 0;
        message.hidden = true;
    } catch (erreur) {
        if (chargement !== chargementDashboard) return;
        console.error("Erreur de chargement du tableau de bord", erreur);
        message.hidden = false;
        message.textContent = "Impossible de charger les données du tableau de bord.";
    }
}

const filtres = document.querySelector("#filtres-factures");
let factures = null;

function normaliserRecherche(texte) {
    return texte.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase("fr");
}

function afficherMesFactures() {
    if (factures === null) return;
    const message = document.querySelector("#etat-mes-factures");
    const { recherche, statut, debut, fin } = Object.fromEntries(new FormData(filtres));
    const termes = normaliserRecherche(recherche.trim()).split(/\s+/);
    const selection = factures.filter(facture => {
        const texte = normaliserRecherche([facture.numero, facture.fournisseur, facture.nom_fichier].join(" "));
        return termes.every(terme => texte.includes(terme))
            && (!statut || facture.statut === statut)
            && (!debut || (facture.date && facture.date >= debut))
            && (!fin || (facture.date && facture.date <= fin));
    });
    document.querySelector("#liste-factures").replaceChildren(
        ...selection.map(facture => ligneFacture(facture, true))
    );
    message.textContent = debut && fin && debut > fin
        ? "La date de début doit précéder ou égaler la date de fin."
        : selection.length ? `${selection.length} facture(s) affichée(s).` : "Aucune facture correspondante.";
}

function afficherVerification() {
    const aVerifier = factures.filter(facture => facture.statut !== "traitee");
    document.querySelector("#etat-verification").textContent = aVerifier.length
        ? `${aVerifier.length} facture(s) à vérifier.` : "Aucune facture à vérifier.";
    document.querySelector("#liste-verification").replaceChildren(...aVerifier.map(facture => {
        const item = document.createElement("li");
        const lien = document.createElement("a");
        lien.href = `/factures/${facture.id}`;
        lien.textContent = facture.numero
            ? `${facture.numero} · ${facture.nom_fichier}` : facture.nom_fichier;
        const statut = document.createElement("span");
        statut.className = `badge ${statuts[facture.statut].classe}`;
        statut.textContent = statuts[facture.statut].texte;
        item.append(lien, statut);
        return item;
    }));
}

let chargementFactures = 0;
async function chargerFactures() {
    const chargement = ++chargementFactures;
    try {
        const reponse = await fetch("/api/factures");
        if (!reponse.ok) {
            throw new Error(`Réponse HTTP ${reponse.status}`);
        }
        const donnees = await reponse.json();
        if (chargement !== chargementFactures) return;
        factures = donnees;
        afficherMesFactures();
        afficherVerification();
    } catch (erreur) {
        if (chargement !== chargementFactures) return;
        factures = null;
        document.querySelector("#liste-factures").replaceChildren();
        document.querySelector("#liste-verification").replaceChildren();
        document.querySelector("#etat-mes-factures").textContent = "Impossible de charger les factures.";
        document.querySelector("#etat-verification").textContent = "Impossible de charger les factures à vérifier.";
    }
}

function actualiser() {
    return Promise.all([afficherTableauDeBord(), chargerFactures()]);
}

filtres.addEventListener("submit", evenement => evenement.preventDefault());
filtres.addEventListener("input", afficherMesFactures);
filtres.addEventListener("reset", () => requestAnimationFrame(afficherMesFactures));

const formulaire = document.querySelector("#formulaire-import");
const canal = "BroadcastChannel" in window ? new BroadcastChannel("factuscan") : null;
formulaire.addEventListener("submit", async evenement => {
    evenement.preventDefault();
    const message = document.querySelector("#etat-import");
    const bouton = formulaire.querySelector("button");
    if (bouton.disabled) {
        return;
    }
    const donnees = new FormData(formulaire);
    bouton.disabled = true;
    message.dataset.erreur = "false";
    message.textContent = "Import et extraction en cours…";
    try {
        const reponse = await fetch(formulaire.action, { method: "POST", body: donnees });
        const resultat = await reponse.json();
        if (!reponse.ok) {
            throw new Error(typeof resultat.detail === "string"
                ? resultat.detail : "Le fichier n’a pas pu être importé.");
        }
        formulaire.reset();
        message.textContent = resultat.message_extraction
            ? `Facture importée. ${resultat.message_extraction} `
            : "Facture importée. ";
        const lien = document.createElement("a");
        lien.href = `/factures/${resultat.id}`;
        lien.textContent = "Vérifier les informations";
        message.append(lien);
        canal?.postMessage("actualiser");
        await actualiser();
    } catch (erreur) {
        message.dataset.erreur = "true";
        message.textContent = erreur instanceof TypeError || erreur instanceof SyntaxError
            ? "Impossible de terminer l’import. Actualise « Mes factures » avant de réessayer."
            : erreur.message;
    } finally {
        bouton.disabled = false;
    }
});

for (const bouton of document.querySelectorAll("[data-export]")) {
    bouton.addEventListener("click", async () => {
        const format = bouton.dataset.export;
        const message = document.querySelector("#etat-export");
        bouton.disabled = true;
        message.dataset.erreur = "false";
        message.textContent = "Préparation de l’export…";
        try {
            const validees = document.querySelector("#export-validees").checked;
            const reponse = await fetch(`/api/factures/export/${format}?validees=${validees}`);
            if (!reponse.ok) throw new Error("Échec de l’export.");
            const url = URL.createObjectURL(await reponse.blob());
            const lien = document.createElement("a");
            lien.href = url;
            lien.download = `factures.${format}`;
            lien.click();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
            message.textContent = "Téléchargement lancé.";
        } catch {
            message.dataset.erreur = "true";
            message.textContent = "Impossible de télécharger l’export.";
        } finally {
            bouton.disabled = false;
        }
    });
}

const adresse = new URL(location.href);
if (adresse.searchParams.get("suppression") === "1") {
    document.querySelector("#confirmation-dashboard").textContent = "Facture supprimée.";
    adresse.searchParams.delete("suppression");
    history.replaceState(null, "", adresse);
}

window.addEventListener("pageshow", actualiser);
window.addEventListener("focus", actualiser);
canal?.addEventListener("message", actualiser);
