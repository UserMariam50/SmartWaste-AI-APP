# Guide complet — Partie A (Malak) : Data Science & PostgreSQL

Ce guide accompagne le code déjà intégré dans l'arborescence du projet. Il contient : (1) ce qui est livré et comment ça correspond aux tâches M01–M11, (2) les versions et installations, (3) les commandes pas à pas, (4) les accords à passer avec ta binôme, (5) les notions à maîtriser, (6) les choix à défendre, (7) les questions probables du jury avec des réponses, (8) les limites à assumer.

---

## 1. Ce qui est livré, tâche par tâche

| ID | Tâche | Fichier(s) | Vérifié |
|---|---|---|---|
| M01 | Acquisition TACO | `ai/download_taco.py` | testé sur un serveur local simulé (téléchargement, lien mort, relance) ; **le vrai téléchargement est à faire chez toi** (mon environnement n'accède pas aux images) |
| M02 | Exploration | `notebooks/01_data_exploration.ipynb` | exécuté sur le vrai `annotations.json` |
| M03 | Nettoyage | `ai/taco_utils.py` (`clean_annotations`), `ai/prepare_dataset.py` | 19 tests + exécution sur les vraies annotations |
| M04 | 60 → 5 classes | `ai/taco_utils.py` (`CATEGORY_TO_CLASS`) | idem |
| M05 | COCO → YOLO | `ai/prepare_dataset.py`, `notebooks/02_data_preprocessing.ipynb` | exécuté |
| M06 | YOLO nano (référence) | `ai/train.py --preset baseline` | entraînement réel de 2 epochs sur CPU (smoke test) |
| M07 | YOLO small + augmentation | `ai/train.py --preset candidate` | idem (RFS + augmentation) |
| M08 | Évaluation | `ai/evaluate.py`, `notebooks/03_model_evaluation.ipynb`, `docs/report/evaluation_report.md` (généré) | exécuté de bout en bout sur les runs de test |
| M09 | Tables et relations | `database/postgresql/schema.sql`, `docs/database/er_diagram.png` | appliqué sur PostgreSQL 16 |
| M10 | Requêtes Q1–Q8 | `database/postgresql/queries.sql`, `docs/database/queries_catalog.md` | 8 résultats vérifiés par tests |
| M11 | Transactions, index, sauvegarde | `transactions.sql`, `indexes.sql`, `benchmark.py`, `maintenance.py`, `roles.sql` | transaction T03, benchmark et restauration exécutés |

**Tests automatisés : 50 réussis** (`tests/test_data_prep.py` : 19 ; `tests/test_sql.py` : 31).

> ⚠️ **Honnêteté** : les entraînements que j'ai lancés étaient des *tests de bon fonctionnement* (2 epochs, images synthétiques, CPU). Les chiffres de performance n'ont aucune valeur : **tu dois lancer les vrais entraînements** (section 3) et ce sont tes résultats qu'il faudra présenter.

### Fichiers ajoutés par rapport à ton arborescence
`ai/__init__.py`, `ai/config.py`, `ai/taco_utils.py`, `ai/download_taco.py`, `ai/prepare_dataset.py`, `ai/evaluate.py` (le cœur de M08), `database/__init__.py`, `database/postgresql/{db.py, load_data.py, maintenance.py, benchmark.py, transactions.sql, transaction_demo.sql, fixture_small.sql, seed_demo.sql, cleanup_demo.sql, roles.sql, README.md}`, `tests/{conftest.py, test_data_prep.py}`, `docs/database/*`, `docs/GUIDE_MALAK.md`, `.gitignore`. Le fichier `ai/dataset.yaml` est **régénéré** par `prepare_dataset.py` (chemin absolu obligatoire pour Ultralytics).

---

## 2. Versions et installations

### 2.1 Versions à utiliser (celles avec lesquelles le code a été testé)

| Outil | Version | Remarque |
|---|---|---|
| **Python** | **3.12** recommandé (testé en 3.13.18) | torch 2.15 et numpy 2.5 exigent Python ≥ 3.11/3.12 ; ne pas utiliser 3.10 avec ces versions |
| **PostgreSQL** | **16** (testé 16.15) | tout PostgreSQL ≥ 12 devrait convenir (colonnes `IDENTITY`, `jsonb`, `FILTER`) ; seule la v16 a été testée |
| ultralytics | 8.4.216 | fournit YOLO11 (et d'autres familles) |
| torch / torchvision | 2.15.0 / 0.29.2 | |
| numpy / pandas / pillow | 2.5.3 / 3.0.5 / 12.3.0 | |
| opencv-python-headless | 5.0.0.93 | |
| matplotlib / seaborn | 3.11.2 / 0.13.2 | |
| psycopg (v3) | 3.3.9 | pilote PostgreSQL |
| pytest | 9.1.1 | |
| Modèles YOLO | `yolo11n.pt` (référence), `yolo11s.pt` (candidate) | poids pré-entraînés COCO téléchargés automatiquement |
| Graphviz (facultatif) | toute version récente | uniquement pour régénérer le diagramme ER |
| Git | récent | |

Les versions exactes sont figées dans `requirements.txt`. **Ne mettez pas à jour une bibliothèque sans relancer les tests** : un entraînement n'est reproductible que si les versions sont figées (c'est un critère du cahier des charges).

### 2.2 Installation sur ton PC

```bash
# 1. Python 3.12 : https://www.python.org/downloads/  (cocher « Add Python to PATH » sous Windows)
# 2. Cloner le dépôt puis créer l'environnement virtuel
git clone <url-du-depot> SmartWaste-AI && cd SmartWaste-AI
python -m venv .venv
.venv\Scripts\activate            # Windows   |   source .venv/bin/activate   # Linux / macOS
pip install --upgrade pip
pip install -r requirements.txt
```

**Si tu as une carte NVIDIA** : installe d'abord PyTorch avec la commande donnée par <https://pytorch.org/get-started/locally/> (choisis ta version de CUDA), puis `pip install -r requirements.txt`. **Sans GPU, entraîne sur Google Colab** (2.4) : sur CPU, 100 epochs prendraient beaucoup trop de temps.

### 2.3 PostgreSQL

1. Installer PostgreSQL 16 : <https://www.postgresql.org/download/> (retiens le mot de passe de l'utilisateur `postgres`, port 5432).
2. **Ajouter le dossier `bin` au PATH** (Windows : `C:\Program Files\PostgreSQL\16\bin`) : nécessaire pour `psql`, `createdb`, `pg_dump`, `pg_restore`.
3. Créer la base : `createdb -U postgres smartwaste`.
4. Copier `.env.example` en `.env` et y mettre tes identifiants (le fichier `.env` n'est **jamais** committé).
5. Interface graphique facultative : pgAdmin 4 (livré avec l'installeur) ou DBeaver.

### 2.4 Google Colab (entraînement GPU)

1. Pousse le dépôt sur GitHub (ou mets-le sur Google Drive).
2. Dans Colab : *Exécution → Modifier le type d'exécution → GPU (T4)*.
3. Cellules :
```python
from google.colab import drive; drive.mount('/content/drive')   # pour ne pas perdre les résultats
!git clone <url-du-depot> /content/SmartWaste-AI
%cd /content/SmartWaste-AI
!pip install -q -r requirements.txt            # (Colab a déjà torch ; pip ne le réinstalle pas si compatible)
!python ai/download_taco.py --workers 16
!python ai/prepare_dataset.py
!python ai/train.py --preset baseline  --epochs 100 --device 0
!python ai/train.py --preset candidate --epochs 100 --device 0
# copier les résultats vers Drive avant la fin de la session !
!cp -r ai/models /content/drive/MyDrive/SmartWaste-AI-models
```
Les sessions Colab gratuites peuvent s'interrompre : copie `ai/models` sur Drive régulièrement et utilise `--resume` pour reprendre. Si Colab refuse la version de numpy/torch du fichier de dépendances, installe seulement `ultralytics` et laisse Colab gérer torch (note la version utilisée : `run_config.json` l'enregistre).

---

## 3. Exécution pas à pas

```bash
# --- Données (M01–M05) ---
python ai/download_taco.py                # ~1500 images ; relançable ; échecs listés dans data/raw/download_report.json
python ai/prepare_dataset.py              # nettoie, regroupe, découpe, convertit ; écrit data/processed/ et ai/dataset.yaml
jupyter lab                               # ouvrir notebooks/01 puis 02

# --- Entraînement (M06, M07) : de préférence sur Colab GPU ---
python ai/train.py --preset baseline  --epochs 100          # YOLO nano, hyper-paramètres par défaut
python ai/train.py --preset candidate --epochs 100          # YOLO small + augmentation + pondération des classes
# optionnel : python ai/train.py --preset baseline --no-aug       (référence STRICTEMENT sans augmentation)
# optionnel : python ai/train.py --preset candidate --tune 20     (réglage d'hyper-paramètres, très long)

# --- Évaluation (M08) : val d'abord (choix du seuil), test ensuite ---
python ai/evaluate.py --run yolo11n_baseline  --split val
python ai/evaluate.py --run yolo11n_baseline  --split test
python ai/evaluate.py --run yolo11s_candidate --split val
python ai/evaluate.py --run yolo11s_candidate --split test
python ai/evaluate.py --compare           # -> docs/report/evaluation_report.md  (puis notebook 03)

# --- PostgreSQL (M09–M11) ---
python database/postgresql/load_data.py all          # schéma + fonction + index + médias + modèles + évaluations
psql -U postgres -d smartwaste -f database/postgresql/queries.sql
psql -U postgres -d smartwaste -f database/postgresql/transaction_demo.sql      # démonstration T03
python database/postgresql/maintenance.py drill      # sauvegarde + restauration + vérification
# mesure des index : charger du volume synthétique, mesurer, nettoyer
psql -U postgres -d smartwaste -v n=200000 -f database/postgresql/seed_demo.sql
python database/postgresql/benchmark.py --out docs/database/index_benchmark.md
psql -U postgres -d smartwaste -f database/postgresql/cleanup_demo.sql

# --- Tests ---
pytest tests/test_data_prep.py -v
TEST_DATABASE_URL=postgresql://postgres:MOT_DE_PASSE@localhost:5432/postgres pytest tests/test_sql.py -v
```

Le benchmark d'index fourni dans `docs/database/index_benchmark.md` est **le mien** (ma machine, données synthétiques) : refais-le sur ta machine et remplace-le.

### Ordre conseillé (planning)
1. Télécharger + préparer + notebooks 01/02 → vérifier que les chiffres du `quality_report.json` te paraissent cohérents.
2. Lancer **tout de suite** l'entraînement baseline sur Colab (c'est le plus long), pendant que tu fais PostgreSQL.
3. PostgreSQL : schéma → chargement → Q1–Q8 → transaction → index → sauvegarde.
4. Candidate → évaluation → rapport → notebook 03 → relecture.

---

## 4. Accords à passer avec ta binôme (contrats d'interface)

| Sujet | Convention livrée | À confirmer ensemble |
|---|---|---|
| Classes | `class_id` : 0 plastic, 1 glass, 2 metal, 3 paper, 4 other (identique YOLO, PostgreSQL, MongoDB) | ne jamais réordonner |
| `media_id` | = identifiant TACO de l'image (0–1499) ; **`_id` des documents MongoDB** | pour les médias ajoutés après, l'identifiant vient de la séquence PostgreSQL |
| `event_id` | texte déterministe (ex. `evt-<media_id>-<frame_index>`) fourni par le service d'intégration ; `UNIQUE(event_id, rang)` côté SQL | qui le génère (service d'intégration) et sa formule |
| **Statuts sans accents** | `recu, valide, persiste, erreur` ; `nouvelle, acquittee, faux_positif` | ⚠️ **le cahier des charges écrit « reçu, validé, persisté, acquittée »** : j'ai choisi l'ASCII pour éviter les erreurs d'encodage ; la binôme (MongoDB/backend) doit utiliser les mêmes valeurs |
| Seuil d'alerte | paramètre `p_alert_threshold` (défaut 0,80) ; θ réellement choisi sur la validation : `ai/models/<run>/threshold.json` | valeur finale retenue |
| Modèle | `ai/predict.py` → `Detector().predict_image(...)` renvoie des dictionnaires (classe, confiance, boîte) ; poids : `ai/models/<run>/weights/best.pt` | quel `best.pt` est « le » modèle du prototype |
| Enregistrement SQL | `database.postgresql.db.register_detections(conn, ...)` (fonction transactionnelle) | à appeler depuis le service d'intégration |
| Annotations MongoDB | `data/processed/annotations_docs.jsonl` (un document par image, `schema_version: 1`) | schéma exact (`validation.js`) |
| Frontière SQL / NoSQL | SQL : classe, confiance, horodatage, statuts ; **la boîte englobante n'est pas en SQL** | — |

