# Diagramme relationnel PostgreSQL

Image : [`er_diagram.png`](er_diagram.png) / [`er_diagram.svg`](er_diagram.svg) (source Graphviz : `er_diagram.dot`, régénération : `dot -Tpng -Gdpi=160 er_diagram.dot -o er_diagram.png`).

![Diagramme relationnel](er_diagram.png)

Version Mermaid (s'affiche directement sur GitHub) :

```mermaid
erDiagram
    waste_class   ||--o{ detection   : "classe"
    media         ||--o{ detection   : "contient"
    model_version ||--o{ detection   : "produit"
    import_batch  |o--o{ detection   : "regroupe"
    model_version |o--o{ import_batch : "utilisé par"
    detection     ||--o{ alert       : "déclenche"
    model_version ||--o{ eval_result : "évalué par"

    waste_class { smallint class_id PK  text label UK }
    media { integer media_id PK  text file_name UK  text media_type  integer width  integer height  text split  text source_group  integer nb_detections }
    model_version { integer model_version_id PK  text version UK  text architecture  timestamptz trained_at  jsonb params }
    import_batch { bigint batch_id PK  text source_name  text statut  integer model_version_id FK  text data_version }
    detection { bigint detection_id PK  text event_id  smallint rang  integer media_id FK  smallint class_id FK  integer model_version_id FK  bigint batch_id FK  numeric confidence  boolean alert_sent }
    alert { bigint alert_id PK  bigint detection_id FK  text alert_type  text statut }
    eval_result { bigint eval_id PK  integer model_version_id FK  text metric_name  double metric_value  text subset }
```

## Justification de la normalisation (3FN)

- Les **référentiels** (classes, versions de modèle) sont isolés : un libellé de classe ou un paramètre de modèle n'est stocké qu'une fois.
- **detection** ne contient que des faits propres à la détection (classe, confiance, horodatage). Média, modèle et lot sont des clés étrangères : aucune redondance, aucune anomalie de mise à jour.
- La **boîte englobante n'est pas stockée** en SQL (elle est dans MongoDB, qui fait foi) : pas de duplication entre moteurs.
- Dénormalisation assumée et contrôlée : `media.nb_detections` (compteur) est **recalculé** par la transaction `register_media_detections`, jamais incrémenté à la main, pour éviter les dérives.

## Cardinalités

| Relation | Cardinalité |
|---|---|
| waste_class → detection | 1 – 0..N |
| media → detection | 1 – 0..N |
| model_version → detection | 1 – 0..N |
| import_batch → detection | 0..1 – 0..N (une détection peut exister sans lot) |
| detection → alert | 1 – 0..N (au plus une alerte par type : `UNIQUE(detection_id, alert_type)`) |
| model_version → eval_result | 1 – 0..N |

## Écarts volontaires avec le texte du cahier des charges
- Statuts **sans accents** (`recu`, `valide`, `persiste`, `acquittee`) pour éviter les écarts d'encodage entre SQL, Python et MongoDB. À répercuter côté MongoDB / backend.
- `class_id` = indice de classe YOLO (0 plastic … 4 other) ; `media_id` = identifiant TACO de l'image.
