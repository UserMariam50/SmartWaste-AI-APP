"""Logs applicatifs : fichier + collection processing_logs (CDC Section 8.2)."""
import logging
import os

from .. import config
from ..timeutil import utcnow


def setup_logging() -> None:
    root = logging.getLogger("smartwaste")
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s - %(message)s")
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(sh)
    try:
        os.makedirs(os.path.dirname(config.LOG_FILE) or ".", exist_ok=True)
        fh = logging.FileHandler(config.LOG_FILE, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except OSError:
        pass


def log(
    db,
    level: str,
    message: str,
    batch_id: str | None = None,
    step: str | None = None,
    duration_ms: float | None = None,
    errors: list[str] | None = None,
    **context,
) -> None:
    """Ecrit dans le logger Python et dans processing_logs ; ne leve jamais d'exception."""
    level = level.upper()
    logging.getLogger("smartwaste").log(
        getattr(logging, level, logging.INFO), "%s %s", message, context or ""
    )
    try:
        db.processing_logs.insert_one(
            {
                "level": level,
                "message": message,
                "batch_id": batch_id,
                "step": step,
                "duration_ms": duration_ms,
                "errors": errors,
                "context": context,
                "timestamp": utcnow(),
            }
        )
    except Exception:
        logging.getLogger("smartwaste").exception("Echec ecriture log MongoDB")
