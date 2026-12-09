# FactuScan

FactuScan est une application locale de gestion de factures. Elle importe les PDF, JPG et PNG, propose les informations détectées et permet de les corriger, de les valider et de les exporter. Les factures et leurs fichiers originaux sont conservés sur le poste.

## Lancement sous Windows

Depuis le terminal PowerShell de VS Code, à la racine du projet, lancez la version installée.

```powershell
.\demarrer.ps1
```

Ouvrez [FactuScan](http://127.0.0.1:8000/) après le message de démarrage d’Uvicorn. La [documentation de l’API](http://127.0.0.1:8000/docs) et le [contrôle de disponibilité SQLite](http://127.0.0.1:8000/api/sante) sont accessibles pendant l’exécution. Si le port est occupé, utilisez `.\demarrer.ps1 -Port 8001`. Arrêtez le serveur avec **Ctrl+C**.

Si la politique d’exécution PowerShell bloque le script, utilisez `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\demarrer.ps1` depuis la racine. Cette option s’applique à ce processus PowerShell.

### Installation sur un autre poste

Installez Python 3.12. Créez un environnement virtuel local et installez les dépendances.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Installez Tesseract 5 avec les modèles français (`fra`) et anglais (`eng`) pour les images et les PDF scannés. FactuScan recherche le programme dans le `PATH`, puis dans `C:\Program Files\Tesseract-OCR`. Placez les deux modèles dans le répertoire `tessdata` de Tesseract ou dans `data/tessdata`. Le dossier local des modèles et la base de travail sont exclus de Git. Consultez [la configuration OCR](docs/OCR.md) pour vérifier les langues disponibles et définir un autre emplacement.

## Utilisation

1. Dans **Importer une facture**, choisissez un fichier PDF, JPG ou PNG de 10 Mio maximum.
2. Dans **Vérification**, ouvrez une facture en attente ou en erreur. Comparez les champs, les scores OCR disponibles et les anomalies au document original. **Enregistrer sans valider** accepte les champs incomplets. **Valider la facture** exige le fournisseur, le numéro, la date et le TTC. Si un ICE est renseigné, il doit contenir 15 chiffres. Les montants HT et TVA se saisissent ensemble et leur somme doit correspondre au TTC à 0,01 près. La date doit être comprise entre le 1ᵉʳ janvier 2000 et sept jours après la date du poste. Les doublons encore présents bloquent la validation de la facture importée en second. La fiche affiche l’historique horodaté des corrections et des validations.
3. Dans **Mes factures**, recherchez par numéro, fournisseur ou fichier et combinez les filtres de statut et de date. Une facture sans date est écartée dès qu’une borne de date est renseignée.
4. Dans la fiche, téléchargez l’original s’il est disponible. **Relancer l’extraction** tente de compléter les champs vides. **Supprimer la facture** demande une confirmation puis retire la fiche et son fichier original.
5. Dans **Export**, choisissez CSV ou Excel. Cochez **Uniquement les factures validées** pour exclure les brouillons et les erreurs. Le CSV utilise le point-virgule, l’UTF-8 avec BOM et la virgule décimale. Dans Excel, les montants sont numériques, les dates sont des textes au format ISO et l’ICE est une cellule texte qui conserve les zéros initiaux.

## Architecture

Le navigateur charge le HTML, le CSS et le JavaScript servis par FastAPI. Les scripts utilisent l’API HTTP pour les opérations de gestion. Le backend lit et écrit SQLite via SQLAlchemy, valide les échanges avec Pydantic et conserve les originaux sous un nom généré. Uvicorn exécute l’application FastAPI.

```text
Navigateur → FastAPI → SQLAlchemy → SQLite
               │
               ├─ Import → contrôle du fichier → PyMuPDF / Pillow → Tesseract si nécessaire
               └─ Export → CSV / classeur Office Open XML
```

| Emplacement | Rôle |
| --- | --- |
| `main.py` | Point d’entrée `main:app` pour Uvicorn. |
| `requirements.txt` | Dépendances Python de l’application. |
| `frontend/index.html` | Tableau de bord, import, vérification, listes et export. |
| `frontend/pages/facture.html` | Fiche de consultation, correction, validation et suppression. |
| `frontend/js/dashboard.js` et `facture.js` | Requêtes vers l’API, recherche, filtres, affichage et interactions. |
| `frontend/css/factuscan.css` | Styles de l’interface, adaptés aux écrans étroits. |
| `backend/main.py` | Démarrage FastAPI, montage des ressources et pages. |
| `backend/api/factures.py` et `dashboard.py` | Gestion des factures, accès aux originaux, exports et statistiques. |
| `backend/services/import_facture.py` | Vérification et stockage du document, puis enregistrement de l’extraction. |
| `backend/services/extraction_facture.py` | Lecture PDF, OCR local et règles de détection des champs. |
| `backend/services/export_factures.py` | Construction du CSV et du fichier XLSX. |
| `backend/database/sqlite.py` | Connexions, sessions et migration SQLite au démarrage. |
| `backend/models/facture.py` et `backend/schemas/facture.py` | Table SQL et formats validés à l’entrée et à la sortie de l’API. |
| `data/factuscan.sqlite3`, `data/tessdata/`, `uploads/` | Base, modèles OCR et documents originaux. |
| `tests/` | Tests unitaires d’extraction et tests d’intégration HTTP. |
| `docs/demonstration/` | Documents fictifs à importer et script de génération. |
| `sauvegardes/` | Instantanés locaux antérieurs aux modifications. |
| `templates/` et `static/` | Fichiers de l’ancienne interface. La version actuelle charge les ressources de `frontend/`. |

## Données et tests

Les nouveaux imports restent en attente jusqu’à validation ou apparaissent en erreur si l’extraction signale un problème. La migration ajoute les champs fiscaux, la confiance OCR et la table des corrections tout en conservant les anciens identifiants, champs, statuts et liens vers les originaux. Les identifiants supprimés ne sont plus réutilisés. Les montants sont stockés en centimes entiers.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Les tests d’intégration lancent Uvicorn avec une base et un dossier d’import temporaires. Ils vérifient notamment le PDF texte, le PDF scanné, le JPG et le PNG avec le vrai moteur OCR, le refus de fichiers invalides, les scores OCR, les contrôles fiscaux, les doublons, les corrections, la validation, les exports, la migration et la persistance après redémarrage.

Pour lancer une session de présentation séparée, utilisez ces variables dans un nouveau terminal avant la commande de démarrage.

```powershell
$env:FACTUSCAN_DB_PATH = Join-Path $PWD 'data\presentation.sqlite3'
$env:FACTUSCAN_UPLOADS_PATH = Join-Path $PWD 'uploads\presentation'
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Une sauvegarde restaurable doit contenir une copie cohérente de SQLite et des fichiers de `uploads/`. Pour restaurer, arrêtez le serveur, sauvegardez l’état actuel, puis rétablissez les deux ensemble.

## Limites

- L’OCR dépend de la netteté, de la typographie et de la disposition des factures. Les règles recherchent des libellés courants. Les valeurs manquantes ou contradictoires sur un même libellé sont soumises à vérification.
- Le score affiché est dérivé de la confiance des mots reconnue par Tesseract sur la ligne du champ. Il constitue un indice de lecture à vérifier sur l’original. Il n’est pas calculé pour un PDF texte ou pour une valeur corrigée à la main. Le total de TVA est reconnu s’il est identifiable par son libellé. Les factures à plusieurs taux peuvent nécessiter une saisie manuelle du total.
- L’analyse couvre les dix premières pages et l’OCR peut atteindre une limite de temps. Chaque import accepte un fichier de 10 Mio maximum.
- La devise n’est pas stockée. Le montant reste affiché sans devise pour les documents importés.
- L’application est prévue pour un usage local sur le poste. Elle ne comporte ni comptes utilisateurs ni gestion des droits.
- Les listes et les exports chargent toutes les factures. Aucun paramètre modifiable n’est présenté dans l’interface.

Consultez [le guide de démonstration et les questions techniques](docs/DEMONSTRATION.md).

L’[évaluation exploratoire](FINAL_REPORT.md#évaluation-ocr) couvre les deux exemples du projet et quatre dégradations. Elle se relance avec `.\.venv\Scripts\python.exe -m docs.evaluer_ocr`.
