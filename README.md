<div align="center">
  <h1>🧬 AI Cohort Definition Refinement Assistant (CORA)</h1>
  <p><strong>Bridging the gap between clinical intent and computable EHR research queries using Agentic AI</strong></p>

  [![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/downloads/)
  [![React](https://img.shields.io/badge/React-18+-61dafb.svg)](https://react.dev/)
  [![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-purple.svg)](https://www.langchain.com/langgraph)
  [![GCP Cloud Run](https://img.shields.io/badge/Deployment-GCP_Cloud_Run-4285F4.svg)](#cloud-deployment)
</div>

<br/>

## 🏥 Clinical Significance & Project Description

Defining patient cohorts for clinical research (e.g., for clinical trials, retrospective studies) is a notoriously complex process. Researchers often describe their intended populations in natural language, but translating these descriptions into structured, codifiable criteria (like i2b2 or OMOP) requires deep terminological expertise and an intimate understanding of the underlying Electronic Health Record (EHR) data distributions.

CORA turns natural-language definitions into reviewed cohort criteria, checks
for exact concepts in the local OMOP catalog, and reports what needs verification
before the cohort can be evaluated in the underlying EHR data.

## System Architecture

LangGraph runs the review and catalog stages. Flask streams progress and results
to the React frontend.

```mermaid
flowchart LR
    Inference["1. Review interpretation"] --> Expansion["2. Review criteria and sources"]
    Expansion --> Draft["3. Approve draft and search terms"]
    Draft --> Grounding["4. Find exact catalog concepts"]
    Catalog[("OMOP catalog")] --> Grounding
    Grounding --> Codes["5. Attach vocabulary and ICD source codes"]
    Codes --> Verify["6. Verify catalog coverage"]
    Verify --> Readiness["7. Flag remaining checks"]
    Readiness --> Results["8. Show approved draft and evidence"]
```

CORA keeps eligibility rules and timing fixed after approval. Concept counts
describe recorded catalog coverage. Patient-level age, timing, overlap, and
cohort size require a query against the source OMOP data.

---

## 🚀 Quick Start (Local Development)

### Prerequisites
- Python 3.10+
- Node.js 20+
- API keys (Google GenAI or OpenAI)

### 1. Environment Setup
```env
# Create .env in root
GOOGLE_API_KEY=your_google_api_key
OPENAI_API_KEY=your_openai_api_key
```

### 2. Start the Backend
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r Backend/requirements.txt

# Start the Flask API and LLM Orchestrator
python3 Backend/app.py
```
*Backend runs on `http://localhost:5001`*

### 3. Start the Frontend
In a new terminal:
```bash
cd Frontend
npm install
npm run dev
```
*Frontend runs on `http://localhost:5173`*

---

## ☁️ Cloud Deployment (Google Cloud Run)

CORA can load the catalog from a mounted Google Cloud Storage bucket on **Google Cloud Run**.

For comprehensive, step-by-step deployment instructions, UI configurations, and Secret Manager strategies, see the **[GCP Deployment Guide](GCP_DEPLOYMENT.md)**.

### GCP Console "Cheat Sheet"
For a catalog mounted through Cloud Storage, configure the bucket and set the catalog paths in the Cloud Run service.

#### 1. Volumes Tab
- **Add Volume** -> Type: `Cloud Storage bucket`, Name: `clinical-data`, Bucket: `my-clinical-catalog-data`
- **Volume Mounts** -> Volume: `clinical-data`, Mount Path: `/mnt/gcs/clinical-data`

#### 2. Variables Tab
Add these exact Environment Variables to route the app to the bucket:
- `SQLITE_DB_PATH`: `/mnt/gcs/clinical-data/cohort.db`
- `CATALOG_DIR`: `/mnt/gcs/clinical-data`
*(Do not forget to also add your `GOOGLE_API_KEY` or `OPENAI_API_KEY`!)*
