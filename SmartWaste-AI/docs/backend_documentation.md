# Documentation Backend — SmartWaste AI

## 1. Architecture

Le backend est construit avec **FastAPI** (Python) et suit une architecture en couches :

```
backend/
├── app.py              ← Point d'entrée FastAPI
├── config.py           ← Configuration centralisée (.env)
├── nosql/              ← Couche d'accès MongoDB
│   ├── connection.py   ← get_db(), init_db()
│   ├── schemas.py      ← Schémas Pydantic v2
│   └── mongo_schemas.py ← Validateurs $jsonSchema
├── sql/                ← Stub SQL (PostgreSQL)
│   └── contract.py     ← Interface contractuelle
├── routes/             ← Endpoints HTTP
├── controllers/        ← Logique métier
└── services/           ← Services spécialisés
```

### Flux d'une requête

```
Client → Route (FastAPI) → Controller → Service(s) → MongoDB
```

- **Route** : définit l'endpoint HTTP, les paramètres, les dépendances (auth)
- **Controller** : orchestre la logique métier, appelle un ou plusieurs services
- **Service** : exécute les opérations MongoDB, les calculs, les validations

---

## 2. Configuration (`backend/config.py`)

Toutes les variables sont lues depuis `.env` ou les variables d'environnement système via `python-dotenv`.

