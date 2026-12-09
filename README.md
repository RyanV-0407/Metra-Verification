<div align="center">

<img src="assets/banner.svg" alt="Metra Verification: Precision in every measurement" width="100%"/>

<br/>

<a href="https://metra-verification.onrender.com/portal/"><img src="https://img.shields.io/badge/ENTER%20VERIFICATION%20PORTAL-%E2%86%97-cff69b?style=for-the-badge&labelColor=10251e" alt="Enter verification portal"/></a>
&nbsp;
<img src="https://img.shields.io/badge/SIH%202026-SIH26036-222f30?style=for-the-badge&labelColor=10251e" alt="SIH 2026 SIH26036"/>
&nbsp;
<img src="https://img.shields.io/badge/STATUS-RESEARCH%20PROTOTYPE-a7ae9d?style=for-the-badge&labelColor=10251e" alt="Research prototype"/>

<br/><br/>

<img src="https://img.shields.io/badge/Python-3.12-222f30?style=flat-square&logo=python&logoColor=cff69b" alt="Python 3.12"/>
<img src="https://img.shields.io/badge/FastAPI-222f30?style=flat-square&logo=fastapi&logoColor=cff69b" alt="FastAPI"/>
<img src="https://img.shields.io/badge/LangGraph-agents-222f30?style=flat-square" alt="LangGraph"/>
<img src="https://img.shields.io/badge/ChromaDB-RAG-222f30?style=flat-square" alt="ChromaDB"/>
<img src="https://img.shields.io/badge/SQLite-222f30?style=flat-square&logo=sqlite&logoColor=cff69b" alt="SQLite"/>
<img src="https://img.shields.io/badge/Docker-222f30?style=flat-square&logo=docker&logoColor=cff69b" alt="Docker"/>

<br/><br/>

<a href="#project-details">Project details</a> &nbsp;·&nbsp;
<a href="#architecture">Architecture</a> &nbsp;·&nbsp;
<a href="#project-structure">Structure</a> &nbsp;·&nbsp;
<a href="#api-reference">API</a> &nbsp;·&nbsp;
<a href="#getting-started">Getting started</a>

</div>

<br/>

## The verification platform

**Connecting measurement, standards and evidence into *one trusted process.***

Metra brings instrument intake, rule-based assessment and human review into a single traceable workflow. Each recorded test point is evaluated against its permissible error limit.

