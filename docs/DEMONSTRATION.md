# Présentation de FactuScan

Prévoyez environ cinq minutes. Démarrez FactuScan avec la commande du [README](../README.md) et ouvrez le tableau de bord. Pour partir d’une base vide, utilisez la session de présentation séparée décrite dans le README.

## Démonstration

| Document | Fournisseur | Numéro | Date | Montant attendu |
| --- | --- | --- | --- | --- |
| [PDF texte](demonstration/DEMO-101.pdf) | Atelier Horizon | DEMO-101 | 26/11/2026 | 124,50 |
| [PNG](demonstration/DEMO-202.png) | Papeterie du Lac | DEMO-202 | 27/11/2026 | 86,40 |

1. Importez le PDF. Montrez que le compteur **En attente** augmente et que la facture apparaît dans **Vérification**. Ouvrez la fiche et comparez les quatre champs au PDF.
2. Importez le PNG. Expliquez que le texte du PDF peut être lu directement tandis que le PNG passe par Tesseract. Comparez les quatre valeurs.
3. Dans la fiche du PNG, remplacez le fournisseur par `Papeterie du Lac — corrigé`. Enregistrez sans valider, puis cliquez sur **Valider la facture**. Revenez au tableau de bord et montrez le compteur **Factures traitées** et la file de vérification.
4. Dans **Mes factures**, recherchez `papeterie` et choisissez le statut **Traitée**. Réinitialisez les filtres. Ouvrez la fiche du PDF, cliquez sur **Supprimer la facture**, puis annulez la confirmation pour garder les deux documents pour l’export.
5. Téléchargez le CSV et le XLSX. Ouvrez le XLSX et montrez la valeur corrigée. Pour illustrer la persistance, arrêtez Uvicorn avec **Ctrl+C**, relancez la même commande et retrouvez la facture validée.

## Questions techniques possibles

**Quelle est la différence entre le frontend et le backend ?** Le HTML, le CSS et le JavaScript gèrent la navigation, les formulaires et les filtres d’affichage. FastAPI reçoit les requêtes, valide les champs, gère les fichiers et modifie SQLite.

**Pourquoi SQLite ?** Une application locale peut utiliser une base transactionnelle dans un fichier, sans serveur de base de données. SQLAlchemy mappe la table `factures` à un objet Python.

**Comment un fichier importé est-il traité ?** Le backend contrôle l’extension, le contenu et la taille. Il enregistre l’original sous un identifiant généré, extrait les champs puis écrit l’enregistrement en SQLite.

**Comment détectez-vous les quatre champs ?** PyMuPDF lit le texte intégré au PDF et rend les pages scannées en images. Tesseract lit les pixels. Le backend recherche ensuite des libellés et analyse leurs valeurs. Il donne la priorité au total TTC sur un total générique.

**Pourquoi vérifier manuellement ?** Un OCR peut confondre des caractères ou laisser des champs vides. Enregistrer un brouillon autorise une correction partielle. La validation exige les quatre champs et les enregistre avec le statut traité dans la même transaction.

**Pourquoi stocker des centimes entiers ?** Par exemple, 124,50 devient 12 450 centimes. Le stockage évite les approximations des nombres flottants pour un montant à deux décimales.

**Comment l’export Excel est-il construit ?** Le backend crée un paquet Office Open XML qui contient le classeur, la feuille et leurs relations. Les montants sont écrits comme nombres. Les champs textuels restent des chaînes, même s’ils commencent par un signe de formule.

**Comment savez-vous que la modification persiste ?** Le test ferme Uvicorn, le redémarre sur les mêmes fichiers temporaires et relit la facture validée ainsi que l’original. Il répète le contrôle après suppression.

**Quelle amélioration ferait le plus de différence sur des factures hétérogènes ?** Évaluer la précision sur des documents représentatifs, puis adapter les règles aux formats observés et mesurer séparément la reconnaissance de chaque champ.
