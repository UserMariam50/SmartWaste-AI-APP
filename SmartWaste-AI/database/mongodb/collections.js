// Creation de la base smartwaste_db, des collections et des index (CDC Section 8)
// Usage : mongosh "mongodb://localhost:27017" database/mongodb/collections.js
//         (puis validation.js pour appliquer les regles de validation)

const dbName = "smartwaste_db";
const database = db.getSiblingDB(dbName);

["annotations", "frame_events", "alerts", "processing_logs", "quarantine"].forEach((name) => {
  if (!database.getCollectionNames().includes(name)) {
    database.createCollection(name);
    print(`+ collection creee : ${name}`);
  } else {
    print(`= collection existante : ${name}`);
  }
});

// ---- Index CDC Section 8.4 ----
database.annotations.createIndex({ media_id: 1 }, { unique: true, name: "uniq_media_id" });
database.annotations.createIndex({ "annotations.class": 1 }, { name: "idx_ann_class" });
database.annotations.createIndex({ split: 1, source_group: 1 }, { name: "idx_ann_split_group" });

database.frame_events.createIndex({ event_id: 1 }, { unique: true, name: "uniq_event_id" });
database.frame_events.createIndex({ media_id: 1, frame_index: 1 }, { name: "idx_media_frame" });
database.frame_events.createIndex({ batch_id: 1 }, { name: "idx_batch_id" });
database.frame_events.createIndex({ processed_at: -1 }, { name: "idx_processed_at" });
database.frame_events.createIndex({ "detections.class": 1, processed_at: -1 }, { name: "idx_class_date" });
database.frame_events.createIndex({ alert_sent: 1 }, { name: "idx_alert_sent" });
database.frame_events.createIndex({ deleted: 1 }, { name: "idx_deleted" });

database.alerts.createIndex({ alert_id: 1 }, { unique: true, name: "uniq_alert_id" });
database.alerts.createIndex({ status: 1, created_at: -1 }, { name: "idx_status_date" });
database.alerts.createIndex({ media_id: 1, rule: 1 }, { name: "idx_alert_media_rule" });

database.processing_logs.createIndex({ timestamp: -1 }, { name: "idx_log_ts" });
database.processing_logs.createIndex({ batch_id: 1 }, { name: "idx_log_batch" });

database.quarantine.createIndex({ status: 1, quarantined_at: -1 }, { name: "idx_q_status" });

print("Collections et index prets dans la base '" + dbName + "'.");