**Live workspace:** [metra-verification.onrender.com/portal](https://metra-verification.onrender.com/portal/) (if the service has been idle, the first request may take a moment to wake up)

<br/>

## From reading to record

<img src="assets/process.svg" alt="Workflow: Identify, Evaluate, Review, Record" width="100%"/>

<br/>

## Built around evidence

<img src="assets/standards.svg" alt="Built around evidence: Legal Metrology (General) Rules 2011, OIML R 76, human-in-the-loop certification" width="100%"/>

<br/>

## Project details

Metra is the submission for **Smart India Hackathon 2026, problem statement SIH26036: an online verification agent for weighing instruments** under legal metrology.

An inspector enters an instrument's details and a set of test loads with the readings the scale showed. A multi-agent pipeline validates the intake, retrieves the relevant clauses from the Legal Metrology and OIML R 76 texts, computes each reading's error against the **maximum permissible error (MPE)** and writes up the evidence. The pipeline then **stops and waits for a human approver**. Only after approval does Metra issue a certificate record with a SHA-256 evidence hash. Every agent step and every sensitive action is stored, so the whole decision can be replayed later.

### Highlights

- **Deterministic compliance maths.** Pass/fail is computed by plain code (`agents/tools.py`), never by the LLM, so the verdict is reproducible.
- **Agentic workflow.** A LangGraph planner-executor pipeline with a dedicated Planner, Intake Agent and Rule Agent, followed by a Certification Agent after approval.
- **Standards-grounded (RAG).** Clauses are retrieved from the Legal Metrology Act 2009, the General Rules 2011 and OIML R 76 class tables in `docs/standards/` and cited against each result.
- **Human-in-the-loop.** A session sits in `awaiting_approval` until an approver accepts or rejects it. A session with any failed test point cannot be approved.
- **Evidence you can audit.** Agent reasoning and state are persisted per step (`agent_memory`), and an `audit_logs` table records who did what.
- **Role-based access.** JWT authentication with `inspector`, `approver` and `admin` roles.
- **Operable.** Health check, Prometheus metrics, CSV export and a Dockerfile.
- **Graceful degradation.** The Groq LLM summary is optional (a deterministic summary is used without a key), and RAG falls back to keyword search in lightweight mode.

### How the MPE is calculated

For each test point the number of scale intervals is `n = load / e`, where `e` is the verification scale interval. The MPE is a multiple of `e` that depends on the accuracy class and on `n`:

| Class | MPE = 0.5 e up to | MPE = 1.0 e up to | MPE = 1.5 e above |
| :---: | :---: | :---: | :---: |
| **I** | 50,000 e | 200,000 e | 200,000 e |
| **II** | 5,000 e | 20,000 e | 20,000 e |
| **III** | 500 e | 2,000 e | 2,000 e |
| **IIII** | 50 e | 200 e | 200 e |

For instruments **in service**, the MPE is **doubled**. A test point passes when `|observed − load| ≤ MPE`.

### Roles

| Role | Can do |
| :--- | :--- |
| `inspector` | Start verifications |
| `approver` | Approve or reject sessions awaiting approval |
| `admin` | Everything above, plus read the audit log |

Any signed-in user can view sessions, certificates, records and the CSV export.

### Tech stack

| Layer | Technology |
| :--- | :--- |
| API | FastAPI, Uvicorn, Pydantic v2 |
| Agents | LangGraph, LangChain, Groq (`openai/gpt-oss-120b`, optional) |
| Retrieval | ChromaDB, sentence-transformers (`all-MiniLM-L6-v2`), pypdf, keyword fallback |
| Data | SQLAlchemy 2, SQLite by default (any `DATABASE_URL`) |
| Security | python-jose (JWT), passlib + bcrypt |
| Observability | prometheus-client |
| Frontend | Vanilla HTML, CSS and JS (Manrope and IBM Plex Mono), optional Streamlit console |
| Tooling | pytest, Docker, Docker Compose |

<br/>

## Architecture

<img src="assets/architecture.svg" alt="System architecture: clients, FastAPI service, LangGraph pipeline, tools, RAG, LLM and persistence" width="100%"/>

### How a verification runs

1. **Start.** An inspector calls `POST /verify/start` with the instrument and its test points. The API checks that every load is within capacity and that the serial number does not clash with a different instrument.
2. **Plan.** The Planner writes a four-step plan to agent memory.
3. **Intake.** The Intake Agent validates the instrument parameters and test points. The session moves to `evaluating`.
4. **Evaluate.** The Rule Agent retrieves the relevant clauses (RAG), computes the error and MPE for every point, stores the results and writes the evidence summary. The session moves to `awaiting_approval`.
5. **Review.** An approver inspects the evidence and approves or rejects through `POST /verify/{id}/approve`.
6. **Record.** On approval the Certification Agent issues `LM-2026-NNNNNN` and a SHA-256 evidence hash, and writes an audit log entry.

### Session lifecycle

```mermaid
stateDiagram-v2
    direction LR
    [*] --> intake: POST /verify/start
    intake --> evaluating: intake valid
    intake --> rejected: invalid
    evaluating --> awaiting_approval: MPE evaluated
    awaiting_approval --> approved: approver approves (all points pass)
    awaiting_approval --> rejected: approver rejects
    approved --> [*]: certificate issued
    rejected --> [*]
```

<br/>

## Project structure

```text
Metra-Verification/
├── app/
│   ├── main.py                  # FastAPI app: routes, CORS, metrics, serves the portal at /portal
│   └── auth.py                  # JWT auth, bcrypt hashing, role checks, seeded users
├── agents/
│   ├── workflow.py              # LangGraph pipeline + approval and certification logic
│   └── tools.py                 # MPE calculation and per-test-point evaluation
├── rag/
│   └── vector_store.py          # ChromaDB indexing and search, keyword fallback
├── db/
│   ├── database.py              # SQLAlchemy engine and session (DATABASE_URL)
│   ├── models.py                # users, instruments, sessions, results, memory, certificates, audit
│   └── memory.py                # agent memory, audit log and status helpers
├── frontend/
│   ├── index.html               # Officer portal
│   ├── app.js                   # Portal logic (talks to the API)
│   └── style.css                # Portal design system
├── docs/standards/              # Source texts for retrieval (Act 2009, Rules 2011, OIML R 76)
├── tests/
│   └── test_verification.py     # MPE and evaluation unit tests
├── assets/                      # README graphics (SVG)
├── ui.py                        # Optional Streamlit console
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── LM-2026-000020.json          # Example issued certificate
```

### Data model

`users` · `instruments` · `verification_sessions` · `verification_results` · `agent_memory` · `certificates` · `audit_logs`

<br/>

## API reference

Interactive documentation is available at `/docs` (Swagger UI) when the server is running.

| Method | Endpoint | Access | Purpose |
| :---: | :--- | :--- | :--- |
| `POST` | `/auth/login` | Public | Exchange username and password for a JWT |
| `POST` | `/verify/start` | inspector, admin | Create a session and run the pipeline up to `awaiting_approval` |
| `GET` | `/verify/{session_id}` | Signed in | Session status and the full agent reasoning trace |
| `POST` | `/verify/{session_id}/approve` | approver, admin | Approve or reject, and issue the certificate on approval |
| `GET` | `/certificates/{certificate_number}` | Signed in | Look up an issued certificate and its evidence hash |
| `GET` | `/export/csv` | Signed in | Export all sessions as CSV |
| `GET` | `/records/{table}` | Signed in (`audit_logs`: admin) | Latest 50 rows of a table |
| `GET` | `/health` | Public | Liveness check |
| `GET` | `/metrics` | Public | Prometheus metrics |

<details>
<summary><b>Example: start a verification</b></summary>

<br/>

```bash
curl -X POST http://localhost:8000/verify/start \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "serial_number": "IND-WS-2026-001",
    "make": "ExampleCo",
    "model": "WS-300",
    "accuracy_class": "III",
    "max_capacity_kg": 300,
    "scale_interval_e_g": 50,
    "in_service": false,
    "test_points": [
      { "load_kg": 50,  "observed_kg": 50.02 },
      { "load_kg": 150, "observed_kg": 150.03 }
    ]
  }'
```

</details>

<br/>

## Getting started

### Run locally

```bash
git clone https://github.com/RyanV-0407/Metra-Verification.git
cd Metra-Verification

python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

uvicorn app.main:app --reload
```

Open the portal at **http://localhost:8000/portal/** and the API docs at **http://localhost:8000/docs**. The database tables and the three default users are created automatically on first start.

Optional Streamlit console (expects the API on `localhost:8000`):

```bash
streamlit run ui.py
```

### Run with Docker

```bash
touch .env verification.db          # Docker mounts these as files, so create them first
docker compose up --build
```

The API is served on port `8000`, with `docs/`, `chroma_db/` and `verification.db` mounted from the host.

### Configuration

Set these in a `.env` file (loaded automatically). All of them are optional for local development, but **change `JWT_SECRET_KEY` for any real deployment**.

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `GROQ_API_KEY` | none | Enables LLM-written evidence summaries. Without it a deterministic summary is used. |
| `DATABASE_URL` | `sqlite:///./verification.db` | Any SQLAlchemy database URL |
| `JWT_SECRET_KEY` | development key | Secret used to sign tokens |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Token lifetime |
| `FRONTEND_ORIGINS` | `http://localhost:5500,http://127.0.0.1:5500` | Comma-separated CORS origins for separately hosted frontends |
| `RAG_LIGHTWEIGHT` | off | Set to `true` to skip ChromaDB and the embedding model and use keyword retrieval. Enabled automatically when `RENDER=true`. |

> [!TIP]
> In full retrieval mode the first run downloads the `all-MiniLM-L6-v2` embedding model and indexes `docs/standards/` into `chroma_db/`. On small hosts such as Render's free tier, lightweight mode keeps memory use low.

### Default users

Three accounts are seeded on first start: `inspector1`, `approver1` and `admin1` (one per role). Their credentials are defined in `seed_default_users()` in `app/auth.py`. **Change or remove them before any real deployment.**

### Run the tests

```bash
pytest
```

<br/>

> [!NOTE]
> Metra is a **research prototype** built for Smart India Hackathon 2026 (problem statement **SIH26036**). It is **not** an official government certification service.

<br/>

<img src="assets/footer.svg" alt="Measure with confidence" width="100%"/>
