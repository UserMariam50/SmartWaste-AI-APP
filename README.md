# ♻️ SmartWaste AI
### Intelligent Waste Detection, Monitoring & Management Platform

SmartWaste AI is an intelligent waste management platform that combines **Artificial Intelligence, Computer Vision, Backend Engineering, NoSQL and SQL databases, and interactive data visualization**.

The project aims to provide an integrated solution for detecting and analyzing waste, managing collected data, monitoring environmental events, and supporting more efficient waste management through data-driven insights.

---

## 🌍 Project Overview

SmartWaste AI brings together several components into one platform:

- **AI & Computer Vision:** Waste detection using YOLO and the TACO dataset.
- **Backend API:** A FastAPI-based backend for data processing, event management, alerts, and system integration.
- **NoSQL Database:** MongoDB for flexible storage, validation, and management of detection events.
- **Relational Database:** PostgreSQL scripts and modules for structured data management, queries, transactions, and performance benchmarking.
- **Interactive Dashboard:** A Streamlit interface for monitoring, visualization, detection, and administration.

The platform is designed with a modular architecture to facilitate development, integration, testing, and future improvements.

---

## ✨ Key Features

### 1. AI-Powered Waste Detection
- Waste image processing and detection using YOLO.
- Dataset preparation and preprocessing using TACO.
- Model training, evaluation, and prediction.
- Detection confidence and bounding-box information.
- Support for simulated and real model inference.

### 2. Backend & API
- REST API developed with FastAPI.
- Event ingestion and management.
- Automatic alert generation.
- Data validation and quarantine management.
- Administrative authentication using JWT.
- Interactive API documentation with Swagger.

### 3. Database Management
- MongoDB collections and document validation.
- CRUD operations and aggregation pipelines.
- PostgreSQL relational schema and SQL queries.
- Indexing and query optimization.
- Transaction management and database maintenance.
- Data consistency and duplicate prevention.

### 4. Interactive Dashboard
The Streamlit dashboard provides seven main sections:

| Section | Description |
|---|---|
| Overview | KPIs, waste distribution, and activity monitoring |
| AI Model | Model metrics and performance exploration |
| Alerts | Alert monitoring and management |
| History | Detection history, filters, and pagination |
| Data Quality | Validation, duplicates, and quarantine |
| Detection | Image upload and waste detection |
| Administration | System configuration and management tools |

---

## 🏗️ System Architecture

```text
                 SMARTWASTE AI PLATFORM
                           |
          +----------------+----------------+
          |                |                |
      AI PIPELINE       BACKEND API      DASHBOARD
          |                |                |
       YOLO Model       FastAPI           Streamlit
          |                |                |
       TACO Dataset    Controllers       Visualization
          |            Services          Monitoring
          |            REST Routes       Administration
          |                |
          +----------------+
                           |
                  DATABASE LAYER
                           |
              +------------+------------+
              |                         |
           MongoDB                  PostgreSQL
           NoSQL                    Relational
              |                         |
         Documents                 Tables & SQL
         Aggregations              Transactions
         Validation                Indexes
```

---

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python, SQL, JavaScript |
| Artificial Intelligence | YOLO, Ultralytics |
| Dataset | TACO |
| Backend | FastAPI, Pydantic |
| Frontend / Dashboard | Streamlit |
| NoSQL Database | MongoDB |
| SQL Database | PostgreSQL |
| Authentication | JWT, PBKDF2 |
| Testing | Pytest, mongomock |
| Data Exploration | Jupyter Notebook |
| API Documentation | Swagger / OpenAPI |
| Version Control | Git, GitHub |

---

## 📂 Project Structure

```text
SmartWaste-AI/
│
├── ai/                  # AI pipeline and YOLO implementation
├── backend/             # FastAPI backend and business logic
├── dashboard/           # Streamlit dashboard
├── database/
│   ├── mongodb/         # MongoDB operations and scripts
│   └── postgresql/      # PostgreSQL implementation
├── notebooks/           # Data exploration and evaluation
├── scripts/             # Utility and database scripts
├── tests/               # Automated tests
├── docs/                # Technical documentation
│
├── .env.example         # Environment configuration template
├── requirements.txt     # Main Python dependencies
├── requirements-ai.txt  # AI dependencies
└── README.md
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
- pip
- Git

MongoDB can be simulated locally using `mongomock` for development and testing. A real MongoDB instance is required for persistent database storage.

### Installation

```bash
# Clone the repository
git clone https://github.com/UserMariam50/SmartWaste-AI-APP.git

# Navigate to the project
cd SmartWaste-AI-APP/SmartWaste-AI

# Create a virtual environment
python -m venv .venv

# Activate it (Windows)
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Configure Environment

```bash
# Copy the environment template
cp .env.example .env
```

Configure the required environment variables before running the application. Never commit credentials or secrets to GitHub.

### Run the Backend

```bash
python -m uvicorn backend.app:app --reload
```

Access the application:

- Web application: http://127.0.0.1:8000
- API documentation: http://127.0.0.1:8000/docs

For AI-specific dependencies and database configuration, consult the detailed project documentation.

---

## 🧪 Testing

Run the automated tests from the project root:

```bash
pytest -v
```

The test suite covers API functionality, MongoDB operations, data preparation, SQL-related operations, validation, and other core components.

---

## 📚 Documentation

Explore the technical documentation for more information:

- [API Documentation](docs/API.md)
- [Backend Documentation](docs/backend_documentation.md)
- [Dashboard Documentation](docs/dashboard_documentation.md)
- [MongoDB Documentation](docs/mongodb_documentation.md)
- [AI & Database Integration Guide](docs/GUIDE_MALAK.md)
- [PostgreSQL Documentation](docs/database/)

---

## 🔮 Future Improvements

Potential directions for further development include:

- Improving YOLO detection accuracy and model efficiency.
- Expanding waste classification capabilities.
- Integrating real-time video detection and tracking.
- Enhancing AI inference performance.
- Strengthening NoSQL and SQL integration.
- Adding advanced analytics and environmental insights.
- Exploring deployment and cloud infrastructure.

---

## 🤝 Contributors

Developed collaboratively as an academic and engineering project, bringing together artificial intelligence, software development, database engineering, and data visualization.

Contributions, suggestions, and feedback are welcome.

---

## 📄 License

Add the appropriate project license here before distributing or reusing the source code.

---

**SmartWaste AI — Turning Waste Data into Intelligent Insights.** ♻️
