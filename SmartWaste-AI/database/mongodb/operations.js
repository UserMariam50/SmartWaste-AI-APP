// Operations N1 a N7 conformes au Cahier des Charges (CDC Section 8.3 & 8.4)
// Usage : mongosh "mongodb://localhost:27017" database/mongodb/operations.js

const database = db.getSiblingDB("smartwaste_db");

// ===== N1 - Insertion idempotente d'un evenement (upsert par event_id) =====
database.frame_events.updateOne(
  { _id: "EVT_DEMO_1" },
  {
    $setOnInsert: {
      _id: "EVT_DEMO_1",
      event_id: "EVT_DEMO_1",
      batch_id: "BATCH_DEMO_1",
      media_id: "IMG_DEMO_1",
      media_type: "image",
      frame_index: 0,
      model_version: "YOLO_v1",
      processed_at: new Date(),
      detection_count: 1,
      alert_sent: true,
      alert_triggered: true,
      schema_version: 2,
      deleted: false,
      ingested_at: new Date(),
      detections: [
        {
          detection_id: "DET_DEMO_1",
          class: "plastic",
          confidence: NumberDouble(0.92),
          bbox: { x: 120, y: 80, width: 200, height: 150 },
        },
      ],
    },
  },
  { upsert: true }
);

// ===== N2 - Lecture filtree par media, classe ou seuil de confiance =====
printjson(
  database.frame_events
    .find(
      {
        deleted: { $ne: true },
        media_id: "IMG_DEMO_1",
        detections: { $elemMatch: { class: "plastic", confidence: { $gte: 0.5 } } },
      },
      { _id: 0, event_id: 1, media_id: 1, frame_index: 1, processed_at: 1 }
    )
    .sort({ processed_at: -1 })
    .limit(10)
    .toArray()
);

// ===== N3 - Ajout d'une correction ou d'une revue humaine sur un evenement =====
database.frame_events.updateOne(
  { event_id: "EVT_DEMO_1", deleted: { $ne: true } },
  {
    $set: {
      review: {
        reviewer: "mariem_admin",
        status: "validated",
        comment: "Plastique confirme visuellement",
        corrected_class: null,
        reviewed_at: new Date(),
      },
    },
  }
);

// ===== N4 - Suppression logique (ou physique sur jeu de test isole) =====
database.frame_events.updateOne(
  { event_id: "EVT_DEMO_1" },
  { $set: { deleted: true, deleted_at: new Date(), deleted_by: "test_script" } }
);
// Suppression physique sur jeu de test isole uniquement :
// database.frame_events.deleteOne({ event_id: "EVT_DEMO_TEST_ISOLATED" });

// ===== N5 - Nombre de detections par classe et par version du modele ($unwind + $group) =====
printjson(
  database.frame_events
    .aggregate([
      { $match: { deleted: { $ne: true } } },
      { $unwind: "$detections" },
      {
        $group: {
          _id: { class: "$detections.class", model_version: "$model_version" },
          count: { $sum: 1 },
          avg_confidence: { $avg: "$detections.confidence" },
        },
      },
      { $sort: { "_id.model_version": 1, count: -1 } },
    ])
    .toArray()
);

// ===== N6 - Histogramme des niveaux de confiance ($bucket) =====
printjson(
  database.frame_events
    .aggregate([
      { $match: { deleted: { $ne: true } } },
      { $unwind: "$detections" },
      {
        $bucket: {
          groupBy: "$detections.confidence",
          boundaries: [0.0, 0.2, 0.4, 0.6, 0.8, 1.01],
          default: "other",
          output: { count: { $sum: 1 }, avg_confidence: { $avg: "$detections.confidence" } },
        },
      },
    ])
    .toArray()
);

// ===== N7 - Evenements contenant au moins une detection de confiance >= 0.8 ($elemMatch) =====
printjson(
  database.frame_events
    .find(
      { deleted: { $ne: true }, detections: { $elemMatch: { confidence: { $gte: 0.8 } } } },
      { _id: 0, event_id: 1, media_id: 1, detections: 1 }
    )
    .sort({ processed_at: -1 })
    .limit(10)
    .toArray()
);
