# SmartWaste AI — Plateforme NoSQL · Backend · Interface

**Responsable** : Mariem Nakbi

---

## Démarrage rapide (sans installer MongoDB)

> Exécuter toutes les commandes depuis la **racine du projet** (le dossier contenant `backend/`, `dashboard/`, `requirements.txt`).

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Lancer l'API + le Portail Web (http://127.0.0.1:8000)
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

> `mongomock://` conserve les données **en mémoire** (perdues à l'arrêt). Pour un vrai MongoDB :
> `MONGO_URI=mongodb://localhost:27017`, puis `mongosh database/mongodb/collections.js` et
> `mongosh database/mongodb/validation.js`, puis `python -m scripts.seed_data`.

---

## Authentification Admin

L'API et le dashboard possèdent un système d'authentification administrateur (JWT Bearer token).

| Variable `.env` | Défaut | Description |
|---|---|---|
| `AUTH_REQUIRED` | `true` | Active la protection des routes d'administration |
| `ADMIN_USERNAME` | `admin` | Identifiant de connexion |
| `ADMIN_PASSWORD` | `change-me-local-admin` | Mot de passe (ou `ADMIN_PASSWORD_HASH` pour un hash PBKDF2) |
| `AUTH_SECRET_KEY` | *(à changer)* | Clé secrète HMAC-SHA256 pour signer les tokens |
| `AUTH_TOKEN_EXPIRE_MINUTES` | `480` | Durée de validité du token (8h) |

**Routes protégées** (nécessitent `Authorization: Bearer <token>`) :
- Toutes les routes `/admin/*` (seed, simulate, backup, restore, migrate)
- `PATCH /alerts/*/ack`, `POST /alerts/ack-all`, `PATCH /alerts/*/status`
- `PATCH /events/*/review`, `DELETE /events/*`
- `POST|PUT|DELETE /annotations/*`
- `GET /quarantine`, `POST /quarantine/*/retry`, `GET /logs`

**Routes publiques** : `GET /health`, `GET /config`, `GET /events`, `GET /alerts`, `GET /stats/*`, `GET /model`, `POST /predict`, `POST /events`, export CSV.

---

## Architecture du projet

```
SmartWaste-AI/
├── backend/                        # API FastAPI
│   ├── app.py                      # Point d'entrée de l'application
│   ├── config.py                   # Configuration centralisée (.env)
│   ├── db.py                       # Shim de compatibilité
│   ├── nosql/                      # Couche NoSQL (MongoDB)
│   │   ├── connection.py           # Connexion, init_db, index
│   │   ├── schemas.py              # Schémas Pydantic v2
│   │   └── mongo_schemas.py        # Validateurs $jsonSchema MongoDB
│   ├── sql/                        # Stub SQL (PostgreSQL)
│   │   ├── contract.py             # Interface contractuelle
│   │   └── README.md
│   ├── routes/                     # Endpoints FastAPI
│   │   ├── events.py, alerts.py, annotations.py, stats.py
│   │   ├── admin.py, auth.py, export.py, integration.py
│   ├── controllers/                # Logique métier
│   │   ├── events_controller.py, alerts_controller.py, ...
│   ├── services/                   # Services (alerte, YOLO, export, ...)
│   │   ├── alert_service.py, yolo_service.py, ingest_service.py, ...
│   └── timeutil.py                 # Utilitaire datetime
├── dashboard/                      # Interface Streamlit
│   ├── app.py                      # Application multi-pages
│   ├── sw_ui/                      # Composants partagés
│   │   ├── theme.py, api.py, auth.py, common.py
│   └── views/                      # Pages (7)
│       ├── overview.py, model.py, alerts.py, history.py
│       ├── quality.py, detect.py, admin.py
├── database/
│   ├── mongodb/                    # Scripts mongosh et opérations Python
│   │   ├── collections.js          # Création des collections
│   │   ├── validation.js           # Validation $jsonSchema
│   │   ├── operations.py           # Opérations N1–N7 (Python)
│   │   ├── operations.js           # Opérations N1–N7 (mongosh)
│   │   ├── aggregations.py         # Pipelines d'agrégation
│   │   └── connection.py           # Connexion Python directe
│   └── postgresql/                 # Stub PostgreSQL
├── scripts/
│   ├── seed_data.py                # Chargement données de démo
│   └── backup_mongo.py             # Sauvegarde / restauration CLI
├── tests/
│   ├── conftest.py                 # Fixtures (mongomock, auth)
│   ├── test_api.py                 # 15 tests API
│   └── test_mongodb.py             # 9 tests MongoDB
├── docs/
│   ├── API.md                      # Documentation API
│   ├── mongodb_documentation.md    # Documentation MongoDB
│   ├── backend_documentation.md    # Documentation Backend
│   └── dashboard_documentation.md  # Documentation Dashboard
├── .env.example                    # Variables d'environnement
├── requirements.txt                # Dépendances Python
└── README.md                       # Ce fichier
```

---

## Interface (7 pages)

| Groupe | Page | Contenu |
|--------|------|---------|
| Pilotage | Vue d'ensemble | KPI, répartition par classe, activité, top images, flux en direct |
| Pilotage | Modèle IA | Métriques d'évaluation (mAP, précision, rappel, F1), confiance en production, exploration |
| Pilotage | Alertes | Alertes par sévérité, règles actives, acquittement, export CSV |
| Données | Historique | Filtres combinables, pagination, détail des boîtes, export CSV |
| Données | Qualité | Validation, doublons, quarantaine, cohérence annotations/prédictions |
| Outils | Détection | Envoi d'image, détection YOLO (ou simulation), boîtes annotées |
| Outils | Administration | Données démo, simulation, sauvegarde, intégration, configuration |

---

## Tests

```bash
pytest -v          # 24 tests, aucun serveur requis (mongomock)
```

Les tests couvrent :
- Connexion MongoDB, collections et index
- Opérations N1 à N7 (insertion, lecture, revue, suppression, agrégations)
- Validation des documents et quarantaine
- Règles d'alerte selon le CDC §11.2
- Authentification Admin (login, /me, logout, protection des routes)
- Export CSV, sauvegarde et restauration
- Migration de schéma v1 → v2

---

## Livrables (MR01 → MR12)

| ID | Livrable | Fichiers |
|----|----------|----------|
| MR01 | Base `smartwaste_db` + collections `annotations`, `frame_events`, `processing_logs`, `quarantine`, `alerts` | `collections.js`, `connection.py` |
| MR02 | Structure des documents (contrat JSON v2) | `nosql/schemas.py` |
| MR03 | Validation `$jsonSchema` + index uniques anti-doublons | `validation.js`, `nosql/mongo_schemas.py` |
| MR04 | CRUD N1–N7 (Python + mongosh) | `operations.py`, `operations.js`, routes |
| MR05 | Agrégations ($unwind, $group, $bucket, $lookup) | `aggregations.py`, `stats_service.py` |
| MR06 | API FastAPI (45+ endpoints, Swagger) | `backend/app.py`, `backend/routes/` |
| MR07 | Intégration YOLO (simulation ou réel) | `yolo_service.py` |
| MR08 | Alertes automatiques (5 règles CDC) | `alert_service.py` |
| MR09 | Dashboard Streamlit (7 pages) | `dashboard/` |
| MR10 | Historique + filtres + pagination | `query_service.py`, page Historique |
| MR11 | Export CSV (événements et alertes) | `export_service.py` |
| MR12 | Logs, quarantaine, sauvegarde/restauration | `log_service.py`, `ingest_service.py`, `backup_service.py` |

---

## Règles d'alerte (CDC §11.2, configurables dans `.env`)

| Règle | Déclenchement | Sévérité |
|-------|---------------|----------|
| `TARGET_CLASS_CONFIDENCE` | Plastique détecté avec confiance ≥ 0.80 | warning |
| `VIDEO_PERSISTENCE` | N ≥ 3 trames consécutives avec détection | warning |
| `HIGH_DENSITY` | ≥ 5 objets dans une même image | warning |
| `HAZARD_CLASS` | Classe dangereuse (glass/metal) avec confiance ≥ 0.80 | critical |
| `LOW_CONFIDENCE` | Au moins une détection < 0.40 | info |

Statuts des alertes : `nouvelle` → `acquittée` ou `faux_positif`.

---

## Intégration YOLO & PostgreSQL

1. **Modèle YOLO** : déposer `best.pt` dans `ai/models/`, mettre `USE_MOCK_MODEL=false` et installer `ultralytics`.
   Tant que ce n'est pas fait, `/predict` renvoie des detections **simulées** (clairement indiqué dans l'interface).

2. **Classes** : `WASTE_CLASSES` (`.env`) doit correspondre aux 5 classes du regroupement TACO.

3. **Contrat JSON** : tout événement produit par le pipeline IA est importé via `POST /events` ou `/events/bulk`.
   Format : `{event_id, media_id, model_version, processed_at, detections[{detection_id, class, confidence, bbox{x,y,width,height}}]}`.
   L'import est idempotent (doublon ignoré) ; un document invalide va en quarantaine.

4. **PostgreSQL** : `media_id`, `event_id`, `detection_id` sont les clés de jointure communes.
   Le module `backend/sql/contract.py` définit l'interface d'intégration (désactivée par défaut : `SQL_ENABLED=false`).
   L'endpoint `/integration/status` vérifie l'état de la frontière NoSQL/SQL.

---

## Documentation complémentaire

- [docs/API.md](docs/API.md) — Référence complète de l'API REST
- [docs/mongodb_documentation.md](docs/mongodb_documentation.md) — Base de données MongoDB
- [docs/backend_documentation.md](docs/backend_documentation.md) — Architecture du backend
- [docs/dashboard_documentation.md](docs/dashboard_documentation.md) — Interface utilisateur
