# Documentation MongoDB — SmartWaste AI

## 1. Configuration

### Connexion

La connexion est centralisée dans `backend/nosql/connection.py` et `database/mongodb/connection.py`.

| Variable | Défaut | Description |
|---|---|---|
| `MONGO_URI` | `mongodb://localhost:27017` | URI de connexion (`mongomock://` pour le mode mémoire) |
| `MONGO_DB` | `smartwaste_db` | Nom de la base de données |
| `MONGO_WRITE_CONCERN` | `majority` | Garantie d'écriture |
| `MONGO_READ_CONCERN` | `local` | Niveau de lecture |

### Initialisation

La fonction `init_db(db)` dans `backend/nosql/connection.py` :
1. Crée les collections si elles n'existent pas.
2. Applique les validateurs `$jsonSchema` (sauf en mode `mongomock`).
3. Crée les index (unicité, performances).

---

## 2. Collections

### `frame_events` — Événements de détection

Chaque document représente une image ou une trame vidéo analysée par le modèle YOLO.

| Champ | Type | Obligatoire | Description |
|-------|------|-------------|-------------|
| `event_id` | string | Oui | Identifiant unique (ex: `EVT_001`) |
| `media_id` | string | Oui | Identifiant de l'image source |
| `model_version` | string | Oui | Version du modèle (ex: `YOLO_v1`) |
| `processed_at` | string (ISO-8601) | Oui | Date de traitement |
| `detection_count` | int | Oui | Nombre d'objets détectés |
| `alert_triggered` | bool | Oui | Au moins une alerte déclenchée |
| `detections` | array | Oui | Liste des objets détectés |
| `batch_id` | string | Non | Identifiant du lot d'import |
| `media_type` | string | Non | `image` ou `video` |
| `frame_index` | int | Non | Index de la trame (vidéo) |
| `alert_sent` | bool | Non | Alerte envoyée (notification) |
| `schema_version` | int | Non | Version du schéma (2) |
| `deleted` | bool | Non | Soft delete |
| `deleted_at` | string | Non | Date de suppression |
| `review` | object | Non | Revue humaine `{status, by, at, comment}` |

Chaque élément de `detections` :

| Champ | Type | Description |
|-------|------|-------------|
| `detection_id` | string | Identifiant unique dans l'événement |
| `class` | string | Classe de déchet (`plastic`, `paper`, `metal`, `glass`, `other`) |
| `confidence` | float | Score de confiance [0, 1] |
| `bbox` | object | Boîte englobante `{x, y, width, height}` (pixels) |

**Index** : `event_id` (unique), `media_id`, `processed_at`, `detections.class`, `model_version`.

### `annotations` — Vérité terrain TACO

| Champ | Type | Obligatoire | Description |
|-------|------|-------------|-------------|
| `media_id` | string | Oui | Identifiant unique de l'image |
| `source` | string | Oui | Source (ex: `TACO`) |
| `split` | string | Non | Partition (`train`, `val`, `test`) |
| `source_group` | string | Non | Groupe source TACO |
| `objects` | array | Oui | Objets annotés `[{class, bbox{x,y,width,height}}]` |

**Index** : `media_id` (unique).

### `processing_logs` — Journal de traitement

| Champ | Type | Description |
|-------|------|-------------|
| `timestamp` | string (ISO-8601) | Date du log |
| `level` | string | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `message` | string | Description |
| `batch_id` | string | Lot associé |
| `step` | string | Étape du pipeline |
| `duration_ms` | float | Durée de l'étape |
| `errors` | array | Erreurs détaillées |

**Index** : `timestamp` (descendant), `level`, `batch_id`.

### `quarantine` — Documents rejetés

| Champ | Type | Description |
|-------|------|-------------|
| `id` | string | Identifiant interne (UUID) |
| `payload` | object | Document original reçu |
| `reason` | string | Raison du rejet (erreur de validation) |
| `source` | string | Origine (`API`, `bulk`, `simulate`) |
| `quarantined_at` | string (ISO-8601) | Date de mise en quarantaine |
| `status` | string | `pending`, `retried`, `discarded` |

**Index** : `quarantined_at` (descendant), `status`.

### `alerts` — Alertes automatiques

| Champ | Type | Description |
|-------|------|-------------|
| `alert_id` | string | Identifiant unique (UUID) |
| `event_id` | string | Événement déclencheur |
| `media_id` | string | Image source |
| `rule` | string | Règle déclenchée |
| `severity` | string | `critical`, `warning`, `info` |
| `message` | string | Description de l'alerte |
| `status` | string | `nouvelle`, `acquittée`, `faux_positif` |
| `created_at` | string (ISO-8601) | Date de création |
| `reviewed_by` | string | Utilisateur ayant traité l'alerte |

**Index** : `alert_id` (unique), `event_id`, `status`, `created_at` (descendant).

