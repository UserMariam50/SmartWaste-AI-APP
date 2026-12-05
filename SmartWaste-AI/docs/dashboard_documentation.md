# Documentation Dashboard — SmartWaste AI

## 1. Technologies

| Technologie | Version | Rôle |
|-------------|---------|------|
| Streamlit | ≥ 1.67 | Framework d'interface web |
| Plotly | ≥ 5.20 | Graphiques interactifs |
| Pandas | ≥ 2.0 | Manipulation de données |
| Pillow | ≥ 10.0 | Annotation d'images (boîtes de détection) |
| Requests | ≥ 2.31 | Appels à l'API FastAPI |

---

## 2. Architecture

```
dashboard/
├── app.py              ← Application multi-pages + sidebar
├── sw_ui/              ← Composants partagés
│   ├── theme.py        ← Thème CSS, palette, fonctions KPI/section/plot
│   ├── api.py          ← Client API avec cache, auth Bearer, gestion d'erreurs
│   ├── auth.py         ← Composants de session admin (login card, is_admin)
│   └── common.py       ← Sélecteur de période, utilitaires de date
└── views/              ← 7 pages
    ├── overview.py     ← Vue d'ensemble
    ├── model.py        ← Modèle IA & Data Science
    ├── alerts.py       ← Centre d'alertes
    ├── history.py      ← Historique & export
    ├── quality.py      ← Qualité des données
    ├── detect.py       ← Détection d'image
    └── admin.py        ← Administration
```

---

## 3. Thème et design

Le thème est défini dans `dashboard/sw_ui/theme.py` et `.streamlit/config.toml`.

### Palette de couleurs

| Rôle | Couleur | Hex |
|------|---------|-----|
| Texte principal | Slate dark | `#1e293b` |
| Texte secondaire | Muted | `#64748b` |
| Fond de page | Light gray | `#f8fafc` |
| Cartes | White | `#ffffff` |
| Accent principal | Emerald | `#059669` |
| Accent secondaire | Teal | `#0d9488` |
| Information | Sky | `#0284c7` |
| Avertissement | Amber | `#d97706` |
| Erreur / critique | Rose | `#e11d48` |

### Couleurs des classes de déchets

| Classe | Hex |
|--------|-----|
| Plastique | `#2563eb` |
| Papier | `#d97706` |
| Métal | `#64748b` |
| Verre | `#059669` |
| Autre | `#7c3aed` |

### Composants CSS

| Composant | Description |
|-----------|-------------|
| `page_header(title, subtitle)` | En-tête de page sobre avec bordure inférieure |
| `section(title, subtitle)` | Titre de section avec sous-titre gris |
| `kpi(col, label, value, sub, color)` | Carte KPI avec bordure supérieure colorée |
| `class_card(col, cls, count, sub)` | Carte de classe avec bordure latérale |
| `plot(fig, key, height, legend)` | Graphique Plotly avec style cohérent |
| `empty(msg)` | Message informatif quand aucune donnée |

### Sidebar

- Fond : slate dark (`#1e293b`)
- Logo : bloc emerald avec initiales "SW"
- Navigation : liens avec fond emerald pour la page active
- Indicateur API : pastille verte/rouge
- Bloc authentification : connexion/déconnexion admin
- Toggle temps réel (5 s)

---

## 4. Pages

### Vue d'ensemble (`views/overview.py`)

**Contenu** :
- 6 KPI : images analysées, objets détectés, confiance moyenne, taux d'alerte, alertes ouvertes, quarantaine
- Cartes de répartition par classe de déchet
- Graphique donut (part de chaque classe)
- Courbe d'activité dans le temps (objets + images)
- Jauge de santé du modèle
- Carte de chaleur (jour × classe)
- Histogramme d'activité par heure
- Top 8 images les plus chargées
- Alertes par règle
- Flux en direct (mise à jour auto si activé)

**Sélecteur de période** : 7 jours / 14 jours / 30 jours / Tout.

### Modèle IA (`views/model.py`)

3 onglets :

**Évaluation** :
- KPI : mAP@50, mAP@50-95, précision, rappel, F1-score
- Comparaison nano vs small (barres groupées)
- Profil radar
- AP@50 par classe
- Compromis vitesse/précision (bulle)

> Les métriques sont des valeurs de **démonstration** tant que `ai/models/metrics.json` n'existe pas (bandeau d'avertissement).

**Production** :
- Distribution des scores de confiance (histogramme empilé)
- Confiance par classe (moyenne ± écart-type)
- Tableau de bord détaillé par classe
- Objets par image avec seuil d'alerte
- Comparaison des versions du modèle

