# Extraction des factures sous Windows

PyMuPDF lit les PDF contenant du texte et transforme les pages scannées en images. Tesseract lit les images et les scans localement.

## Installation

Depuis le terminal PowerShell de VS Code, à la racine de FactuScan, installe les dépendances Python.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Pour installer Tesseract sous Windows, utilise l’installateur UB Mannheim avec les langues française et anglaise. Le programme recherche Tesseract dans le `PATH`, puis dans `C:\Program Files\Tesseract-OCR`. Pour indiquer un autre emplacement, définis `FACTUSCAN_TESSERACT` avant de lancer Uvicorn.

```powershell
$env:FACTUSCAN_TESSERACT = 'C:\chemin\vers\tesseract.exe'
```

Le projet utilise les modèles `fra` et `eng`. Si le dossier `data/tessdata` existe, place les deux fichiers `fra.traineddata` et `eng.traineddata` dedans. Avec une installation qui contient les deux langues, les fichiers peuvent rester dans le répertoire de Tesseract. Tu peux vérifier les langues disponibles avec `tesseract --list-langs` ou avec `--tessdata-dir .\data\tessdata --list-langs` pour les modèles du projet.

## Utilisation

Importez un fichier depuis le tableau de bord. Ouvrez sa fiche dans **Vérification** pour comparer les résultats à l’original, compléter les champs et valider la facture. **Relancer l’extraction** essaie de compléter les champs vides en conservant les valeurs enregistrées.

Les règles d’extraction s’appuient sur des libellés courants de facture. Les champs absents ou dont les valeurs se contredisent restent vides. L’analyse est limitée aux dix premières pages. Les montants des fichiers importés s’affichent sans symbole de devise, car la devise ne fait pas partie des données extraites à cette étape.
