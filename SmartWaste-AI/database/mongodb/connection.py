"""Connexion centralisee MongoDB, initialisation des collections, validation et index (CDC Section 8)."""
import logging

from pymongo import ASCENDING, DESCENDING
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from backend import config
from backend.nosql.mongo_schemas import VALIDATORS

logger = logging.getLogger("smartwaste.db")
_client = None


def get_client():
    global _client
    if _client is None:
        if config.MONGO_URI.startswith("mongomock://"):
            import mongomock

            _client = mongomock.MongoClient()
        else:
            from pymongo import MongoClient

            _client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000)
    return _client


def get_write_concern() -> WriteConcern:
    """Retourne le WriteConcern configure (CDC Section 8.4)."""
    raw = config.MONGO_WRITE_CONCERN.strip()
    w: int | str = int(raw) if raw.isdigit() else raw
    return WriteConcern(w=w)


def get_read_concern() -> ReadConcern:
    """Retourne le ReadConcern configure (CDC Section 8.4)."""
    return ReadConcern(level=config.MONGO_READ_CONCERN.strip())


def get_db():
    return get_client()[config.MONGO_DB]


def get_concern_info() -> dict:
    """Expose les garanties d'ecriture/lecture configurees."""
    return {
        "database": config.MONGO_DB,
        "mode": "mongomock (memoire)" if config.MONGO_URI.startswith("mongomock") else "MongoDB",
        "write_concern": config.MONGO_WRITE_CONCERN,
        "read_concern": config.MONGO_READ_CONCERN,
    }


def init_db(db=None):
    """Cree les collections avec validation $jsonSchema + index (idempotent)."""
    db = db if db is not None else get_db()
    existing = set(db.list_collection_names())

    for name, schema in VALIDATORS.items():
        validator = {"$jsonSchema": schema}
        if name not in existing:
            try:
                db.create_collection(name, validator=validator, validationAction="error")
            except Exception:  # mongomock ne gere pas les validateurs serveur
                try:
                    db.create_collection(name)
                except Exception:
                    pass
        else:
            try:
                db.command("collMod", name, validator=validator, validationAction="error")
            except Exception:
                pass

    # --- Index CDC Section 8.4 + optimisation lectures ---
    db.annotations.create_index([("media_id", ASCENDING)], unique=True, name="uniq_media_id")
    db.annotations.create_index([("annotations.class", ASCENDING)], name="idx_ann_class")
    db.annotations.create_index([("split", ASCENDING), ("source_group", ASCENDING)], name="idx_ann_split_group")

    db.frame_events.create_index([("event_id", ASCENDING)], unique=True, name="uniq_event_id")
    db.frame_events.create_index([("media_id", ASCENDING), ("frame_index", ASCENDING)], name="idx_media_frame")
    db.frame_events.create_index([("batch_id", ASCENDING)], name="idx_batch_id")
    db.frame_events.create_index([("processed_at", DESCENDING)], name="idx_processed_at")
    db.frame_events.create_index([("detections.class", ASCENDING), ("processed_at", DESCENDING)], name="idx_class_date")
    db.frame_events.create_index([("alert_sent", ASCENDING)], name="idx_alert_sent")
    db.frame_events.create_index([("deleted", ASCENDING)], name="idx_deleted")

    db.alerts.create_index([("alert_id", ASCENDING)], unique=True, name="uniq_alert_id")
    db.alerts.create_index([("status", ASCENDING), ("created_at", DESCENDING)], name="idx_status_date")
    db.alerts.create_index([("media_id", ASCENDING), ("rule", ASCENDING)], name="idx_alert_media_rule")

    db.processing_logs.create_index([("timestamp", DESCENDING)], name="idx_log_ts")
    db.processing_logs.create_index([("batch_id", ASCENDING)], name="idx_log_batch")
    db.quarantine.create_index([("status", ASCENDING), ("quarantined_at", DESCENDING)], name="idx_q_status")

    db.revoked_tokens.create_index([("jti", ASCENDING)], unique=True, name="uniq_revoked_jti")
    try:
        db.revoked_tokens.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, name="ttl_revoked_exp")
    except Exception:
        pass

    logger.info("Base MongoDB '%s' initialisee (writeConcern=%s, readConcern=%s)",
                db.name, config.MONGO_WRITE_CONCERN, config.MONGO_READ_CONCERN)
    return db