---

## 5. Notions à maîtriser

### 5.1 Données et vision par ordinateur
- **Détection d'objets** : trouver *où* (boîte) et *quoi* (classe) ; différent de la classification (une étiquette par image) et de la segmentation (masque au pixel).
- **COCO vs YOLO** : COCO = un JSON global, boîte `[x, y, largeur, hauteur]` en pixels depuis le coin haut-gauche. YOLO = un `.txt` par image, `classe cx cy w h` **normalisés** (centre, dimensions divisés par ceux de l'image). Conversion : `cx = (x + w/2)/W`, etc.
- **IoU** (Intersection over Union) = aire d'intersection / aire d'union de deux boîtes ; on parle de détection correcte si IoU ≥ 0,5.
- **TP / FP / FN** : vrai positif = détection appariée à un objet réel (bonne classe, IoU ≥ seuil) ; faux positif = détection sans objet ; faux négatif = objet raté.
- **Précision** = TP/(TP+FP) (« quand je dis plastique, ai-je raison ? »). **Rappel** = TP/(TP+FN) (« combien de plastiques vus ? »). **F1** = moyenne harmonique des deux.
- **AP / mAP** : AP = aire sous la courbe précision-rappel d'une classe ; mAP = moyenne sur les classes. **mAP@0,5** : IoU ≥ 0,5. **mAP@0,5:0,95** : moyenne sur des seuils d'IoU de 0,5 à 0,95 (plus exigeant, récompense la précision de localisation). Il est indépendant du seuil de confiance, contrairement à P/R/F1.
- **Seuil de confiance θ** : on ne garde que les détections ≥ θ. Plus θ est haut, plus la précision monte et le rappel baisse. On le choisit **sur la validation** (maximiser F1 ou viser une précision) puis on le fige pour le test.
- **NMS** (non-maximum suppression) : supprime les boîtes qui se recouvrent pour un même objet.
- **Transfer learning** : on part de poids pré-entraînés sur COCO et on les adapte (fine-tuning) ; indispensable avec seulement ~1 000 images d'entraînement.
- **Surapprentissage (overfitting)** : le modèle apprend le train par cœur ; signe = la perte de validation remonte alors que celle d'entraînement baisse. Remèdes : augmentation, arrêt anticipé (`patience`), modèle plus petit, plus de données.
- **Augmentation de données** : transformations aléatoires (mosaïque, retournement, rotation, variations de couleur, échelle) qui créent de la variété. Ultralytics en applique **par défaut** ; le preset *candidate* l'augmente (mixup, rotation, échelle…), l'option `--no-aug` la supprime.
- **Déséquilibre des classes** : plastic ≈ 63 %, other ≈ 1,3 %. Conséquences : le mAP moyen cache de mauvaises classes rares ; l'exactitude globale serait trompeuse. Remède du preset candidate : **repeat factor sampling (RFS)** — les images qui contiennent des classes rares sont répétées dans l'entraînement (formule `r = max(1, √(t/f))`, t = 0,3, f = part d'images contenant la classe).
- **Fuite de données (data leakage)** : si des images quasi identiques (même scène) sont à la fois en train et en test, le score est gonflé. TACO est organisé en lots `batch_N` de scènes proches ⇒ on découpe **par lot entier**.
- **Protocole train / val / test** : train = apprendre ; val = régler (seuil, choix du modèle) ; test = mesure finale, **utilisée une seule fois**.
- **EXIF** : métadonnée d'orientation des photos ; les annotations TACO correspondent à l'image *redressée*, donc on applique `exif_transpose`.
- **YOLO n / s** : variantes d'une même famille ; *n* (nano, ≈ 2,6 M de paramètres d'après le résumé affiché à l'exécution) est plus rapide, *s* (small, plus de paramètres) généralement plus précis mais plus lent (mesuré dans le rapport : ms/image).

### 5.2 PostgreSQL
- **Modèle relationnel** : tables, clés primaires (PK), clés étrangères (FK), contraintes (`CHECK`, `UNIQUE`, `NOT NULL`) qui garantissent l'**intégrité** dans la base elle-même, pas seulement dans le code.
- **Normalisation (3FN)** : chaque fait stocké une fois ; référentiels séparés. `media.nb_detections` est une dénormalisation volontaire (recalculée par la transaction).
- **Cardinalités** : 1–N entre média et détections, etc. (voir `er_diagram.png`).
- **Transaction & ACID** : Atomicité (tout ou rien), Cohérence (contraintes respectées), Isolation (transactions concurrentes), Durabilité (validé = conservé). `BEGIN … COMMIT / ROLLBACK`.
- **Idempotence** : rejouer la même opération donne le même état. `INSERT … ON CONFLICT (event_id, rang) DO NOTHING` + recomptage du compteur.
- **Jointures** (INNER / LEFT), **agrégations** (`GROUP BY`, `COUNT`, `AVG`, `FILTER`), **sous-requête** (`NOT EXISTS`), **CTE** (`WITH`).
- **Index (B-tree)** : structure qui évite de lire toute la table ; utile pour les requêtes *sélectives* ; coûte de l'espace et ralentit les écritures. **`EXPLAIN (ANALYZE)`** montre le plan réel (Seq Scan vs Index Scan) et le temps.
- **Requêtes paramétrées** : les valeurs sont envoyées séparément de la requête ⇒ **pas d'injection SQL**.
- **Moindre privilège** : le compte applicatif ne peut ni supprimer de tables ni détruire des détections.
- **Sauvegarde** : `pg_dump -Fc` (format custom compressé) ; **restauration** : `pg_restore` ; on **vérifie** (comptes + empreintes md5) au lieu de supposer.
- **SQL vs NoSQL** : SQL = intégrité forte, jointures, transactions (détections, alertes, évaluations) ; MongoDB = documents hétérogènes imbriqués (boîtes, métadonnées). Pas de transaction commune aux deux : la cohérence inter-bases est gérée par l'application (idempotence, identifiants partagés).

---

## 6. Choix de conception à pouvoir défendre

| Choix | Pourquoi |
|---|---|
| **YOLO11 n/s** (famille Ultralytics) | Standard actuel, très documenté, poids pré-entraînés disponibles, API stable. Changer de famille = variable d'environnement `YOLO_BASELINE_WEIGHTS` / `YOLO_CANDIDATE_WEIGHTS` (la version 8.4.216 en propose d'autres, p. ex. YOLO26, non testées ici). |
| Regroupement **par matériau** en 5 classes | Cohérent avec le besoin (tri / alerte plastique) et rend les classes assez peuplées (60 catégories dont beaucoup < 10 exemples sont inexploitables). |
| Exclusion de 4 catégories | Cigarette et *Unlabeled litter* (cahier des charges : trop hétérogènes / non étiquetables) ; *Carded blister pack* (carton + plastique) et *Plastified paper bag* (papier + plastique) : matériau mixte. À présenter comme un **choix assumé et réversible** (un seul dictionnaire à modifier). |
| Images sans annotation retenue écartées | Elles contiennent des déchets non étiquetés (cigarettes…) qui seraient appris comme du « fond » ⇒ fausses alertes d'entraînement. Option `--keep-empty` si on veut le contraire. |
| Réparation des boîtes qui débordent de ~1 px | Les 7 boîtes invalides TACO sont des erreurs d'arrondi ; les supprimer perdrait des objets valides. Règle : on garde ≥ 90 % de l'aire, sinon rejet. |
| Découpage **par lot** | Évite la fuite ; contrepartie : classes mal équilibrées entre val/test (voir limites). La recherche aléatoire à graine fixe choisit le meilleur découpage 70/15/15. |
| Même protocole pour baseline et candidate | Seule la **méthode** diffère ⇒ la comparaison répond à la question analytique. |
| Seuil θ choisi sur val | Le test reste une mesure indépendante. |
| Deux familles de métriques (Ultralytics + seuil fixé) | Les P/R d'Ultralytics sont au point de F1 maximal *du jeu évalué* (optimiste sur le test) ; celles au θ de la validation reflètent l'usage réel. |
| `register_media_detections` en fonction SQL | Atomicité garantie par PostgreSQL ; le même code SQL sert tous les clients (Python, tests, psql). |
| Compteur **recalculé** et non incrémenté | Rejouer un événement ne fausse pas le compteur. |
| Statuts ASCII | Évite les écarts d'encodage entre moteurs. |
| Boîtes **hors SQL** | Cahier des charges : pas de duplication ; MongoDB fait foi pour la géométrie. |

---

## 7. Questions probables du jury (avec pistes de réponse)

### Données et IA
1. **Pourquoi TACO, et quelles sont ses limites ?** Jeu public de déchets « en contexte » (1 500 images, 60 catégories). Limites : petit, très déséquilibré, objets petits, liens d'images externes, pas d'image sans déchet, licence à vérifier.
2. **Pourquoi regrouper 60 catégories en 5 ?** Trop peu d'exemples par catégorie pour apprendre ; le besoin métier est le matériau (plastique surtout).
3. **Pourquoi ces catégories exclues ? Quel impact ?** Voir section 6 ; ≈ 1 185 annotations (25 %) sont exclues, surtout les cigarettes. Impact : les cigarettes visibles sont « du fond » pour le modèle ⇒ possibles fausses alertes sur elles ; limite à citer.
4. **Comment avez-vous traité les annotations invalides et les doublons ?** Règles ordonnées et tracées (`rejected_annotations.csv`, `quality_report.json`) ; mesure avant/après : 7 boîtes invalides → 0, doublons (même image, même classe regroupée, IoU ≥ 0,95) → 0.
5. **Comment évitez-vous la fuite de données ?** Découpage par lot d'origine ; assertion dans le code ; test automatique.
6. **Pourquoi les annotations sont-elles normalisées en YOLO ?** Format attendu par Ultralytics ; indépendant de la résolution (redimensionner n'oblige pas à recalculer).
7. **Qu'est-ce que l'IoU ? Un mAP@0,5 ? Un mAP@0,5:0,95 ?** (section 5.1).
8. **Pourquoi mAP et pas l'exactitude (accuracy) ?** L'accuracy n'a pas de sens en détection (il n'y a pas d'« image correcte ») et masque les classes rares.
9. **Pourquoi précision et rappel ne suffisent pas ?** Ils dépendent du seuil θ ; le mAP les résume sur tous les seuils ; le F1 les combine à un seuil donné.
10. **Comment choisissez-vous le seuil d'alerte ?** En maximisant le F1 de la classe plastique sur la validation, sans toucher au test ; le cahier des charges prévoit 0,80 comme point de départ.
11. **Qu'est-ce que le surapprentissage et comment le limitez-vous ?** Augmentation, `patience` (arrêt anticipé), poids pré-entraînés, petit modèle en référence. On le détecte en comparant les courbes de perte train/val (`results.png`).
12. **Pourquoi YOLO small + augmentation « fait-il mieux » ou non ?** On ne présuppose rien : le rapport compare sur le test ; si l'écart est faible, on dit « comparable » (une graine, test petit).
13. **Comment gérez-vous le déséquilibre ?** Repeat factor sampling dans le candidate (val/test inchangés) ; analyse par classe ; limite assumée pour *other* (46 exemples au total, dont 4 en validation et 7 en test).
14. **Quelles données utilisez-vous pour régler vs mesurer ?** Val pour θ et pour juger de l'entraînement ; test une seule fois.
15. **Pourquoi la baseline utilise-t-elle de l'augmentation si le cahier des charges dit « sans augmentation » ?** Ultralytics applique une augmentation par défaut ; « paramètres par défaut » et « sans augmentation » sont ambigus dans le texte. Par défaut la baseline = réglages Ultralytics ; `--no-aug` donne la version stricte. **À valider avec l'encadrant** et idéalement lancer les deux.
16. **Vos résultats sont-ils reproductibles ?** Graine 42, `deterministic=True`, versions figées, `run_config.json` (arguments, versions, GPU, durée). Réserve : un entraînement GPU n'est pas toujours bit-à-bit identique.
17. **Quel est l'apport de l'évaluation par taille et luminosité ?** Montre où le modèle échoue (petits objets ?). L'occultation n'est pas annotée dans TACO : non mesurable (limite).
18. **Que se passe-t-il sur une image sans déchet ?** TACO n'en contient pas : on ne peut mesurer qu'un taux de confusion plastique/non-plastique, pas de vrais fonds propres ; à tester sur quelques photos propres en démonstration.
19. **Pourquoi redimensionner les images à 1280 px ?** Les originaux (3–4 k px) ralentissent énormément l'entraînement ; YOLO réduit de toute façon à 640 px ; les étiquettes normalisées restent valides.
20. **Pourquoi des poids pré-entraînés ?** Transfert depuis COCO ; à partir de zéro, ~1 000 images ne suffiraient pas.

### PostgreSQL
21. **Présentez votre modèle relationnel.** 7 tables (diagramme) ; `detection` au centre ; référentiels séparés.
22. **Pourquoi pas de boîte englobante dans PostgreSQL ?** Géométrie hétérogène et volumineuse = rôle de MongoDB ; éviter la duplication et les incohérences.
23. **Comment garantissez-vous l'intégrité ?** FK, `CHECK` (confiance ∈ [0,1], statuts, split), `UNIQUE (event_id, rang)`, `NOT NULL` ; testé (T02) : chaque violation est refusée.
24. **Expliquez la transaction et T03.** La fonction insère détections, crée alertes, recalcule le compteur ; en cas d'erreur (confiance 1,5 au 2ᵉ élément) tout est annulé ; test automatisé : comptes identiques avant/après.
25. **Qu'est-ce que l'idempotence et comment l'obtenez-vous ?** `ON CONFLICT DO NOTHING` sur `(event_id, rang)` + compteur recalculé ; rejouer un événement ne change rien.
26. **Pourquoi `NOT EXISTS` en Q6 plutôt que `NOT IN` ?** `NOT IN` renvoie un résultat faux si la sous-requête contient un `NULL` ; `NOT EXISTS` est sûr et utilise bien les index.
27. **Pourquoi des sous-requêtes dans Q1 ?** Joindre détection puis alerte multiplie les lignes et fausserait `COUNT` ; on agrège les alertes d'abord.
28. **Pourquoi un LEFT JOIN en Q1 / Q7 ?** Garder les lots vides et les classes à 0 détection.
29. **Q8 : comment définissez-vous le taux de fausses alertes ?** Alertes `faux_positif` / alertes déclenchées ; `NULLIF` évite la division par zéro ; la colonne `nb_traitees` montre la part relue par l'opérateur (une alerte « nouvelle » n'est pas encore jugée).
30. **Quels index avez-vous créés et ont-ils servi ?** Voir `index_benchmark.md` : très efficace sur une requête sélective (média précis), sans effet sur les requêtes qui lisent une grande part de la table — le planificateur choisit alors à juste titre un balayage séquentiel. Un index non utilisé n'est pas un bug, c'est de la sélectivité.
31. **Comment vous protégez-vous de l'injection SQL ?** Requêtes paramétrées (`%s`), types castés dans l'appel de la fonction ; test avec `'; DROP TABLE detection; --` : aucun effet.
32. **Quels droits donnez-vous à l'application ?** `smartwaste_app` : lecture, insertion/mise à jour sur les tables métier, exécution de la fonction ; pas de `DELETE`, pas de DDL ; mots de passe hors dépôt (`.env`).
33. **Comment sauvegardez-vous et vérifiez-vous la restauration ?** `pg_dump -Fc` ; restauration dans une base séparée ; comparaison du nombre de lignes de chaque table et d'empreintes md5 des colonnes clés.
34. **Pourquoi `media_id` = identifiant TACO ?** Stable, partagé avec MongoDB ; séquence recalée après chargement pour les nouveaux médias.
35. **SQL ou NoSQL, et comment restent-ils cohérents ?** Pas de transaction commune : identifiants communs (`media_id`, `event_id`), écritures idempotentes, ordre défini (SQL puis Mongo ou l'inverse) et reprise sur échec — à expliquer avec ta binôme.

### Projet et critique
36. **Qu'est-ce qui ne marche pas / quelles limites ?** Voir section 8.
37. **Qu'amélioreriez-vous avec plus de temps ?** Plusieurs graines et intervalle de confiance, validation croisée par lots, plus de données (autres jeux), images sans déchet, réglage d'hyper-paramètres, suivi en vidéo.
38. **Quelle est la valeur ajoutée de votre travail par rapport à « lancer YOLO » ?** Qualité des données mesurée avant/après, protocole sans fuite, comparaison équitable, seuil choisi correctement, intégrité et traçabilité en base, tests automatisés, reproductibilité.
39. **Quels sont les risques éthiques/juridiques ?** Licences des images, données personnelles (visages, plaques) dans les photos, usage en voie publique ; à mentionner brièvement.
40. **Comment avez-vous réparti le travail dans le binôme ?** Partie A (données, IA, PostgreSQL) / Partie B (MongoDB, backend, dashboard, intégration) ; contrats d'interface de la section 4.

---

## 8. Limites et écarts à assumer (honnêtement)

1. **Écart avec les effectifs provisoires du cahier des charges.** Le cahier annonce ≈ 52 catégories retenues sur 60 et des effectifs de 2159 / 254 / 550 / 536 / 46 (plastic / glass / metal / paper / other). Avec le regroupement livré, **je retrouve exactement glass 254, metal 550, other 46** ; plastic et paper diffèrent (**2251 et 497**), et 56 catégories sur 60 sont retenues (4 exclues). Le cahier précise lui-même que ces chiffres sont provisoires ; plusieurs regroupements différents donnent ces totaux et je n'ai pas pu retrouver le vôtre de façon unique. Si votre encadrant impose une liste précise, il suffit de modifier `CATEGORY_TO_CLASS` dans `ai/taco_utils.py`, de relancer `prepare_dataset.py`, puis de **mettre à jour le rapport avec les nouveaux chiffres**.
2. **Chiffres réels après nettoyage** (annotations réelles du 21/11/2026, calcul de l'étape de nettoyage avec toutes les images présentes) : 4 784 importées, 1 186 rejetées (1 185 exclues + 1 doublon), 3 598 conservées dont 6 boîtes réparées ; 1 472 images conservées sur 1 500. **Ces chiffres seront un peu plus bas si certaines images ne se téléchargent plus** : le script les compte comme « fichier absent ».
3. **Découpage par lot** (avec la graine 42 sur ces données) : train 1 046 images / val 218 / test 208 ; **val ne contient que 4 objets « other » et test 7** : toute métrique sur *other* est quasi anecdotique ⇒ à dire explicitement.
4. **Une seule graine** par modèle ⇒ pas d'intervalle de confiance ; des écarts de 1–2 points de mAP ne prouvent rien.
5. **Pas d'image sans déchet** dans TACO ⇒ le « taux de fausses alertes » est un indicateur de confusion, pas une mesure sur de vrais fonds propres.
6. **Occultation non annotée** ⇒ non analysée.
7. **Benchmarks d'index sur données synthétiques** : valables pour illustrer la sélectivité, pas pour prédire la production.
8. **Environnement de test** : le code a été exécuté sous Linux avec Python 3.13 et PostgreSQL 16 ; le téléchargement réel des images, l'entraînement GPU de 100 epochs et l'exécution sous Windows/Colab n'ont **pas** pu être vérifiés ici. Si une commande échoue chez toi, copie l'erreur : elle sera sûrement liée au chemin, à CUDA ou à une version.
9. Pense à citer TACO (Proença & Simões, 2020) et à vérifier la licence.

---

## 9. Checklist avant la soutenance

- [ ] `python ai/prepare_dataset.py` : `quality_report.json` relu ; chiffres reportés dans le rapport.
- [ ] Notebooks 01, 02, 03 exécutés **avec sorties** (Kernel → Restart & Run All) puis commités.
- [ ] `best.pt` des deux modèles dans `ai/models/<run>/weights/` + `run_config.json` + `threshold.json`.
- [ ] `docs/report/evaluation_report.md` généré **avec tes vrais résultats**, conclusion relue (ne rien affirmer que les chiffres ne soutiennent pas).
- [ ] `pytest` : 50 tests verts chez toi aussi.
- [ ] Base PostgreSQL chargée (`load_data.py all`), Q1–Q8 exécutées sur **tes** données, capture des résultats.
- [ ] Benchmark d'index refait sur ta machine ; `index_benchmark.md` à jour.
- [ ] `maintenance.py drill` : « RESTAURATION VÉRIFIÉE ».
- [ ] Mots de passe uniquement dans `.env` (non versionné) ; `.env.example` à jour.
- [ ] Diagramme ER dans le dossier de conception (`docs/database/er_diagram.png`).
- [ ] Statuts ASCII confirmés avec ta binôme ; `event_id` défini.
- [ ] Tu sais expliquer, sans notes, IoU, mAP, précision/rappel, split par lot, ACID, index et pourquoi un index peut ne pas servir.
