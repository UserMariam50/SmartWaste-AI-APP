# SmartWaste AI — Plateforme intelligente de gestion et de détection des déchets

Plateforme intégrée combinant **Intelligence Artificielle, Backend, bases de données NoSQL et SQL, et interface de visualisation** pour la détection, le suivi et l'analyse des déchets.

---

## Démarrage rapide (sans installer MongoDB)

Exécuter toutes les commandes depuis la **racine du projet** (le dossier contenant `backend/`, `dashboard/` et `requirements.txt`).

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Lancer l'API et le portail Web
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload
```

### Linux / macOS

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

SEED_DEMO_ON_START=true MONGO_URI=mongomock:// python -m uvicorn backend.app:app --reload
```

- Application Web (Accueil public + Console Admin) : http://127.0.0.1:8000
- Documentation interactive (Swagger) : http://127.0.0.1:8000/docs

> `mongomock://` conserve les données en mémoire (elles sont perdues à l'arrêt).
> Pour utiliser un vrai MongoDB :

```bash
MONGO_URI=mongodb://localhost:27017
mongosh database/mongodb/collections.js
mongosh database/mongodb/validation.js
python -m scripts.seed_data
```

---

## Authentification Admin

L'API et le dashboard possèdent un système d'authentification administrateur basé sur JWT Bearer Token.

| Variable `.env` | Défaut | Description |
|---|---|---|
| `AUTH_REQUIRED` | `true` | Active la protection des routes d'administration |
| `ADMIN_USERNAME` | `admin` | Identifiant de connexion |
| `ADMIN_PASSWORD` | `change-me-local-admin` | Mot de passe ou `ADMIN_PASSWORD_HASH` pour un hash PBKDF2 |
| `AUTH_SECRET_KEY` | À configurer | Clé secrète HMAC-SHA256 pour signer les tokens |
| `AUTH_TOKEN_EXPIRE_MINUTES` | `480` | Durée de validité du token (8 heures) |

**Routes protégées** (nécessitent `Authorization: Bearer <token>`) :

- Toutes les routes `/admin/*` (seed, simulate, backup, restore, migrate).
- `PATCH /alerts/*/ack`, `POST /alerts/ack-all`, `PATCH /alerts/*/status`.
- `PATCH /events/*/review`, `DELETE /events/*`.
- `POST|PUT|DELETE /annotations/*`.
- `GET /quarantine`, `POST /quarantine/*/retry`, `GET /logs`.

**Routes publiques :**

`GET /health`, `GET /config`, `GET /events`, `GET /alerts`, `GET /stats/*`, `GET /model`, `POST /predict`, `POST /events`, export CSV.

---

## Architecture du projet

```text
SmartWaste-AI/
├── ai/                              # Pipeline IA de détection des déchets
│   ├── __init__.py
│   ├── config.py                    # Configuration du pipeline IA
│   ├── dataset.yaml                 # Configuration du dataset et des classes
│   ├── download_taco.py             # Téléchargement du dataset TACO
│   ├── prepare_dataset.py           # Préparation et organisation des données
│   ├── train.py                     # Entraînement du modèle YOLO
│   ├── evaluate.py                  # Évaluation du modèle
│   ├── predict.py                   # Prédiction sur de nouvelles images
│   └── taco_utils.py                # Fonctions utilitaires pour TACO
│
├── backend/                         # API FastAPI
│   ├── app.py                       # Point d'entrée de l'application
│   ├── config.py                    # Configuration centralisée (.env)
│   ├── db.py                         # Shim de compatibilité
│   ├── nosql/                       # Couche NoSQL (MongoDB)
│   │   ├── connection.py            # Connexion, initialisation et index
│   │   ├── schemas.py               # Schémas Pydantic v2
│   │   └── mongo_schemas.py         # Validateurs $jsonSchema MongoDB
│   ├── sql/                         # Contrat d'intégration SQL
│   │   ├── contract.py              # Interface contractuelle PostgreSQL
│   │   └── README.md
│   ├── routes/                      # Endpoints FastAPI
│   │   ├── events.py
│   │   ├── alerts.py
│   │   ├── annotations.py
│   │   ├── stats.py
│   │   ├── admin.py
│   │   ├── auth.py
│   │   ├── export.py
│   │   └── integration.py
│   ├── controllers/                 # Logique métier
│   ├── services/                    # Services applicatifs
│   │   ├── alert_service.py
│   │   ├── yolo_service.py
│   │   ├── ingest_service.py
│   │   └── ...
│   └── timeutil.py                  # Utilitaire datetime
│
├── dashboard/                       # Interface Streamlit
│   ├── app.py                       # Application multi-pages
│   ├── sw_ui/                       # Composants partagés
│   │   ├── theme.py
│   │   ├── api.py
│   │   ├── auth.py
│   │   └── common.py
│   └── views/                       # Pages de l'interface
│       ├── overview.py
│       ├── model.py
│       ├── alerts.py
│       ├── history.py
│       ├── quality.py
│       ├── detect.py
│       └── admin.py
│
├── database/
│   ├── mongodb/                     # Scripts MongoDB
│   │   ├── collections.js
│   │   ├── validation.js
│   │   ├── operations.py
│   │   ├── operations.js
│   │   ├── aggregations.py
│   │   └── connection.py
│   │
│   └── postgresql/                  # Scripts et implémentation PostgreSQL
│       ├── __init__.py
│       ├── db.py                    # Connexion PostgreSQL
│       ├── schema.sql               # Structure de la base
│       ├── queries.sql              # Requêtes SQL
│       ├── indexes.sql              # Index et optimisation
│       ├── roles.sql                # Gestion des rôles
│       ├── transactions.sql         # Transactions SQL
│       ├── transaction_demo.sql     # Démonstration des transactions
│       ├── seed_demo.sql            # Données de démonstration
│       ├── cleanup_demo.sql         # Nettoyage des données de démonstration
│       ├── fixture_small.sql        # Jeu de données de test
│       ├── load_data.py             # Chargement des données
│       ├── benchmark.py             # Benchmark des requêtes
│       └── maintenance.py           # Maintenance de la base
│
├── notebooks/                       # Notebooks d'analyse et de modélisation
│   ├── 01_data_exploration.ipynb
│   ├── 02_data_preprocessing.ipynb
│   └── 03_model_evaluation.ipynb
│
├── scripts/
│   ├── seed_data.py                 # Chargement des données de démonstration
│   └── backup_mongo.py              # Sauvegarde et restauration CLI
│
├── tests/
│   ├── conftest.py                  # Fixtures de test
│   ├── test_api.py                  # Tests API
│   ├── test_mongodb.py              # Tests MongoDB
│   ├── test_data_prep.py            # Tests de préparation des données
│   └── test_sql.py                  # Tests SQL
│
├── docs/
│   ├── API.md                       # Documentation API
│   ├── GUIDE_MALAK.md               # Guide d'utilisation et d'intégration
│   ├── mongodb_documentation.md     # Documentation MongoDB
│   ├── backend_documentation.md     # Documentation Backend
│   ├── dashboard_documentation.md   # Documentation Dashboard
│   └── database/
│       ├── er_diagram.dot           # Diagramme ER source
│       ├── er_diagram.md            # Documentation du diagramme
│       ├── er_diagram.png           # Diagramme ER
│       ├── er_diagram.svg           # Diagramme ER vectoriel
│       ├── index_benchmark.md       # Résultats du benchmark
│       └── queries_catalog.md       # Catalogue des requêtes SQL
│
├── .env.example                     # Exemple de configuration
├── requirements.txt                # Dépendances Python
├── requirements-ai.txt             # Dépendances IA
└── README.md                        # Documentation principale
```

---

## Pipeline IA — Détection des déchets

Le projet intègre un pipeline de traitement des données et de détection des déchets basé sur le dataset **TACO (Trash Annotations in Context)** et le modèle YOLO.

### Fonctionnalités principales

- Téléchargement et préparation du dataset TACO.
- Organisation des images et des annotations.
- Configuration des classes de déchets.
- Préparation des données pour l'entraînement.
- Entraînement du modèle de détection YOLO.
- Évaluation des performances.
- Prédiction sur de nouvelles images.

### Scripts disponibles

| Script | Description |
|---|---|
| `download_taco.py` | Téléchargement du dataset TACO |
| `prepare_dataset.py` | Préparation et conversion des annotations |
| `train.py` | Entraînement du modèle |
| `evaluate.py` | Évaluation des performances |
| `predict.py` | Détection sur de nouvelles images |
| `taco_utils.py` | Fonctions utilitaires du pipeline |

### Notebooks

| Notebook | Description |
|---|---|
| `01_data_exploration.ipynb` | Exploration et analyse du dataset |
| `02_data_preprocessing.ipynb` | Prétraitement et préparation des données |
| `03_model_evaluation.ipynb` | Analyse et évaluation des modèles |

### Configuration et utilisation

Les paramètres du pipeline sont centralisés dans `ai/config.py`, tandis que `ai/dataset.yaml` définit la configuration du dataset et les classes utilisées.

Les dépendances spécifiques à l'IA sont répertoriées dans `requirements-ai.txt`.

---

## Base de données PostgreSQL

En complément de MongoDB, le projet comprend un ensemble de scripts et de modules dédiés à PostgreSQL.

### Fonctionnalités

- Définition du schéma relationnel.
- Gestion des tables et des contraintes.
- Requêtes SQL et opérations de lecture.
- Création et optimisation des index.
- Gestion des rôles et permissions.
- Transactions et intégrité des données.
- Chargement de données.
- Maintenance et benchmark des requêtes.

### Principaux fichiers

| Fichier | Description |
|---|---|
| `schema.sql` | Création du schéma relationnel |
| `queries.sql` | Catalogue des requêtes SQL |
| `indexes.sql` | Définition des index |
| `roles.sql` | Gestion des rôles et permissions |
| `transactions.sql` | Exemples de transactions |
| `db.py` | Gestion de la connexion PostgreSQL |
| `load_data.py` | Chargement des données |
| `benchmark.py` | Évaluation des performances |
| `maintenance.py` | Opérations de maintenance |

Le module `backend/sql/contract.py` définit l'interface d'intégration entre le backend et la couche SQL. L'intégration est désactivée par défaut avec `SQL_ENABLED=false`.

---

## Interface Web (7 pages)

| Groupe | Page | Contenu |
|---|---|---|
| Pilotage | Vue d'ensemble | KPI, répartition par classe, activité, top images, flux en direct |
| Pilotage | Modèle IA | Métriques d'évaluation (mAP, précision, rappel, F1), confiance en production, exploration |
| Pilotage | Alertes | Alertes par sévérité, règles actives, acquittement, export CSV |
| Données | Historique | Filtres combinables, pagination, détail des boîtes, export CSV |
| Données | Qualité | Validation, doublons, quarantaine, cohérence annotations/prédictions |
| Outils | Détection | Envoi d'image, détection YOLO ou simulation, boîtes annotées |
| Outils | Administration | Données démo, simulation, sauvegarde, intégration, configuration |

---

## Tests

Exécuter les tests depuis la racine du projet :

```bash
pytest -v
```

Les tests utilisent notamment `mongomock` pour les scénarios MongoDB ne nécessitant pas de serveur réel.

### Couverture fonctionnelle

- Connexion MongoDB, collections et index.
- Opérations N1 à N7 : insertion, lecture, revue, suppression et agrégations.
- Validation des documents et gestion de la quarantaine.
- Règles d'alerte selon le CDC §11.2.
- Authentification Admin : login, `/me`, logout et protection des routes.
- Export CSV, sauvegarde et restauration.
- Migration de schéma v1 vers v2.
- Préparation des données IA.
- Opérations et fonctionnalités SQL.

---

## Livrables (MR01 → MR12)

| ID | Livrable | Fichiers |
|---|---|---|
| MR01 | Base `smartwaste_db` et collections MongoDB | `collections.js`, `connection.py` |
| MR02 | Structure des documents (contrat JSON v2) | `nosql/schemas.py` |
| MR03 | Validation `$jsonSchema` et index uniques anti-doublons | `validation.js`, `nosql/mongo_schemas.py` |
| MR04 | CRUD N1–N7 (Python + mongosh) | `operations.py`, `operations.js`, routes |
| MR05 | Agrégations ($unwind, $group, $bucket, $lookup) | `aggregations.py`, `stats_service.py` |
| MR06 | API FastAPI et documentation Swagger | `backend/app.py`, `backend/routes/` |
| MR07 | Intégration YOLO (simulation ou réel) | `yolo_service.py` |
| MR08 | Alertes automatiques (5 règles CDC) | `alert_service.py` |
| MR09 | Dashboard Streamlit (7 pages) | `dashboard/` |
| MR10 | Historique, filtres et pagination | `query_service.py`, page Historique |
| MR11 | Export CSV (événements et alertes) | `export_service.py` |
| MR12 | Logs, quarantaine, sauvegarde et restauration | `log_service.py`, `ingest_service.py`, `backup_service.py` |

---

## Règles d'alerte (CDC §11.2)

Les règles sont configurables dans le fichier `.env`.

| Règle | Déclenchement | Sévérité |
|---|---|---|
| `TARGET_CLASS_CONFIDENCE` | Plastique détecté avec confiance ≥ 0.80 | warning |
| `VIDEO_PERSISTENCE` | N ≥ 3 trames consécutives avec détection | warning |
| `HIGH_DENSITY` | ≥ 5 objets dans une même image | warning |
| `HAZARD_CLASS` | Classe dangereuse (glass/metal) avec confiance ≥ 0.80 | critical |
| `LOW_CONFIDENCE` | Au moins une détection < 0.40 | info |

Statuts des alertes : `nouvelle` → `acquittée` ou `faux_positif`.

---

## Intégration YOLO & PostgreSQL

1. **Modèle YOLO :** déposer le fichier `best.pt` dans `ai/models/`, définir `USE_MOCK_MODEL=false` et installer les dépendances nécessaires, notamment `ultralytics`.

   Tant que le modèle réel n'est pas configuré, `/predict` peut renvoyer des détections simulées, clairement indiquées dans l'interface.

2. **Classes :** `WASTE_CLASSES` dans le fichier `.env` doit correspondre aux classes utilisées par le modèle et le regroupement TACO.

3. **Contrat JSON :** les événements produits par le pipeline IA sont importés via `POST /events` ou `/events/bulk`.

   Format :

```json
{
  "event_id": "event_001",
  "media_id": "media_001",
  "model_version": "v1",
  "processed_at": "2026-01-01T10:00:00Z",
  "detections": [
    {
      "detection_id": "det_001",
      "class": "plastic",
      "confidence": 0.92,
      "bbox": {
        "x": 0.2,
        "y": 0.3,
        "width": 0.15,
        "height": 0.2
      }
    }
  ]
}
```

L'import est idempotent : les doublons sont ignorés et les documents invalides sont placés en quarantaine.

4. **PostgreSQL :** `media_id`, `event_id` et `detection_id` sont les clés de jointure communes. Le module `backend/sql/contract.py` définit l'interface d'intégration, désactivée par défaut (`SQL_ENABLED=false`).

   L'endpoint `/integration/status` permet de vérifier l'état de la frontière NoSQL/SQL.

---

## Documentation complémentaire

- [Documentation API](docs/API.md)
- [Documentation MongoDB](docs/mongodb_documentation.md)
- [Documentation Backend](docs/backend_documentation.md)
- [Documentation Dashboard](docs/dashboard_documentation.md)
- [Guide d'utilisation et d'intégration](docs/GUIDE_MALAK.md)
- [Documentation de la base PostgreSQL](docs/database/)
- [Catalogue des requêtes SQL](docs/database/queries_catalog.md)
- [Benchmark des index](docs/database/index_benchmark.md)

---

## Technologies utilisées

- **Backend :** Python, FastAPI, Pydantic.
- **Interface :** Streamlit.
- **Intelligence Artificielle :** YOLO, Ultralytics, traitement de données et dataset TACO.
- **NoSQL :** MongoDB, mongomock.
- **SQL :** PostgreSQL.
- **Authentification :** JWT, PBKDF2, HMAC-SHA256.
- **Tests :** Pytest.
- **Documentation :** Swagger / OpenAPI, Markdown.

---

## Configuration et sécurité

Avant de lancer le projet :

1. Copier `.env.example` vers `.env`.
2. Configurer les paramètres de connexion et les variables d'environnement.
3. Définir un mot de passe administrateur sécurisé.
4. Générer une clé `AUTH_SECRET_KEY` propre à l'environnement.
5. Ne jamais publier le fichier `.env`, les mots de passe, les clés secrètes ou les identifiants de connexion.