---

## 3. Validation des documents

Les validateurs `$jsonSchema` sont définis dans :
- `database/mongodb/validation.js` (mongosh, pour MongoDB réel)
- `backend/nosql/mongo_schemas.py` (Python, appliqués par `init_db`)

Validation Pydantic côté API (`backend/nosql/schemas.py`) :
- Types de données stricts (string, float, int, bool)
- Champs obligatoires vérifiés
- Plage de confiance [0, 1]
- Coordonnées de boîte ≥ 0, dimensions > 0
- `detection_id` uniques dans un même événement
- Classes valides : `plastic`, `paper`, `metal`, `glass`, `other`

Les documents invalides sont envoyés en **quarantaine** avec la raison du rejet, et peuvent être rejoués après correction.

---

## 4. Opérations N1 à N7

Conformément au cahier des charges, les opérations sont implémentées en Python (`database/mongodb/operations.py`) et en mongosh (`database/mongodb/operations.js`).

| Opération | Description | Implémentation |
|-----------|-------------|----------------|
| **N1** | Insertion idempotente (upsert) | `upsert_event()` — `update_one` avec `$setOnInsert`, ignore les doublons |
| **N2** | Lecture avec filtres | `find_events()` — filtrage par classe, confiance, date, media_id, alerte |
| **N3** | Revue humaine | `review_event()` — `update_one` avec `$set` sur le champ `review` |
| **N4** | Suppression (soft + hard) | `soft_delete_event()` / `hard_delete_event()` — `$set deleted:true` ou `delete_one` |
| **N5** | Agrégation par classe et modèle | `$unwind` detections → `$group` par classe et model_version |
| **N6** | Histogramme de confiance | `$bucket` sur `detections.confidence` (avec fallback pour mongomock) |
| **N7** | Recherche par seuil | `$elemMatch` sur `detections.confidence >= threshold` |

### Pipelines d'agrégation (`database/mongodb/aggregations.py`)

| Pipeline | Étapes | Utilisation |
|----------|--------|-------------|
| `by_class` | `$unwind` → `$group` → `$sort` | Répartition par type de déchet |
| `timeline` | `$group` par date → `$sort` | Activité dans le temps |
| `top_media` | `$sort` → `$limit` → `$project` | Images les plus chargées |
| `alerts_breakdown` | `$group` par règle/sévérité | Distribution des alertes |
| `confidence_distribution` | `$unwind` → `$bucket` | Histogramme de confiance |
| `class_metrics` | `$unwind` → `$group` avec `$avg`, `$min`, `$max`, `$stdDevPop` | Statistiques par classe |
| `heatmap` | `$unwind` → `$group` par date et classe | Carte de chaleur |
| `hourly` | `$group` par heure | Rythme d'activité |

---

## 5. Index

| Collection | Index | Type | But |
|------------|-------|------|-----|
| `frame_events` | `event_id` | Unique | Anti-doublons N1 |
| `frame_events` | `media_id` | Simple | Recherche par image |
| `frame_events` | `processed_at` | Descendant | Tri chronologique |
| `frame_events` | `detections.class` | Simple | Filtre par classe |
| `frame_events` | `model_version` | Simple | Filtre par modèle |
| `annotations` | `media_id` | Unique | Anti-doublons |
| `processing_logs` | `timestamp` | Descendant | Tri chronologique |
| `processing_logs` | `level` | Simple | Filtre par niveau |
| `quarantine` | `quarantined_at` | Descendant | Tri chronologique |
| `alerts` | `alert_id` | Unique | Anti-doublons |
| `alerts` | `event_id` | Simple | Jointure avec événements |
| `alerts` | `status` | Simple | Filtre par statut |
| `alerts` | `created_at` | Descendant | Tri chronologique |

---

## 6. Sauvegarde et restauration

### Via l'API

- `POST /admin/backup` → exporte toutes les collections en JSONL dans `backups/<horodatage>/`
- `POST /admin/restore?path=<dossier>` → restaure depuis un dossier de sauvegarde

### Via le script CLI

```bash
python -m scripts.backup_mongo backup                           # sauvegarde
python -m scripts.backup_mongo restore backups/20261120_101500  # restauration
```

### Format de sauvegarde

Chaque collection produit un fichier `<collection>.jsonl` (une ligne JSON par document). Les dates et ObjectId sont sérialisés en chaînes ISO-8601 et hex.

---

## 7. Migration de schéma

La commande `POST /admin/migrate-schema` fait évoluer les documents de `schema_version: 1` vers `schema_version: 2` en ajoutant les champs :
- `batch_id`, `media_type`, `frame_index`, `alert_sent`, `schema_version`, `deleted`, `deleted_at`

Cette migration est idempotente : les documents déjà en version 2 sont ignorés.