**Exploration (EDA)** :
- Boîtes à moustaches de la confiance
- Scatter confiance vs taille de l'objet
- Évolution quotidienne de la confiance (détection de dérive)
- Forme des boîtes (largeur × hauteur)
- Matrice de corrélation
- Données brutes (expandable)

### Alertes (`views/alerts.py`)

- 4 KPI par sévérité (ouvertes, critiques, avertissements, informations)
- Graphique temporel des alertes
- Règles actives (configurables dans `.env`)
- Distribution par règle (donut)
- Liste filtrable (statut, sévérité, règle)
- Boutons acquitter / faux positif (Admin requis)
- Export CSV des alertes filtrées

**Statuts** : `nouvelle` → `acquittée` ou `faux_positif`.

### Historique (`views/history.py`)

- Filtres : classe, confiance minimale, media_id, alerte, dates, tri
- Pagination configurable (10/25/50/100 lignes)
- Tableau avec sélection de ligne
- Détail de l'événement sélectionné :
  - Visualisation des boîtes de détection (canvas Plotly)
  - Tableau des objets détectés
  - Document JSON (contrat d'échange)
- Export CSV avec les filtres appliqués

### Qualité (`views/quality.py`)

3 onglets :

**Cohérence & distributions** :
- KPI : documents valides, quarantaine, annotations TACO, couverture, incohérences
- Comparaison annotations vs prédictions (barres groupées)
- Contrôles de cohérence (images sans annotation, annotations jamais traitées)

**Quarantaine** (Admin requis) :
- Liste des documents rejetés
- Raison du rejet
- Document original (expandable)
- Bouton rejouer

**Journal de traitement** (Admin requis) :
- Distribution par niveau de log (donut)
- Tableau filtrable par niveau

### Détection (`views/detect.py`)

- Upload d'image (JPG, PNG) ou image d'essai générée
- Lancement de la détection YOLO (ou simulation)
- Affichage de l'image annotée avec boîtes
- 3 KPI : objets détectés, confiance moyenne, alertes
- Graphiques par classe et par objet
- Avertissement clair en mode simulation

### Administration (`views/admin.py`)

Accès réservé aux administrateurs (formulaire de connexion).

3 onglets :

**Données & sauvegarde** :
- Chargement de données de démonstration (10–500 événements)
- Simulation de flux en direct (1–50 images)
- Sauvegarde MongoDB (export JSONL)

**Intégration** :
- Contrat d'échange JSON documenté
- Test d'un document unitaire
- Import en masse (fichier .json ou .jsonl)

**Configuration** :
- Règles d'alerte (JSON)
- Configuration du modèle
- Lien vers Swagger

---

## 5. Client API (`sw_ui/api.py`)

| Fonction | Description |
|----------|-------------|
| `get(path, params)` | GET avec cache TTL 4s, gestion 401/erreurs |
| `get_bytes(path, params)` | GET binaire (export CSV) |
| `send(method, path, **kwargs)` | POST/PATCH/DELETE avec token Bearer, vide le cache |
| `login_admin(username, password)` | Connexion → stocke le token en session |
| `logout_admin()` | Déconnexion → supprime le token, appelle `/auth/logout` |

Le token Bearer est automatiquement injecté dans toutes les requêtes si l'admin est connecté.

---

## 6. Authentification Dashboard (`sw_ui/auth.py`)

| Fonction | Description |
|----------|-------------|
| `is_admin()` | Vérifie si un token admin est en session |
| `current_user()` | Retourne le profil de l'admin connecté |
| `render_login_card(key, title)` | Affiche un formulaire de connexion, retourne `True` si authentifié |

Les pages protégées (Admin, Quarantaine, Logs) utilisent `render_login_card()` comme porte d'entrée.

---

## 7. Export CSV

Deux exports sont disponibles :

| Export | Route API | Bouton Dashboard | Contenu |
|--------|-----------|-----------------|---------|
| Événements | `/export/events.csv` | Page Historique | Une ligne par détection, filtres appliqués |
| Alertes | `/export/alerts.csv` | Page Alertes | Une ligne par alerte, filtre par statut |

Format : UTF-8 avec BOM pour ouverture directe dans Excel. Les colonnes reprennent les champs du contrat JSON.

---

## 8. Lancement

```bash
# Prérequis : l'API doit tourner sur http://localhost:8000
streamlit run dashboard/app.py
```

L'URL par défaut est `http://localhost:8501`. L'URL de l'API est configurable dans la sidebar (expandable "Connexion API").
