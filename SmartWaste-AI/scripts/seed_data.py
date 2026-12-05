"""Charge des donnees de demonstration :  python -m scripts.seed_data [nb_evenements]"""
import sys

from backend.db import get_db, init_db
from backend.services import log_service, seed_service

if __name__ == "__main__":
    log_service.setup_logging()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    db = init_db(get_db())
    print(seed_service.seed(db, n))
