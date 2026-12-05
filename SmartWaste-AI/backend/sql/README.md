# Module Backend SQL (PostgreSQL)

Ce module matérialise la séparation explicite entre la couche **NoSQL (MongoDB)** dans `backend/nosql/` et la couche **SQL (PostgreSQL)** dans `backend/sql/`.

- **Statut actuel** : non connecté (`SQL_ENABLED=false`), aucune requête PostgreSQL exécutée.
- **Rôle** : fournir un contrat d'interface (`SQLRepositoryPort` dans `contract.py`) et un rapport de réconciliation préparé pour l'intégration future avec PostgreSQL.
