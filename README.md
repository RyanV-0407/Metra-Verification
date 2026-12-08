# Metra

**Precision in every measurement.**

An evidence-led weighing-instrument verification platform that brings regulatory standards, deterministic calculations and human oversight into a single digital workflow.

[Live application](https://metra-verification.onrender.com) · [API documentation](https://metra-verification.onrender.com/docs) · [Source code](https://github.com/RyanV-0407/Metra-Verification)

---

## Overview

Metra is an online weighing-instrument verification assistant developed for **Smart India Hackathon 2026 — SIH26036**.

The platform helps verification officers register instruments, evaluate measurement errors against maximum permissible error (MPE) limits, retrieve relevant regulatory references and prepare verification records for human review and certification.

The interface is deliberately minimal. Behind it, a multi-agent workflow coordinates instrument intake, rule evaluation and certification without replacing the authority of the reviewing officer.

## Capabilities

- Instrument registration with accuracy class, capacity and scale interval.
- Multi-point load testing and deterministic MPE evaluation.
- Regulatory document retrieval for evidence-supported decisions.
- Human approval and rejection before certification.
- Role-based access for inspectors, approvers and administrators.
- Verification records, agent execution traces, audit logs and CSV export.
- Custom responsive web interface with a Streamlit alternative.

## Verification workflow

```mermaid
flowchart LR
    A[Instrument intake] --> B[Verification rules]
    B --> C[Evidence and results]
    C --> D{Human review}
    D -->|Approved and eligible| E[Certification]
    D -->|Rejected| F[Rejection record]
```

The rule engine evaluates measured errors against configured tolerances. Regulatory retrieval provides supporting context, while human review governs the certification decision.

## Technology

| Layer | Implementation |
| :--- | :--- |
| Interface | HTML, CSS, JavaScript |
| Backend | Python, FastAPI, Pydantic |
| Agent orchestration | LangGraph, LangChain |
| Language model | Groq API |
| Regulatory retrieval | ChromaDB, Sentence Transformers, pypdf; lightweight keyword retrieval for constrained hosting |
| Database | SQLAlchemy, SQLite |
| Authentication | JWT, role-based authorization |
| Observability | Prometheus metrics, audit logs |
| Deployment | Docker, Render |

## Project structure

```text
Metra-Verification/
├── agents/          # Agent workflow and verification tools
├── app/             # FastAPI endpoints and authentication
├── db/              # Database models and persistent state
├── docs/standards/  # Regulatory reference documents
├── frontend/       # Web interface and interactions
├── rag/            # Regulatory document retrieval
├── tests/          # Verification tests
├── ui.py           # Alternative Streamlit interface
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

## Run locally

Requires Python 3.12 and Git.

```bash
git clone https://github.com/RyanV-0407/Metra-Verification.git
cd Metra-Verification
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a local `.env` file with your own configuration:

```dotenv
GROQ_API_KEY=your_groq_api_key
JWT_SECRET_KEY=your_secure_random_secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
DATABASE_URL=sqlite:///./verification.db
RAG_LIGHTWEIGHT=true
```

`RAG_LIGHTWEIGHT` applies to the updated retrieval module. Set it to `false` for local semantic retrieval if sufficient memory is available.

Start the application:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [localhost:8000](http://localhost:8000/). Interactive API documentation is available at [localhost:8000/docs](http://localhost:8000/docs).

To run the alternative interface, keep the API running and use a second terminal:

```bash
streamlit run ui.py
```

Run the included tests with `python -m pytest`.

## Regulatory references

The project includes reference material covering the Legal Metrology Act, 2009; the Legal Metrology (General) Rules, 2011; and OIML R 76 accuracy classes and permissible errors.

## Deployment

The frontend and API are served together through FastAPI and hosted on Render.

**[metra-verification.onrender.com](https://metra-verification.onrender.com)**

The free hosting environment may experience cold starts and memory constraints. Lightweight retrieval is intended to reduce memory usage. Local SQLite records are not guaranteed to persist across cloud restarts or redeployments.

Before production use, secure all default accounts, configure persistent storage, protect secrets and validate the full verification workflow against applicable regulatory requirements.

---

Metra is an academic prototype and decision-support tool. It is not an official government certification service and does not replace statutory verification by an authorized officer.
