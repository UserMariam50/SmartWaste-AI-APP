"""Point d'acces retrocompatible vers database.mongodb.connection."""
from database.mongodb.connection import (
    get_client,
    get_concern_info,
    get_db,
    get_read_concern,
    get_write_concern,
    init_db,
)

__all__ = [
    "get_client",
    "get_concern_info",
    "get_db",
    "get_read_concern",
    "get_write_concern",
    "init_db",
]
