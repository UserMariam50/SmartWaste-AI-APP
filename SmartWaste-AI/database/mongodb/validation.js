// Regles de validation $jsonSchema (equivalent de backend/nosql/mongo_schemas.py - CDC Section 8.2)
// Usage : mongosh "mongodb://localhost:27017" database/mongodb/validation.js

const database = db.getSiblingDB("smartwaste_db");
const CLASSES = ["plastic", "glass", "metal", "paper", "other"];

const bbox = {
  bsonType: "object",
  required: ["x", "y", "width", "height"],
  properties: {
    x: { bsonType: "number", minimum: 0 },
    y: { bsonType: "number", minimum: 0 },
    width: { bsonType: "number", exclusiveMinimum: 0 },
    height: { bsonType: "number", exclusiveMinimum: 0 },
  },
};
const cls = { bsonType: "string", enum: CLASSES };

const validators = {
  annotations: {
    bsonType: "object",
    required: ["media_id", "filename", "width", "height", "annotations", "schema_version", "created_at"],
    properties: {
      media_id: { bsonType: "string", minLength: 1 },
      filename: { bsonType: "string" },
      width: { bsonType: "int", minimum: 1 },
      height: { bsonType: "int", minimum: 1 },
      split: { enum: ["train", "val", "test"] },
      source_group: { bsonType: "string" },
      source: { bsonType: "string" },
      schema_version: { bsonType: "int", minimum: 1 },
      annotations: {
        bsonType: "array",
        items: {
          bsonType: "object",
          required: ["class", "bbox"],
          properties: {
            category_id: { bsonType: ["int", "long", "null"] },
            original_category: { bsonType: ["string", "null"] },
            class: cls,
            bbox: bbox,
          },
        },
      },
      created_at: { bsonType: "date" },
    },
  },
  frame_events: {
    bsonType: "object",
    required: [
      "event_id", "batch_id", "media_id", "frame_index", "model_version",
      "processed_at", "detections", "detection_count", "alert_sent",
      "alert_triggered", "schema_version", "ingested_at",
    ],
    properties: {
      event_id: { bsonType: "string", minLength: 1 },
      batch_id: { bsonType: "string", minLength: 1 },
      media_id: { bsonType: "string", minLength: 1 },
      media_type: { enum: ["image", "video"] },
      frame_index: { bsonType: "int", minimum: 0 },
      model_version: { bsonType: "string" },
      processed_at: { bsonType: "date" },
      detection_count: { bsonType: "int", minimum: 0 },
      alert_sent: { bsonType: "bool" },
      alert_triggered: { bsonType: "bool" },
      schema_version: { bsonType: "int", minimum: 1 },
      deleted: { bsonType: "bool" },
      deleted_at: { bsonType: ["date", "null"] },
      review: { bsonType: ["object", "null"] },
      ingested_at: { bsonType: "date" },
      detections: {
        bsonType: "array",
        items: {
          bsonType: "object",
          required: ["detection_id", "class", "confidence", "bbox"],
          properties: {
            detection_id: { bsonType: "string", minLength: 1 },
            class: cls,
            confidence: { bsonType: "number", minimum: 0, maximum: 1 },
            bbox: bbox,
          },
        },
      },
    },
  },
  processing_logs: {
    bsonType: "object",
    required: ["level", "message", "timestamp"],
    properties: {
      level: { enum: ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] },
      message: { bsonType: "string" },
      batch_id: { bsonType: ["string", "null"] },
      step: { bsonType: ["string", "null"] },
      duration_ms: { bsonType: ["number", "null"] },
      errors: { bsonType: ["array", "null"] },
      context: { bsonType: "object" },
      timestamp: { bsonType: "date" },
    },
  },
  quarantine: {
    bsonType: "object",
    required: ["payload", "reason", "quarantined_at", "status"],
    properties: {
      payload: { bsonType: "object" },
      reason: { bsonType: "string" },
      source: { bsonType: "string" },
      batch_id: { bsonType: ["string", "null"] },
      quarantined_at: { bsonType: "date" },
      status: { enum: ["pending", "retried", "discarded"] },
    },
  },
  alerts: {
    bsonType: "object",
    required: ["alert_id", "event_id", "media_id", "rule", "severity", "message", "status", "created_at"],
    properties: {
      alert_id: { bsonType: "string" },
      event_id: { bsonType: "string" },
      media_id: { bsonType: "string" },
      batch_id: { bsonType: ["string", "null"] },
      rule: {
        enum: [
          "TARGET_CLASS_CONFIDENCE",
          "VIDEO_PERSISTENCE",
          "HIGH_DENSITY",
          "HAZARD_CLASS",
          "LOW_CONFIDENCE",
        ],
      },
      severity: { enum: ["info", "warning", "critical"] },
      message: { bsonType: "string" },
      status: { enum: ["nouvelle", "acquittée", "faux_positif"] },
      created_at: { bsonType: "date" },
      acknowledged_at: { bsonType: ["date", "null"] },
      updated_at: { bsonType: ["date", "null"] },
      reviewed_by: { bsonType: ["string", "null"] },
      comment: { bsonType: ["string", "null"] },
    },
  },
};

Object.entries(validators).forEach(([name, schema]) => {
  if (!database.getCollectionNames().includes(name)) database.createCollection(name);
  database.runCommand({
    collMod: name,
    validator: { $jsonSchema: schema },
    validationLevel: "strict",
    validationAction: "error",
  });
  print(`validation appliquee : ${name}`);
});

// ---- Test rapide T04 : ce document DOIT etre rejete (classe inconnue) ----
try {
  database.frame_events.insertOne({
    _id: "TEST_INVALID",
    event_id: "TEST_INVALID",
    batch_id: "BATCH_TEST",
    media_id: "IMG_T",
    frame_index: 0,
    model_version: "YOLO_v1",
    processed_at: new Date(),
    detection_count: 1,
    alert_sent: false,
    alert_triggered: false,
    schema_version: 2,
    ingested_at: new Date(),
    detections: [{
      detection_id: "D1",
      class: "banana",
      confidence: 0.9,
      bbox: { x: 1, y: 1, width: 5, height: 5 },
    }],
  });
  print("ERREUR : le document invalide a ete accepte !");
} catch (e) {
  print("OK - document invalide rejete : " + e.codeName);
}
