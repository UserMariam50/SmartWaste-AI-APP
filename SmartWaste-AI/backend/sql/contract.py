"""Contrat d'interface SQL <-> NoSQL (CDC Section 9) — Module SQL."""
from typing import Protocol

from .. import config


class SQLRepositoryPort(Protocol):
    """Interface que la couche PostgreSQL implementera lors de l'integration."""

    def is_connected(self) -> bool: ...

    def get_summary_counts(self) -> dict | None: ...

    def list_known_media_ids(self) -> set[str] | None: ...


class ReservedSQLGateway:
    """Passerelle par defaut tant que la base PostgreSQL n'est pas branchee."""

    owner = "Module SQL"

    def is_connected(self) -> bool:
        return bool(config.SQL_ENABLED)

    def status(self) -> dict:
        return {
            "sql_enabled": bool(config.SQL_ENABLED),
            "connected": False,
            "owner": self.owner,
            "status": "sql_disabled",
            "shared_keys": ["media_id", "event_id", "detection_id", "batch_id"],
            "note": "Module PostgreSQL desactive ; aucune connexion SQL active.",
        }

    def get_summary_counts(self) -> dict | None:
        return None

    def list_known_media_ids(self) -> set[str] | None:
        return None


sql_gateway = ReservedSQLGateway()


def reconciliation_report(db, gateway: ReservedSQLGateway = sql_gateway) -> dict:
    """Prepare le controle de rapprochement NoSQL <-> SQL (CDC Section 9.3)."""
    active = {"deleted": {"$ne": True}}
    nosql_events = db.frame_events.count_documents(active)
    nosql_media = set(db.frame_events.distinct("media_id", active))
    nosql_alerts = db.alerts.count_documents({})
    nosql_annotations = set(db.annotations.distinct("media_id"))

    sql_counts = gateway.get_summary_counts()
    sql_media = gateway.list_known_media_ids()

    return {
        "sql_bridge": gateway.status(),
        "nosql": {
            "events": nosql_events,
            "distinct_media": len(nosql_media),
            "annotations": len(nosql_annotations),
            "alerts": nosql_alerts,
            "quarantined_pending": db.quarantine.count_documents({"status": "pending"}),
        },
        "reconciliation": {
            "mode": "nosql_only_until_sql_connected" if sql_counts is None else "hybrid",
            "events_without_annotation": len(nosql_media - nosql_annotations),
            "sql_vs_nosql_delta": None if sql_counts is None else {
                "events_delta": nosql_events - sql_counts.get("events", 0),
                "alerts_delta": nosql_alerts - sql_counts.get("alerts", 0),
                "unknown_media_in_sql": sorted(nosql_media - (sql_media or set()))[:50],
            },
        },
    }
