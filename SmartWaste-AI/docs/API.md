# Documentation de l'API SmartWaste AI

Base : `http://localhost:8000` — documentation interactive (Swagger) : `/docs`. Format : JSON, dates ISO-8601 (UTC).

---

## Authentification

Les routes d'administration nécessitent un token Bearer (`Authorization: Bearer <token>`).

| Méthode | Route | Description |
|---------|-------|-------------|
| `GET` | `/auth/status` | L'authentification est-elle configurée ? → `{configured: bool}` |
| `POST` | `/auth/login` | `{username, password}` → `{access_token, user: {username, role}}` |
| `GET` | `/auth/me` | Profil de l'utilisateur connecté (**Admin**) |
| `POST` | `/auth/logout` | Révocation du token (**Admin**) |

---

## Contrat d'événement (YOLO → NoSQL)

```json
{
  "event_id": "EVT_001",
  "media_id": "IMG_001",
  "model_version": "YOLO_v1",
  "processed_at": "2026-11-19T10:30:00",
  "detections": [
    {"detection_id": "DET_001", "class": "plastic", "confidence": 0.92,
     "bbox": {"x": 120, "y": 80, "width": 200, "height": 150}}
  ]
}
```

Classes valides : `plastic`, `paper`, `metal`, `glass`, `other` · `confidence` dans [0, 1] · `bbox` : `x, y >= 0`, `width, height > 0` ·
`detection_id` unique dans l'événement.

---

## Événements

| Méthode | Route | Auth | Description |
|---------|-------|------|-------------|
| `POST` | `/events` | — | Importe un événement. `201 inserted` / `201 duplicate` (idempotent) / `422` + quarantaine |
| `POST` | `/events/bulk` | — | Liste → `{inserted, duplicate, quarantined, total}` |
| `GET` | `/events` | — | Historique filtré (voir ci-dessous) |
| `GET` | `/events/{event_id}` | — | Détail · `404` si absent |
| `PATCH` | `/events/{event_id}/review` | Admin | Revue humaine (N3) |
| `DELETE` | `/events/{event_id}` | Admin | Suppression (N4) |

**Filtres** de `GET /events` et `GET /export/events.csv` : `class`, `min_confidence`, `media_id`, `model_version`, `date_from`, `date_to`,
`alert_only` ; pagination `skip`, `limit` (≤ 500), `order=asc|desc`. `class` et `min_confidence` portent sur **la même détection**.

---

## Annotations (référence TACO)

| Méthode | Route | Auth | Description |
|---------|-------|------|-------------|
| `POST` | `/annotations` | Admin | Créer (`409` si `media_id` existe déjà) |
| `GET` | `/annotations` | — | Liste (`class`, `skip`, `limit`) |
| `GET` | `/annotations/{media_id}` | — | Détail |
| `PUT` | `/annotations/{media_id}` | Admin | Modifier |
| `DELETE` | `/annotations/{media_id}` | Admin | Supprimer |

---

## Alertes

| Méthode | Route | Auth | Description |
|---------|-------|------|-------------|
| `GET` | `/alerts` | — | Liste (`status`, `severity`, `rule`, `media_id`, `skip`, `limit`) |
| `PATCH` | `/alerts/{alert_id}/ack` | Admin | Acquitter → statut `acquittée` |
| `PATCH` | `/alerts/{alert_id}/status` | Admin | Changer le statut (`{status, reviewed_by}`) |
| `POST` | `/alerts/ack-all` | Admin | Acquitter toutes les alertes `nouvelle` |

Statuts valides : `nouvelle`, `acquittée`, `faux_positif` (ou alias EN : `open`, `acknowledged`, `false_positive`).

---

## Statistiques & Agrégations

