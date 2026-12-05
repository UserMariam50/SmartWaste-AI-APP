"""Sauvegarde / restauration :
    python -m scripts.backup_mongo backup
    python -m scripts.backup_mongo restore backups/20261120_101500
"""
import json
import sys

from backend.db import get_db
from backend.services import backup_service

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("backup", "restore"):
        sys.exit(__doc__)
    db = get_db()
    if sys.argv[1] == "backup":
        print(json.dumps(backup_service.backup(db), indent=2))
    else:
        if len(sys.argv) < 3:
            sys.exit("Indiquer le dossier de sauvegarde a restaurer")
        print(json.dumps(backup_service.restore(db, sys.argv[2]), indent=2))