| Section | Variables | Description |
|---------|-----------|-------------|
| MongoDB | `MONGO_URI`, `MONGO_DB`, `MONGO_WRITE_CONCERN`, `MONGO_READ_CONCERN` | Connexion à la base |
| SQL | `SQL_ENABLED`, `DATABASE_URL` | Frontière PostgreSQL (désactivée) |
| Modèle | `MODEL_PATH`, `MODEL_VERSION`, `USE_MOCK_MODEL`, `MODEL_CONF_THRESHOLD`, `WASTE_CLASSES` | Configuration YOLO |
| Alertes | `ALERT_TARGET_CLASSES`, `ALERT_MIN_CONFIDENCE`, `ALERT_VIDEO_MIN_FRAMES`, `ALERT_DENSITY_THRESHOLD`, `ALERT_LOW_CONFIDENCE`, `ALERT_HAZARD_CLASSES` | Règles d'alerte CDC §11.2 |
| Application | `API_URL`, `BACKUP_DIR`, `LOG_FILE`, `SEED_DEMO_ON_START` | Paramètres généraux |
| Auth | `AUTH_REQUIRED`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_PASSWORD_HASH`, `AUTH_SECRET_KEY`, `AUTH_TOKEN_EXPIRE_MINUTES` | Authentification admin |

---

## 3. Séparation NoSQL / SQL

Le backend sépare clairement les responsabilités :

| Module | Responsable | Rôle |
|--------|-------------|------|
| `backend/nosql/` | Mariem | Toutes les opérations MongoDB |
| `backend/sql/` | Module SQL | Stub avec `contract.py` définissant l'interface |

Le fichier `backend/sql/contract.py` expose les fonctions attendues (non implémentées) :
- `get_media_metadata(media_id)` → métadonnées SQL de l'image
- `get_annotations_for_media(media_id)` → annotations TACO depuis PostgreSQL
- `sync_detection_results(event_id, detections)` → écriture croisée

Ces fonctions retournent `None` ou lèvent `NotImplementedError` tant que `SQL_ENABLED=false`.

---

## 4. Routes

### Événements (`/events`)

| Méthode | Route | Auth | Description |
|---------|-------|------|-------------|
| `POST` | `/events` | — | Importe un événement (201 inserted / 201 duplicate / 422 quarantaine) |
| `POST` | `/events/bulk` | — | Import en masse → `{inserted, duplicate, quarantined, total}` |
| `GET` | `/events` | — | Historique filtré et paginé |
| `GET` | `/events/{event_id}` | — | Détail d'un événement |
| `PATCH` | `/events/{event_id}/review` | Admin | Revue humaine (N3) |
| `DELETE` | `/events/{event_id}` | Admin | Suppression (N4) |

**Filtres** de `GET /events` : `class`, `min_confidence`, `media_id`, `model_version`, `date_from`, `date_to`, `alert_only`, `skip`, `limit` (≤ 500), `order` (asc/desc).

### Alertes (`/alerts`)

| Méthode | Route | Auth | Description |
|---------|-------|------|-------------|
| `GET` | `/alerts` | — | Liste filtrée (`status`, `severity`, `rule`, `media_id`) |
| `PATCH` | `/alerts/{alert_id}/ack` | Admin | Acquitter une alerte |
| `PATCH` | `/alerts/{alert_id}/status` | Admin | Changer le statut (`nouvelle`, `acquittée`, `faux_positif`) |
| `POST` | `/alerts/ack-all` | Admin | Acquitter toutes les alertes nouvelles |

### Annotations (`/annotations`)

| Méthode | Route | Auth | Description |
|---------|-------|------|-------------|
| `POST` | `/annotations` | Admin | Créer une annotation |
| `GET` | `/annotations` | — | Liste paginée (`class`, `skip`, `limit`) |
| `GET` | `/annotations/{media_id}` | — | Détail |
| `PUT` | `/annotations/{media_id}` | Admin | Modifier |
| `DELETE` | `/annotations/{media_id}` | Admin | Supprimer |

### Statistiques (`/stats`)

| Route | Description |
|-------|-------------|
| `/stats/summary` | Résumé global (événements, alertes, quarantaine) |
| `/stats/by-class` | Répartition par classe de déchet |
| `/stats/timeline` | Activité par jour |
| `/stats/top-media?limit=` | Images les plus chargées |
| `/stats/alerts` | Distribution des alertes par règle/sévérité |
| `/stats/confidence-distribution` | Histogramme de confiance (N6) |
| `/stats/class-metrics` | Statistiques détaillées par classe |
| `/stats/heatmap` | Carte de chaleur (jour × classe) |
| `/stats/hourly` | Activité par heure |
| `/stats/detections-per-event` | Distribution du nombre d'objets par image |
| `/stats/model-versions` | Comparaison des versions du modèle |
| `/stats/annotations` | Statistiques des annotations TACO |
| `/stats/consistency` | Contrôles de cohérence annotations/prédictions |
| `/stats/detections-sample` | Échantillon de détections pour l'EDA |
| `/stats/n5-by-class-model` | N5 : par classe et modèle ($unwind + $group) |
| `/stats/n6-confidence-buckets` | N6 : histogramme ($bucket) |

### Authentification (`/auth`)

| Méthode | Route | Description |
|---------|-------|-------------|
| `GET` | `/auth/status` | L'authentification est-elle configurée ? |
| `POST` | `/auth/login` | Connexion → `{access_token, user}` |
| `GET` | `/auth/me` | Profil de l'utilisateur connecté (Admin requis) |
| `POST` | `/auth/logout` | Révocation du token (Admin requis) |

### Administration

| Méthode | Route | Description |
|---------|-------|-------------|
| `GET` | `/health` | État de l'API et de MongoDB |
| `GET` | `/config` | Configuration publique |
| `GET` | `/model` | État du modèle YOLO |
| `GET` | `/model/metrics` | Métriques d'évaluation (demo ou réelles) |
| `POST` | `/predict` | Détection d'image (multipart/form-data) |
| `GET` | `/quarantine` | Documents rejetés (Admin) |
| `POST` | `/quarantine/{id}/retry` | Rejouer un document (Admin) |
| `POST` | `/quarantine/{id}/discard` | Rejeter définitivement (Admin) |
| `GET` | `/logs` | Journal de traitement (Admin) |
| `POST` | `/admin/backup` | Sauvegarde JSONL (Admin) |
| `POST` | `/admin/restore` | Restauration (Admin) |
| `POST` | `/admin/migrate-schema` | Migration v1 → v2 (Admin) |
| `POST` | `/admin/simulate` | Injection de flux en direct (Admin) |
| `POST` | `/admin/seed` | Chargement données de démo (Admin) |

### Intégration (`/integration`)

| Route | Description |
|-------|-------------|
| `/integration/status` | État de la frontière NoSQL/SQL |
| `/integration/reconcile` | Contrôle de cohérence |
| `/integration/contract` | Contrat d'échange JSON documenté |

### Export CSV (`/export`)

| Route | Description |
|-------|-------------|
| `/export/events.csv` | Export des événements (mêmes filtres que `GET /events`) |
| `/export/alerts.csv` | Export des alertes (`status`) |

Format : UTF-8 avec BOM (ouverture directe dans Excel).

---

## 5. Services

| Service | Rôle |
|---------|------|
| `ingest_service.py` | Validation, insertion idempotente, quarantaine |
| `alert_service.py` | Évaluation des 5 règles d'alerte, création des alertes |
| `query_service.py` | Recherche filtrée, pagination, tri |
| `stats_service.py` | Agrégations MongoDB, statistiques |
| `export_service.py` | Génération CSV en streaming |
| `yolo_service.py` | Inférence YOLO (réelle ou simulée) |
| `seed_service.py` | Génération de données de démonstration réalistes |
| `backup_service.py` | Sauvegarde/restauration JSONL |
| `log_service.py` | Logging structuré (fichier + MongoDB) |
| `auth_service.py` | PBKDF2-SHA256, HMAC-SHA256 tokens, révocation |

---

## 6. Gestion des erreurs

| Code HTTP | Signification |
|-----------|---------------|
| `201` | Créé (insertion ou doublon idempotent) |
| `200` | Succès |
| `404` | Ressource introuvable |
| `409` | Conflit (doublon annotation) |
| `413` | Image trop volumineuse (> 15 Mo) |
| `415` | Type de fichier non supporté |
| `422` | Données invalides (détail dans le corps) |
| `401` | Token manquant ou invalide |
| `403` | Droits insuffisants |
| `503` | MongoDB indisponible |
| `500` | Erreur interne (journalisée) |

---

## 7. Authentification

Le système utilise des **tokens HMAC-SHA256** signés côté serveur :

1. `POST /auth/login` avec `{username, password}` → vérifie PBKDF2-SHA256 → retourne `{access_token, user}`
2. Les routes protégées utilisent `Depends(require_admin)` qui vérifie le header `Authorization: Bearer <token>`
3. `POST /auth/logout` révoque le token (liste noire en mémoire)
4. Les tokens expirent après `AUTH_TOKEN_EXPIRE_MINUTES` (défaut : 480 min = 8h)

Mots de passe stockés en hash PBKDF2-SHA256 (variable `ADMIN_PASSWORD_HASH`). En développement, `ADMIN_PASSWORD` est accepté en clair.
