# Patient Health Record Assistant & Multi-Hospital Ingestion Pipeline

An advanced, end-to-end Retrieval-Augmented Generation (RAG) assistant system designed to aggregate, normalize, retrieve, and summarize Patient Health Records (PHR) from diverse hospital systems into a unified medical standard.

---

## 🎯 Problem Statement

Healthcare data is heavily fragmented across multiple hospital systems, clinics, and legacy networks. Each hospital uses completely different data structures, terminologies, and languages (e.g., German vs. English clinical notes). When a physician needs to query a patient's holistic medical history, they are forced to manually sift through disparate, unstructured medical records. This fragmentation leads to delayed diagnoses, potential medical errors, and massive administrative overhead.

**The Solution:** This project provides an intelligent ETL (Extract, Transform, Load) pipeline that ingests heterogeneous hospital records, normalizes them into a unified canonical format, and provides an interactive, AI-powered Retrieval-Augmented Generation (RAG) dashboard for instantaneous clinical inquiry.

---

## 🏗️ Working Architecture

The system operates in two distinct phases: **Offline Data Ingestion** and **Online RAG Retrieval**.

### Phase 1: Multi-Hospital Data Ingestion Pipeline (Offline ETL)
1. **Raw Data Ingestion:** The pipeline ingests diverse JSON exports from multiple hospitals.
2. **Deterministic Rule Engine:** A simulated Apache NiFi routing layer analyzes incoming data. Known structures are instantly normalized using deterministic rules (e.g., mapping demographic fields, standardizing ICD-10 codes).
3. **LLM Semantic Normalization:** If a record contains unstructured clinical notes, foreign languages, or complex nested arrays, the Decision Engine routes it to a local LLM worker. The LLM semantically reads the narrative and extracts structured medical data into the canonical schema.
4. **Vector Embedding:** The unified patient profiles are converted into dense vector embeddings using `SentenceTransformers` (`all-MiniLM-L6-v2`) and persisted securely in a local **ChromaDB** vector store.

### Phase 2: RAG Retrieval & Response System (Online Inference)
1. **Semantic Search:** A medical provider submits a natural language query via the React frontend. The Flask backend converts this query into a vector and retrieves the most semantically relevant patient records from ChromaDB.
2. **Contextual Prompt Building:** The retrieved records are assembled into a strict clinical context block and fed into a Prompt Builder.
3. **LLM Generation:** The local LLM synthesizes the context and generates a crisp, professionally formatted medical summary.
4. **Role-Based Access Control (RBAC):** The backend sanitizes the output based on the user's role (e.g., redacting names for insurers) before rendering the interactive summary card on the frontend dashboard.

```mermaid
graph TD
    subgraph Data Ingestion Pipeline
        A1[Raw Hospital Data JSONs] -->|NiFi Simulator| A2[Rule Engine]
        A2 -->|Deterministic Normalization| A3[Decision Engine]
        A3 -->|Clean Records| A5[Embedding Worker]
        A3 -->|Complex Records| A4[LLM Semantic Normalizer]
        A4 -->|Local LLM Extraction| A5
        A4 -.->|Failures| A6[Retry / Dead Letter Queue]
        A6 -.->|Retry| A4
    end

    subgraph RAG Retrieval System
        A5 -->|Batch Upsert| B1[(ChromaDB Vector Store)]
        C1[React Frontend] -->|POST /api/query| C2[Flask Backend API]
        C2 --> C3[Retrieval Engine]
        C3 -->|Query Embeddings| B1
        C3 -->|Build Context| C4[Prompt Builder]
        C4 -->|Format Instructions| C5[Response Generator]
        C5 <-->|Chat Request| C6[LM Studio Local Server]
        C5 -->|Clean Output| C2
        C2 -->|Clinical Summary JSON| C1
    end
```

### Directory Structure
- `ingestion/`: The complete multi-hospital ETL pipeline, rules, workers, LLM normalization, and dataset generation.
- `backend/`: Flask REST API serving endpoints for RAG queries and patient retrieval.
- `rag_engine/`: Prompt building and response generation logic for the RAG assistant.
- `retrieval/`: Semantic query processing and lookup against ChromaDB.
- `vector_embedding/`: Core embedding utilities and ChromaDB initialization schema.
- `frontend/`: Single Page Application (SPA) built using React, Vite, and Tailwind CSS.

---

## 🛠️ Setup & Installation

### 1. Prerequisites
- **Python 3.9+**
- **Node.js** (v18+)
- **LM Studio** installed locally.

### 2. Backend Environment Setup
Run the following inside the project root:

```bash
# Create and activate virtual environment (Windows)
python -m venv venv
venv\Scripts\activate

# Install required packages
pip install -r requirements.txt
```

### 3. Configure LM Studio
The ingestion pipeline and RAG engine rely on a local LLM for both data structuring and clinical summarization.
1. Start **LM Studio**.
2. Download and load a strong instructional model (e.g., `qwen2.5-3b-instruct-q4_k_m.gguf`).
3. Start the **Local Inference Server** on `http://127.0.0.1:1234`.
4. The pipeline is pre-configured to look for `qwen2.5-3b-instruct`. If you use a different model, update it in `ingestion/config/ingestion_config.py` and `config.py`.

---

## 🚀 Commands to Run the Complete Project

Follow these steps in order to understand and run the full data lifecycle.

### Step 1: Run the Data Ingestion Pipeline
This command generates synthetic multi-hospital data, normalizes it using the Rule Engine and LLM workers, and embeds the structured results into ChromaDB.

*Open a terminal in the project root:*
```powershell
venv\Scripts\activate
python -m ingestion.run_pipeline --generate-data
```
*(Note: Generating and running ~220 records through local LLM normalization will take several minutes. You will see progress logs in the console).*

### Step 2: Start the Backend API Server
Once the data is ingested and embedded in ChromaDB, start the backend retrieval engine.

*Open a new terminal in the project root:*
```powershell
venv\Scripts\activate
cd backend
python app.py
```
*The server will start on `http://localhost:5000` and connect to the populated ChromaDB.*

### Step 3: Start the Frontend UI
*Open a new terminal in the project root:*
```powershell
cd frontend
npm install
npm run dev
```
*The web dashboard will be available locally at `http://localhost:5173`.*

---

## 💡 How to Test the Application
Once all three systems are running, open the browser to `http://localhost:5173`.
Try these natural language queries to test the RAG engine against your newly ingested data:
- *"Show me patients from Hospital D"*
- *"Summarize patient UTH-040044's clinical history"*
- *"Find any patients with hypertension and list their current medications"*

---

## 🔌 API Documentation

### `POST /api/query`
Executes RAG pipeline queries.
- **Request Body**:
  ```json
  {
    "query": "Summarize Patient UTH-040044"
  }
  ```
- **Response Shape**:
  ```json
  {
    "query": "Summarize Patient UTH-040044",
    "retrieved_count": 5,
    "generation_time_ms": 4200,
    "response": "Clinical narrative...",
    "parsed_sections": {
       "patient_profile": { ... },
       "clinical_conditions": [ ... ]
    }
  }
  ```
