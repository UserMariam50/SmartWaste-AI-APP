"""Utilitaire CLI pour generer un hash PBKDF2-SHA256 a placer dans .env (ADMIN_PASSWORD_HASH).

Usage :
    python -m scripts.hash_password
    python -m scripts.hash_password "mon-mot-de-passe"
"""
import getpass
import sys

from backend.services.auth_service import hash_password

if __name__ == "__main__":
    pwd = sys.argv[1] if len(sys.argv) > 1 else getpass.getpass("Mot de passe Admin : ")
    if not pwd:
        sys.exit("Mot de passe vide refuse.")
    print(f"ADMIN_PASSWORD_HASH={hash_password(pwd)}")