| Route | Description | Opération CDC |
|-------|-------------|---------------|
| `/stats/summary` | Résumé global (événements, alertes, quarantaine) | — |
| `/stats/by-class` | Répartition par classe | N5 partiel |
| `/stats/n5-by-class-model` | Par classe **et** version du modèle | **N5** ($unwind + $group) |
| `/stats/n6-confidence-buckets` | Histogramme des niveaux de confiance | **N6** ($bucket) |
| `/stats/timeline` | Activité par jour | — |
| `/stats/top-media?limit=` | Images les plus chargées | — |
| `/stats/alerts` | Distribution alertes par règle/sévérité | — |
| `/stats/confidence-distribution` | Histogramme empilé par classe | — |
| `/stats/class-metrics` | Statistiques détaillées par classe (avg, std, min, max) | — |
| `/stats/heatmap` | Carte de chaleur (jour × classe) | — |
| `/stats/hourly` | Rythme d'activité par heure | — |
| `/stats/detections-per-event` | Distribution du nombre d'objets par image | — |
| `/stats/model-versions` | Comparaison des versions du modèle | — |
| `/stats/annotations` | Statistiques des annotations TACO | — |
| `/stats/consistency` | Cohérence annotations / prédictions | — |
| `/stats/detections-sample` | Échantillon de détections pour l'EDA | — |

Filtres communs : `date_from`, `date_to` (ISO-8601).

---

## Export CSV

| Route | Description |
|-------|-------------|
| `/export/events.csv` | Une ligne par détection, mêmes filtres que `GET /events` |
| `/export/alerts.csv` | Une ligne par alerte, filtre `status` |

Format : UTF-8 avec BOM (ouverture directe dans Excel).

---

## IA & Détection

| Méthode | Route | Description |
|---------|-------|-------------|
| `GET` | `/model` | État du modèle (`mock: true` = simulation) |
| `GET` | `/model/metrics` | Métriques d'évaluation (demo ou `ai/models/metrics.json`) |
| `POST` | `/predict` | `multipart/form-data` : `file` (image ≤ 15 Mo), `media_id`, `batch_id`, `media_type`, `frame_index` |

---

## Administration

| Méthode | Route | Auth | Description |
|---------|-------|------|-------------|
| `GET` | `/health` | — | État de l'API et de MongoDB (`503` si indisponible) |
| `GET` | `/config` | — | Configuration publique |
| `GET` | `/quarantine` | Admin | Documents rejetés (`status=pending|retried|discarded`) |
| `POST` | `/quarantine/{id}/retry` | Admin | Rejouer un document |
| `POST` | `/quarantine/{id}/discard` | Admin | Rejeter définitivement |
| `GET` | `/logs` | Admin | Journal de traitement (`level`, `batch_id`, `limit`) |
| `POST` | `/admin/backup` | Admin | Sauvegarde JSONL dans `backups/<horodatage>/` |
| `POST` | `/admin/restore` | Admin | Restauration (`path`, `drop`) |
| `POST` | `/admin/migrate-schema` | Admin | Migration v1 → v2 |
| `POST` | `/admin/simulate` | Admin | Injection de flux en direct (`n`) |
| `POST` | `/admin/seed` | Admin | Chargement données de démo (`n`) |

---

## Intégration NoSQL / SQL

| Route | Description |
|-------|-------------|
| `/integration/status` | État de la frontière SQL (activée/désactivée) |
| `/integration/reconcile` | Contrôle de cohérence NoSQL |
| `/integration/contract` | Contrat d'échange JSON documenté |

---

## Codes d'erreur

| Code | Signification |
|------|---------------|
| `200` | Succès |
| `201` | Créé (insertion ou doublon idempotent) |
| `401` | Token manquant ou invalide |
| `403` | Droits insuffisants |
| `404` | Ressource introuvable |
| `409` | Conflit (doublon annotation) |
| `413` | Image trop volumineuse (> 15 Mo) |
| `415` | Type de fichier non supporté |
| `422` | Données invalides (détail dans le corps) |
| `503` | MongoDB indisponible |
| `500` | Erreur interne (journalisée) |
