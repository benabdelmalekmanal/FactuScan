# Bilan de finalisation de FactuScan_Nouveau

## État initial

Le projet ouvert utilisait FastAPI, SQLAlchemy avec SQLite, une interface HTML/CSS/JavaScript et Tesseract local. La dernière étape identifiable dans les fichiers comprenait déjà l’import et le stockage des originaux, les quatre champs de base, la fiche de correction, la validation manuelle, les listes et les exports CSV/XLSX. Sept tests préexistants couvraient l’extraction et le parcours HTTP. La racine est dépourvue de métadonnées Git. La chronologie vérifiable repose sur le README et les instantanés du 22 novembre et du 1ᵉʳ décembre 2026 dans `sauvegardes/`.

## Livraison

- OCR et données fiscales. La fiche propose l’ICE, le montant HT et le montant TVA en plus du TTC, avec les scores de confiance disponibles. Les scores proviennent des mots reconnus par Tesseract. La correction manuelle d’un champ efface son ancien score.
- Contrôles côté serveur. Le calcul HT + TVA utilise des centimes entiers avec une tolérance de 1 centime. L’ICE fourni doit compter 15 chiffres ASCII. La date doit se situer entre le 1ᵉʳ janvier 2000 et sept jours après la date du poste. Le rapprochement fournisseur et numéro ignore la casse et les espaces multiples. La fiche affiche les anomalies et la validation est bloquée tant qu’elles persistent.
- Les factures anciennes ou sans données fiscales peuvent être validées avec les quatre champs habituels. Lorsque le HT ou la TVA est saisi, les deux montants sont requis. Les validations antérieures conservent leur statut.
- Traçabilité. Les modifications manuelles et les changements de statut sont consignés avec leur valeur avant et après et un horodatage UTC. La fiche présente cet historique. La relance OCR complète les champs vides des factures à vérifier.
- Export. Le filtre « Uniquement les factures validées » fonctionne pour CSV et XLSX. L’ICE Excel est stocké en texte. Les cellules texte CSV susceptibles d’être interprétées comme des formules sont préfixées.
- Windows. Le script lance Uvicorn sur l’interface locale, signale les ports occupés et indique les URL. L’endpoint `/api/sante` vérifie que SQLite répond.

Les fichiers concernés sont `demarrer.ps1`, `.gitignore`, `backend/main.py`, `backend/api/factures.py`, `backend/database/sqlite.py`, `backend/models/facture.py`, `backend/schemas/facture.py`, les services d’extraction, d’import et d’export, les deux pages et leurs scripts JavaScript, et `tests/test_parcours_factures.py`. Le README, ce rapport et le script d’évaluation accompagnent l’application.

## Comparaison avec les objectifs documentés

L’énoncé original du professeur pour `FactuScan_Nouveau` est introuvable dans les documents et instantanés locaux consultés. Les contrôles ci-dessous portent sur le README, les guides du projet et le périmètre local confirmé par l’étudiant. Le texte initial joint décrit une autre architecture SaaS et y demande 300 factures. Il ne permet pas d’attribuer cette exigence au professeur pour cette version SQLite.

| Objectif documenté | État |
| --- | --- |
| Import PDF et images, extraction automatique et confiance OCR | Vérifié sur PDF texte, PDF scanné, PNG et JPG. |
| Contrôles HT + TVA, ICE, date et doublons | Vérifiés par les tests HTTP et, pour le total, dans Edge. |
| Correction, brouillon, validation, historique, recherche et stockage SQLite | Vérifiés. La persistance et la migration sont testées. |
| Export CSV et XLSX | Téléchargements vérifiés. Filtre des factures validées et ICE texte testés. |
| Interface et lanceur Windows | Parcours Edge, démarrage, état HTTP et conflit de port vérifiés. |
| Corpus de 300 factures | Caractère obligatoire non établi. Corpus introuvable dans le projet. Évaluation exploratoire jointe sur les exemples disponibles. |

## Vérifications

| Vérification | Résultat |
| --- | --- |
| Suite Python | 8 tests réussis, dont les 7 préexistants. Aucun test ignoré. |
| Installation Windows neuve | Installation depuis `requirements.txt` dans un environnement Python 3.12 temporaire. Les 8 tests réussissent aussi dans cet environnement. |
| OCR réel | Tesseract 5.4.0 avec les modèles français et anglais pour le PNG, le JPG et le PDF scanné. Extraction directe vérifiée sur PDF texte. |
| SQLite | Migration d’une base ancienne vérifiée par les tests. Une copie temporaire de la base du poste conserve sa facture existante après deux démarrages de migration. `PRAGMA integrity_check` renvoie `ok`. |
| Données de travail | L’empreinte SHA-256 de la base originale est restée identique pendant les tests. |
| Windows | Démarrage avec la commande PowerShell, disponibilité HTTP et refus d’un deuxième lancement sur le même port vérifiés sur une base temporaire. |
| Microsoft Edge | Parcours automatisé sur un profil et une base temporaires. Tableau de bord, import PNG avec OCR et scores, import PDF, téléchargement de l’original, relance, anomalie et refus de validation, brouillon, validation, historique, filtre de recherche, réinitialisation, téléchargements CSV/XLSX et suppression d’un exemple vérifiés. |
| Dépendances Python | `pip check` réussit. |

## Évaluation OCR

Les deux factures fictives de démonstration ont été rasterisées, puis soumises à Tesseract comme images PNG. Chaque variante évalue les mêmes quatre champs par égalité avec les références. Les documents de démonstration ne contiennent pas d’ICE, de HT ni de TVA. L’extraction de ces champs est vérifiée séparément sur un PDF de test. Le corpus de 300 factures ne figure pas dans ce projet local. Cette mesure exploratoire porte sur dix images, avec seulement deux factures sources et sans calibration statistique des scores.

| Variante | Fournisseur | Numéro | Date | TTC | Factures entièrement justes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Propre | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| Rotation 5° | 1/2 | 2/2 | 0/2 | 2/2 | 0/2 |
| Flou, rayon 2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| Bruit, 1 % | 1/2 | 0/2 | 1/2 | 0/2 | 0/2 |
| Résolution divisée par 3 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |

Sur les dix images, 31 champs sur 40 et 6 factures sur 10 sont entièrement corrects selon leurs critères respectifs. La rotation et le bruit sont les deux dégradations qui ont le plus affecté cette série.

![Exactitude OCR mesurée par variante](docs/evaluation-ocr.png)

## Démarrage et démonstration

Depuis le terminal PowerShell à la racine de `FactuScan_Nouveau` :

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\demarrer.ps1
```

Ouvrir [FactuScan](http://127.0.0.1:8000/) après le message de démarrage. Les liens locaux pour [l’API](http://127.0.0.1:8000/docs) et [l’état de SQLite](http://127.0.0.1:8000/api/sante) sont aussi affichés dans le terminal. Sur un port occupé, ajouter `-Port 8001`. Pour arrêter, appuyer sur **Ctrl+C**.

Importer `docs/demonstration/DEMO-202.png`. Ouvrir la fiche depuis la file de vérification, télécharger l’original, corriger un champ et enregistrer le brouillon. Valider, consulter l’historique, puis exporter les factures validées en Excel ou CSV. Pour démontrer le contrôle arithmétique sur ce document fictif, saisir HT = 80,00 et TVA = 6,00 pour un TTC de 86,40, puis remplacer la TVA par 6,40 après le refus.

Le périmètre livré est celui de l’application de bureau locale, avec une base et une interface partagées par le poste. Les parcours SaaS multi-organisations, les comptes et les abonnements ne font pas partie de cette version.
