# EKE Ops backend

The backend is a Python 3.12 application with FastAPI and PostgreSQL. It includes JWT-based demo authentication, document authorization and local image OCR through EKE-Skd.

## Application boundaries

HTTP controllers translate requests and application errors. The service classes in
`authentication`, `users`, `knowledge`, `chatbot` and `ocr` receive their dependencies
through their constructors. The API connects them to SQLAlchemy, LangGraph and
the OCR SDK in `src/eke_ops/api/dependencies.py`.

Solid arrows show calls across the three layers. The dotted arrow shows where
FastAPI gets the configured services.

```mermaid
flowchart TB
    subgraph http["HTTP layer"]
        router["api/v1/router.py"] --> controllers["Feature controllers"]
        wiring["api/dependencies.py"] -. supplies services .-> controllers
    end
    subgraph application["Application layer"]
        auth["AuthenticationService"]
        identity["IdentityService"]
        documents["DocumentService"]
        chat["ChatService"]
        ocr["ImageRecognitionService"]
    end
    subgraph adapters["Persistence and execution adapters"]
        repositories["Account, user and document repositories"]
        audit["identity/audit.py"]
        graph["agents/rag/workflow.py · LangGraph"]
        search["PostgresKeywordRetriever"]
        sdk["ocr/sdk.py"]
    end
    controllers --> auth
    controllers -->|resolve document identity| identity
    controllers --> documents
    controllers --> chat
    controllers --> ocr
    auth --> repositories
    identity --> repositories
    documents --> repositories
    documents --> audit
    chat --> audit
    chat --> graph
    graph --> search
    ocr --> sdk
    repositories --> db[("PostgreSQL · EKE-Infra")]
    audit --> db
    search --> db
    sdk --> engine["EKE-Skd → EKE-Core → Tesseract"]
```

For example, `DocumentService` opens a scoped `DocumentReader`, checks the shared
identity policy before reading chunks and records the decision through an injected
audit function. A unit test can supply an in-memory reader and capture audit calls.
HTTP tests can substitute a whole service through FastAPI dependency overrides.

`EkeApplication` owns its database pool and lazy chat workflow. Pass an existing
SQLAlchemy engine to its constructor to manage that engine's lifetime yourself.
`ApplicationServices` creates the repositories and connects them to the controllers.
Each class has its own Python file. Packages such as `authentication.dto`,
`knowledge.service`, `identity.policy` and `infrastructure.database.models` export
their public classes from `__init__.py`. Pydantic and SQLAlchemy retain their
declarative field definitions.

## API versions

The current API is version 1, exposed under `/api/v1` (for example, `POST /api/v1/auth/login`, `GET /api/v1/documents`, and `GET /api/v1/health`). Swagger at `/docs` documents the versioned endpoints. Existing unversioned routes remain available for compatibility but are omitted from the OpenAPI schema. They have the same authentication and authorization rules as v1.

Version-specific routes live in `src/eke_ops/api/v1/`. A future version can define its own router under `api/v2/` and be registered separately; no v2 API is available yet. Clients should use the versioned paths for new integrations.

### Route security

The application checks the bearer session for every API route by default. Use
`@public` from `eke_ops.infrastructure.auth.guard` on an endpoint that deliberately
accepts unauthenticated requests, such as login or health.

```python
@router.get("/example")
def example():
    return {"ok": True}

@router.get("/public-example")
@public
def public_example():
    return {"ok": True}
```

The global dependency also applies organization-level route policies declared
in `src/eke_ops/api/authorization.py` before calling controllers. Document
services enforce resource-level permissions and audit access to individual
documents and revisions. Account-only APIs such as OCR and session management
require a valid session even when the account has no document membership.

## Run locally

All backend and future agent environment settings belong in the single `EKE-Server/.env` file. The application resolves that file from the backend project root regardless of the working directory; environment variables still take precedence.

Create the database separately and make it accessible through `DATABASE_URL`. The `EKE-Skd`, `EKE-Core` and `EKE-Lib-local` sibling checkouts are required for dependency installation. Install Tesseract and the desired language data on the host, then from this directory:

```bash
cp .env.example .env
# Edit DATABASE_URL and JWT_SECRET_KEY for your environment.
uv sync
uv run eke-ops
```

The template leaves `DATABASE_URL`, `COMPOSE_DATABASE_URL` and `JWT_SECRET_KEY`
empty. Use the SQLAlchemy `postgresql+psycopg` driver with your private database
credentials. Set the local database URL for Python and the container URL for Compose.
Use a unique random signing key of at least 32 bytes. Generate one locally with
`python -c "import secrets; print(secrets.token_urlsafe(48))"` and store it only
in the ignored `.env` file or a deployment secret store. Restrict access to the
file with `chmod 600 .env`. Changing the signing key invalidates existing JWTs.
Keep real credentials, personal details, private keys and reset links out of source
control, logs and example files.

The `eke-ops` command starts Uvicorn. For live reload, run
`uv run --env-file .env uvicorn eke_ops.main:app --reload`.
The local listener uses `UVICORN_HOST` and `UVICORN_PORT`, which the example file derives from `API_BIND_ADDRESS` and `API_PORT`. Compose publishes the same address and uses `API_CONTAINER_HOST` and `API_CONTAINER_PORT` inside Docker. With the example values, open http://127.0.0.1:8000/docs for the API documentation. Run tests with `uv run python -m pytest`. Set `EKE_TEST_DATABASE_URL` in the
process environment to run integration tests against a dedicated migrated
PostgreSQL test database. The tests generate temporary credentials and operate
on isolated test records.

## Run with Docker Compose

Copy `.env.example` to `.env` and adjust the settings. From this directory, run:

```bash
docker compose up -d --build
```

Start the independent `EKE-Infra` service first and wait for its `migrate` service to complete successfully. This Compose file starts the API and ingestion worker and joins the existing `DATABASE_NETWORK_NAME` network created by EKE-Infra. Set the same network name in both projects, and ensure `COMPOSE_DATABASE_URL` matches the database credentials and name. `DATABASE_URL` is used by locally running Python processes. The root EKE-Ops Compose configuration coordinates startup automatically. To connect the frontend Compose project, give both projects the same `EKE_NETWORK_NAME`.

## Build and run independently

Build the image from the EKE-Ops workspace root (the OCR SDK and local library are included as sibling build inputs):

```bash
docker build -f EKE-Server/Dockerfile -t eke-ops-api .
```

Prepare a deployment-specific environment file with a `DATABASE_URL` reachable **from the container**, a private `JWT_SECRET_KEY`, and any other settings from `.env.example`. Apply migrations using EKE-Infra before starting or updating the API:

```bash
docker run -d --name eke-ops-api --env-file /path/to/backend.env -p 8000:8000 eke-ops-api
```

The external PostgreSQL service and the container must be able to reach each other. A database URL containing `localhost` points to the container itself, not the host. Configure container networking and the database host accordingly.

For a frontend served from a different origin that calls this API directly, set `CORS_ALLOWED_ORIGINS` to a comma-separated list of exact origins, such as `https://frontend.example.com`. Leave it empty when requests are routed through a same-origin proxy. Restart the API after changing CORS settings.

### Local demo password reset

The example disables password reset. For local development only, enable both
`ENABLE_DEMO_AUTH` and `ENABLE_DEMO_PASSWORD_RESET`, set `DEMO_RESET_URL` to the
frontend and set `DEMO_RESET_DIRECTORY` to a private directory. Relative paths
resolve from the server project root. Inside Docker the directory lives in the
container. The sample path `.private/reset-links` is excluded from Git and Docker
builds.

For a known account, `POST /api/v1/auth/forgot-password` writes the latest link
to an owner-only file named after the SHA-256 digest of the normalized email.
The API returns the same response for unknown accounts. Links expire after
15 minutes and can be used once. Remove local files after use. The API omits
reset links from logs and submitted values from validation error responses.
Keep both demo features off in production. A production identity provider is
outside this implementation.

## Backend modules

The backend is a modular monolith. Active features live under `src/eke_ops/modules/`: `authentication` handles demo account sessions, `users` resolves document identities, and `knowledge` handles authorized document access. Each implemented feature separates HTTP controllers, application services and ORM repositories where applicable. DTOs form the request, response and service boundaries; shared database mappings and authentication guards remain under `infrastructure`. Agent evaluation placeholders live under `evals/agents/`. API version routers compose module controllers. `chatbot` exposes the authorized RAG endpoint.

## Authenticated document workflows

Apply the EKE-Infra migrations through `0011` before using the library. The API accepts uploads and records durable ingestion jobs in PostgreSQL. The worker claims jobs, reuses OCR artifacts when available, runs optional SLM field extraction, and moves the version to review. A writer publishes the reviewed version. The database holds originals, extracted images, raw Markdown, reviewed content, fields and source locations.

For local development launch the worker in a separate terminal with the same settings as the API:

```bash
uv run python -m eke_ops.worker
```

The worker uses PostgreSQL row locks, leases, `LISTEN/NOTIFY` and polling for recovery. Failed jobs can be retried from the document details view. The Compose worker uses the same OCR GPU and optional SLM overrides as the API.

### Development memberships

Knowledge endpoints require an active JWT account linked to a document identity. Register a development account using the UI and apply the synthetic fixture in EKE-Infra. Link the first fixture administrator using a trusted local database administrator connection. Replace the example email with the registered account's normalized email:

```sql
UPDATE eke_dev.accounts
SET user_id = 'user-admin'
WHERE email = 'admin@example.test' AND user_id IS NULL;
```

Sign in again and open Access Management. The administrator can assign other registered accounts roles, departments and projects within the organization. The new membership and document access services enforce the existing RBAC/ABAC policy, including explicit restricted-document grants. Use production identity integration before deploying public account administration.

### Document API

All paths below use `/api/v1` and require the caller's own bearer token.

| Operation | API |
| --- | --- |
| Effective identity and capabilities | `GET /identity/me` |
| Organization membership administration | `GET`, `POST /organizations/{id}/members`, `PATCH /organizations/{id}/members/{user_id}` |
| Search library | `POST /documents/search` |
| Upload file or promote an OCR run | `POST /documents` |
| Read or update metadata | `GET /documents/{id}/library`, `PATCH /documents/{id}` |
| Version history and upload | `GET`, `POST /documents/{id}/versions` |
| Review, publish or restore | `PATCH /documents/{id}/versions/{version_id}/review`, `POST .../publish`, `POST .../restore` |
| Create an editable revision from a published version | `POST /documents/{id}/versions/{version_id}/edit` |
| Original artifact | `GET /documents/{id}/versions/{version_id}/file` |
| Document permissions | `GET`, `PATCH /documents/{id}/access` |
| Document or knowledge chat | `POST /chat/ask` with optional `document_id`, `version_id` and `mode` |
| Graph exploration | `GET /graph/explore?query=...` |

`POST /ocr/markdown?persist=true` returns an account-owned `ocr_run_id` which can be included in the upload metadata instead of sending the original again. The server imports the original OCR output and its source evidence into the new document version. Optional `review_markdown` in the upload metadata preserves edits from the OCR workspace as the initial review content, alongside the raw recognition result.

Set `OCR_SLM_BASE_URL` and `OCR_SLM_MODEL` to enable local generated answers and field extraction. The extractive chat mode works with PostgreSQL keyword retrieval. Set `NEO4J_URL`, `NEO4J_USER` and `NEO4J_PASSWORD` to enable the optional graph adapter. Without a Neo4j connection the graph service builds the same authorized evidence graph from PostgreSQL. The adapter refreshes requested graph facts during exploration.

## Image OCR

Authenticated clients can send a PNG, JPEG or WebP image (maximum 25 MB) as multipart field `file` to `POST /api/v1/ocr/recognize`. The response contains recognized text, regions and provider metadata. The uploaded image is temporarily stored on the server and removed after processing. This HTTP endpoint accepts images only. Set `OCR_LANGUAGE` to the Tesseract language codes installed on the host, such as `eng` or `eng+vie`; the container includes English and Vietnamese language data. Tesseract is required separately for local development. The Docker build uses the workspace root as context because `EKE-Skd`, `EKE-Core` and `EKE-Lib-local` are local dependencies.

## OCR to Markdown

`POST /api/v1/ocr/markdown` converts a PDF, PNG, JPEG or WebP file (multipart field `file`, maximum 25 MB) to Markdown for the UI's OCR workspace. It requires a bearer token. The file type is detected from the file's first bytes; the client's file name and content type are not trusted. Other types return 415 and larger files 413.

```json
{
  "markdown": "> **Mock OCR result.** ...\n\n# HÓA ĐƠN BÁN HÀNG\n...",
  "filename": "invoice.pdf",
  "media_type": "application/pdf",
  "pages": 3,
  "engine": "mock",
  "is_mock": true
}
```

The example uses the default mock engine. `GET /api/v1/ocr/modes` reads the Core
catalog through EKE-Skd. It returns a `count` of registered modes and a `modes`
list with each provider name, device, supported file types, and dependency
installation status. Installation status does not check model files or GPU
runtime health. For each upload pass an optional `engine` query parameter.
Without it, the server uses `OCR_MARKDOWN_ENGINE`.

| Engine | Input | Requirements |
| --- | --- | --- |
| `mineru` | PDF and images | MinerU GPU extra and NVIDIA CUDA |
| `marker` | PDF | Marker runtime and models |
| `tesseract` | Images | Tesseract executable and language data |
| `paddleocr` | Images | Optional PaddleOCR runtime and models |

Each provider returns the shared Markdown view through EKE-Skd. The Markdown
endpoint always supplies `markdown`, `engine`, `pages`, and `is_mock`.
The image recognition endpoint also includes `markdown` alongside text and
regions. Enable PaddleOCR with `uv sync --locked --extra paddle` or set
`OCR_ENABLE_PADDLE=1` in the backend Docker build environment.

For local Python, install the GPU extra with `uv sync --locked --extra gpu`,
then run `uv run --extra gpu --env-file .env eke-ops`. Point `MINERU_HOME` at
your existing model cache or let MinerU download models on first use.

For Docker, run the following from EKE-Server with the database network running:

```bash
docker compose -f compose.yaml -f compose.gpu.yaml up -d --build api
```

From the EKE-Ops root, use `docker compose -f compose.yaml -f EKE-Server/compose.gpu.yaml up -d --build`.
The override requests NVIDIA GPU access, installs the CUDA dependencies and selects
the MinerU engine. The named volume retains downloaded models across restarts.

### Extracted images

MinerU and Marker return raster images alongside the document Markdown. The API
stores them with the signed-in account in the EKE-Infra PostgreSQL volume.
`image_urls` maps Markdown image references to authenticated
`GET /api/v1/ocr/images/{image_id}` paths. The Markdown source is returned
unchanged from the OCR result. Requests for another account's images return 404.

The EKE-Infra migration `0008_ocr_images` creates the image table. The root Compose
stack runs the migration service before starting the API. When running the API
and Vite on the host, apply the migration to their database first. From the
EKE-Ops root with the Infra database running, use:

```bash
docker compose run --rm migrate
```

### Local SLM information extraction

The optional authenticated `POST /api/v1/ocr/extract` endpoint accepts
`{"markdown": "..."}` (1–32,000 characters) and calls a configured local
OpenAI-compatible chat completion server. It divides longer Markdown into
bounded batches, asks the model for structured document fields and verifies
each value and its evidence against the referenced Markdown block.

For example, from the EKE-Ops root, start MinerU OCR and the CPU-based
Qwen3-1.7B extraction service together:

```bash
docker compose -f compose.yaml -f EKE-Server/compose.gpu.yaml -f EKE-Server/compose.slm.yaml up -d --build
```

The SLM override downloads the official Qwen3-1.7B GGUF model into a named
volume. The first start requires network access. For host development, start
only the SLM service with `docker compose -f compose.yaml -f EKE-Server/compose.slm.yaml up -d slm`
and set `OCR_SLM_BASE_URL=http://127.0.0.1:8081/v1` in the backend environment.
The API inside Compose reaches it at `http://slm:8080/v1`. The loopback binding
allows local development clients to use the model service.
An empty `OCR_SLM_BASE_URL` disables extraction. Set `OCR_SLM_REPO`,
`OCR_SLM_MODEL`, `OCR_SLM_THREADS` or `OCR_SLM_PORT` in the Compose invocation
environment to customize the runtime. For a different model endpoint, set
`OCR_SLM_BASE_URL` and `OCR_SLM_MODEL` in the backend environment.

The response includes the model identifier, an array of proposed fields
(`name`, `value`, `evidence`, `start`, `end`) and a count of discarded
fields. Offsets use UTF-16 code units relative to the submitted Markdown.
The UI resolves offsets against the existing OCR PDF source locations and
exports the structured results as JSON. A model can mislabel or omit fields
even when its quoted values are grounded; review the evidence before using
extracted data in automated business operations.

## Authorized RAG and LangGraph

`POST /api/v1/chat/ask` accepts `{"question": "...", "top_k": 5}` and requires a bearer token linked to a server-assigned document identity. PostgreSQL keyword retrieval applies the existing role, organization, workspace, classification, department and project policy before selecting chunk text. The response contains an answer, citations and `answer_mode`. No matching authorized evidence produces an explicit abstention. Search audit events contain no question or document text.

### ChatGPT via OpenAI

Set the following variables in the private backend `.env` to use the OpenAI
[Responses API](https://developers.openai.com/api/docs/guides/text) as the default
answer provider.

```dotenv
CHAT_DEFAULT_MODE=openai
OPENAI_API_KEY=
OPENAI_MODEL=gpt-6.1-terra
OPENAI_REASONING_EFFORT=low
```

Fill `OPENAI_API_KEY` locally with your project API key. Keep it in the
backend environment. The repository ignores `.env` and the UI never receives the key.
Choose a model available to the API project. Clear `OPENAI_REASONING_EFFORT` when
using a model without the reasoning effort parameter. Recreate the API container
after changing its environment.

Clients can override the configured default with `mode: "openai"`,
`mode: "slm"` or `mode: "extractive"`. OpenAI mode sends the question and
only the retrieved authorized excerpts to the external model with response
storage disabled. The same citation validation and access recheck apply to
generated answers. Billing and data handling follow the OpenAI API project.
The local OCR and SLM extraction settings remain independent of chat.

The LangGraph workflow in `modules/agents/rag/workflow.py` separates retrieval, answering and abstention. The default API uses **extractive** mode: it quotes matching chunks with their IDs and does not call an LLM. It uses PostgreSQL's `simple` full-text configuration, not embeddings, semantic search or a knowledge graph. Common English question words are dropped and a chunk matches if it contains any remaining term; `ts_rank_cd` ranks chunks that cover more of the question first. It currently checks metadata for an organization's documents before searching, so it is a correctness-first baseline rather than an optimized large-scale index.

For a different deployment, `build_rag_graph` accepts a trusted LangChain `Runnable` as its generator; `chat_model_generator(model)` adapts a configured LangChain chat model. The repository does not configure a model or make external model calls by default. Model-generated answers can still be incorrect or susceptible to instructions in source documents; validate claims and citations independently. Sending evidence to a provider or enabling tracing can transmit document contents, so configure those integrations only for authorized destinations.

## Search: keyword, dense and hybrid

`POST /api/v1/search` accepts `{"query": "...", "top_k": 5, "retriever": "hybrid"}`
and returns ranked chunks the signed-in identity may read. Each chunk comes with
its chunk, document and version IDs for citation. It requires the same
`document:read` permission as chat. Omit `retriever` to use
`SEARCH_DEFAULT_RETRIEVER`, which also selects the retriever for chat. Each hit's
`metadata` names the retriever version (`keyword-ts-1`, `dense-1` or
`hybrid-rrf-1`) and the ranking details, such as fused ranks and the embedding
model.

| Retriever | How it ranks |
| --- | --- |
| `keyword` | PostgreSQL full-text search over authorized current versions |
| `dense` | Cosine similarity in Qdrant, then a PostgreSQL recheck of every candidate |
| `hybrid` | Reciprocal rank fusion (k = 60) of keyword and dense candidates |

**Access control.** Qdrant stores each chunk's tenant, classification,
departments, projects, grants and archive flag. The query filter mirrors the
read policy, so candidates are narrowed inside the index. Every candidate is
then reloaded from PostgreSQL under the same policy that keyword search uses.
A stale or wrong index entry can lose recall, but it cannot return text the
user may not read. An integration test inserts such a poisoned entry and checks
that it is dropped. Document- and version-scoped requests use keyword search,
because the index holds current versions only.

**Indexing.** The index is a projection that can be rebuilt from PostgreSQL. After a
version is published or restored, its access settings change, or the document is
archived, the API re-embeds that document and replaces its points. Repeating a
sync leaves the same points. If a sync fails, the API logs a warning and the
index can be rebuilt:

```bash
uv run eke-ops-index                    # recreate the collection from PostgreSQL
uv run eke-ops-index -o org-northstar   # resync one organization
```

Each embedding model has its own collection (`eke_chunks_<model>`), so vectors
from different models never mix. Run `eke-ops-index` after loading the demo
fixture, which writes chunks directly to PostgreSQL.

**Embeddings.** Set `EMBEDDING_PROVIDER`:

- `fastembed` (default): local ONNX inference with `BAAI/bge-small-en-v1.5`.
  Chunk text stays on the server. Install it with `uv sync --extra embeddings`,
  or build the image with `EMBEDDINGS=1`. The model downloads on first use.
- `openai`: `text-embedding-3-small` through `OPENAI_API_KEY`. Indexing and
  queries send text to OpenAI.
- `hashing`: deterministic word and trigram hashing for tests and offline
  runs. It does not capture meaning.

Dense search always finds nearest neighbours, even for questions the corpus
cannot answer. `DENSE_MIN_SCORE` sets a cosine floor so those questions can
abstain. An experiment configuration can override it with `dense_min_score`.
The right floor depends on the model, so tune it with `eke-ops-eval`.

To run Qdrant locally, start the stack with the `EKE-Infra/compose.qdrant.yaml`
overlay. It runs Qdrant, builds the API with fastembed, caches models in a
volume and sets `QDRANT_URL` for the API and worker.

## Knowledge agent

`POST /api/v1/agent/ask` runs a bounded LangGraph agent:
`{"question": "...", "top_k": 5, "planner": "heuristic", "retriever": "hybrid", "max_tool_calls": 4}`.
It requires the same `document:read` permission as chat.

- **Tools.** The agent can only call `search` and `read_document`. Both run as
  the signed-in identity through the same authorization code as `/search`;
  neither takes a user or tenant argument. Each document read is audited.
- **Budget and termination.** The run stops on an answer, an abstention,
  `max_tool_calls` tool calls or eight steps. `terminated` reports which:
  `answered`, `abstained`, `tool_budget`, `step_budget`, `uncited_answer` or
  `invalid_citations`.
- **Citations.** Evidence returned by tools is labelled S1, S2, and so on. An answer
  must cite these labels. An answer with no citation, or with a label that no tool returned,
  becomes an abstention. Cited chunks are rechecked against current access, as
  in chat. `steps` lists each tool call and the labels it produced, without
  document text.
- **Untrusted evidence.** Model planners receive evidence inside escaped
  `<evidence>` blocks and are told never to follow instructions in it.
  Injected text cannot widen access or add citations: tools enforce access, and
  the citation check rejects any label the run did not retrieve.

Planners:

| `planner` | Model | Behaviour |
| --- | --- | --- |
| `heuristic` (`heuristic-2`) | none | Splits compound questions into clauses and searches each one. For each clause, it cites the best sentence that contains most of the clause's focus words. For *when* and *how much* questions, that sentence must contain a number. Clauses without evidence are reported as unanswered. |
| `openai`, `slm` | configured chat model | Chooses one JSON action per turn (prompt `agent-json-1`) |

## Evaluation and experiments

The `evaluation` module computes retrieval and citation metrics. The
`experiments` module stores and runs experiments over a versioned evaluation
dataset. Each case is answered as the case's own user, so Recall@K, MRR and
nDCG are measured against the evidence **that user may read**. A case for a
user who may read nothing expects an abstention.

Answer checks are deterministic lexical proxies, so no model acts as the judge:

- `answer_f1`: token F1 against the expected answer
- `key_fact_recall`: numbers, times and months from the expected answer that appear in the answer
- `faithfulness`: share of the answer's claim sentences whose words mostly appear in the cited text
- `citations_valid`: every cited chunk was retrieved or read in that run

`evidence_recall` measures recall over everything a case retrieved, which
matters for agents that search more than once. Summaries also report mean and
p95 latency, input and output tokens, and estimated cost. Token counts come from
the model responses. Cost needs `MODEL_PRICES_PER_MTOK`, a JSON map from model
name to USD per million input and output tokens; without it, cost is `null`.

A configuration can set `pipeline` to `rag` (default) or `agent`. With `agent`,
`answer_mode` selects the planner (`extractive` means `heuristic`), and
`max_tool_calls` sets the tool budget.

Each run records:

- the dataset version and a SHA-256 checksum of its cases
- a snapshot of the configuration (retriever, `top_k`, options) and of the answer
  pipeline: pipeline, planner or mode, model and prompt version
- the evaluator version and the backend build (`CODE_VERSION`, or `git describe`)
- for every case: retrieved and cited chunk IDs, latency, metrics, abstention, and errors

Runs whose dataset has changed version, or whose cases are inconsistent with
the access policy, fail before retrieval starts.

**Access violations.** After each case, the runner recomputes the chunks the
user may read. It does this directly from the identity policy, without
sharing query code with the retriever. Any retrieved or cited chunk outside
that set is reported as an access violation for the case and is counted in
the run summary.

### Run the demo experiment

Load the fixture with `EKE-Infra/mock_data/seed.py`, then run every
configuration of `experiment-atlas-demo`:

```bash
uv run eke-ops-eval                     # all configurations
uv run eke-ops-eval -c config-keyword   # one configuration
uv run eke-ops-eval --json              # runs and per-case results as JSON
```

The command stores each run and prints a comparison table. It exits with
status 1 when any run reports an access violation, an invalid citation or an invalid dataset,
so CI can use it as a gate. Runs that use `dense` or `hybrid` are stored
as failed with `retriever_unavailable` when `QDRANT_URL` is not set. Extractive
answers cite every retrieved chunk, so citation precision equals precision@K
in that mode. Token counts are 0 until model usage is recorded.

### Experiment API

Every endpoint requires the `experiment:run` permission, which the
Organization Admin, Knowledge Manager, AI Engineer and Evaluator roles have.
All endpoints are scoped to the caller's organization: experiments, runs and
datasets of another tenant return 404. Authorization decisions and started
runs are audited.

| Method and path | Purpose |
| --- | --- |
| `GET /api/v1/experiments` | List experiments |
| `POST /api/v1/experiments` | Create an experiment for a dataset with 1–10 configurations |
| `GET /api/v1/experiments/{id}` | Show an experiment |
| `GET /api/v1/experiments/{id}/runs` | List runs, newest first |
| `POST /api/v1/experiments/{id}/runs` | Run one configuration: `{"configuration_id": "...", "background": false}` |
| `GET /api/v1/runs/{id}` | Show a run's snapshot and summary metrics |
| `GET /api/v1/runs/{id}/events` | Stream status changes as server-sent events until the run finishes |
| `GET /api/v1/runs/{id}/results` | List per-case results |
| `GET /api/v1/evaluation/datasets/{id}/validation` | Check case users, expected evidence and expected citations |

Without `background`, a run executes in the request. With `"background": true`
the API stores the run as `queued` and returns it at once; the worker
(`eke-ops-worker`) claims it and executes it. Follow progress by polling
`GET /runs/{id}` or with the `events` stream. Results contain chunk IDs and
metrics, not document text.

### Background runs

The queue is the `experiment_runs` table itself, so no Redis is needed. Queuing
a run sends a PostgreSQL `NOTIFY` on `eke_experiment_runs`, and the worker also
polls. A worker claims one run with `FOR UPDATE SKIP LOCKED`, so several workers
never take the same run. Claiming increments `attempts` and sets a 30-minute
lease. A run whose worker died stays `running` until the lease expires, then
another worker claims it again. A worker stores results only while its attempt
is still current, so a slow, stale worker cannot overwrite a newer attempt.

The run snapshot is taken when the run is queued. If the dataset's checksum has
changed by the time the worker starts, the run fails with `dataset_changed`.
Background runs execute in the worker's environment: the example Compose file
sets the worker's `OPENAI_API_KEY` to empty, so configurations that need OpenAI
fail there with `answer_model_unavailable` unless you set it.

The integration test in `tests/integration/experiments` runs the seeded
experiment through the API. It needs `EKE_TEST_DATABASE_URL` pointing to a
migrated database loaded with the demo fixture.

## Traces and observability

Every search, chat and agent request records a trace in `eke_dev.traces`,
including denied and failed requests. A trace stores the question, the
retriever and answer mode, latency, model input and output tokens, retrieved and
cited chunk IDs, and the agent's steps. It never stores document text. A trace
that cannot be written is logged and dropped, and the request still succeeds.

| Method and path | Purpose |
| --- | --- |
| `GET /api/v1/traces?scope=mine` | Your recent traces; filter with `kind` (`search`, `chat`, `agent`) and `limit` |
| `GET /api/v1/traces?scope=organization` | Your organization's traces; needs `trace:read` |
| `GET /api/v1/traces/{id}` | One trace you own, or one in your organization with `trace:read` |
| `GET /api/v1/observability/summary` | Requests, errors, denials, p50 and p95 latency and tokens per kind, plus access denials by reason from the audit log; `scope` and `hours` as above |

`trace:read` belongs to the Platform Admin, Organization Admin and AI Engineer
roles. Organization-wide reads are audited. Other users' traces are redacted:
their question and agent search queries become `[redacted]`, and so does every
chunk ID the viewer may not read. Counts stay visible. Traces of another
organization return 404.

## ERP

The `erp` module is an ERP modelled on ERPNext's core trade cycle. It reuses
the platform's authentication, tenancy and audit log. It does not reuse
ERPNext code.

| Area | What it holds |
| --- | --- |
| Setup | Companies, each created with a standard chart of accounts and a `Stores` warehouse; custom accounts and warehouses |
| Masters | Customers, suppliers and items (stock or service, with default selling and buying rates) |
| Selling | Quotation → Sales Order → Delivery Note and Sales Invoice |
| Buying | Purchase Order → Purchase Receipt and Purchase Invoice |
| Stock | Stock Entry (material receipt, issue, transfer), moving-average valuation, no negative stock |
| Accounts | Payment Entry (receive or pay, allocated to invoices, any remainder kept as an advance) and a double-entry general ledger |
| Reports | Trial balance, profit and loss, balance sheet, general ledger, receivable and payable aging, stock balance, stock ledger |

**Document lifecycle.** Every document starts as an editable draft with a
name from its series, such as `SO-2026-00001`. Submitting a draft makes it
final and posts it: stock ledger entries, general ledger entries that must
balance, and the quantities it consumes on its source document (ordered,
delivered, received or billed). Cancelling mirrors every posting. A document
cannot be cancelled while a submitted document still refers to it, so a chain
is undone from the end. A cancelled document can be amended into a new draft
named `<name>-1`. "Make" (`POST …/{id}/make/{target}`) drafts the next
document for whatever is still open, for example a delivery note for
undelivered order lines.

Each submit or cancel runs in one database transaction, and the documents,
ledger rows and stock bins it touches are locked. Naming-series counters are
locked until commit, so numbers have no gaps.

**Postings** (perpetual inventory):

| Document | Debit | Credit |
| --- | --- | --- |
| Delivery Note | Cost of Goods Sold | Stock In Hand (moving-average value) |
| Sales Invoice | Debtors (party) | Sales, Output Tax |
| Purchase Receipt | Stock In Hand | Stock Received But Not Billed |
| Purchase Invoice | Stock Received But Not Billed (stock items) or Purchase Expenses, Input Tax | Creditors (party) |
| Payment Entry | Bank or Cash / party account | party account / Bank or Cash |
| Stock Entry | Stock In Hand or Stock Adjustment | Stock Adjustment or Stock In Hand |

**Permissions.** As in ERPNext, the permissions follow the module a document belongs
to. Each area (`selling`, `buying`, `stock`, `accounts`) has `<area>:read`,
`<area>:write` (drafts) and `<area>:submit` (submit and cancel) permissions.
`erp:read` lists companies and masters, `erp:masters` edits customers,
suppliers and items, and `erp:setup` manages companies, accounts and
warehouses. Delivery notes, receipts and stock entries belong to `stock`.
Invoices and payments belong to `accounts`.

| Role | ERP permissions |
| --- | --- |
| Platform Admin, Organization Admin | Everything |
| Sales Manager | Selling; read stock and accounts |
| Purchase Manager | Buying; read stock and accounts |
| Stock Manager | Stock; read selling and buying |
| Accounts Manager | Accounts; read selling, buying and stock |

Other roles have no ERP access. Every permission check filters by the
caller's organization, and records of another tenant return 404. Creating,
updating, submitting, cancelling and amending a document, as well as each
denial, are audited.

| Method and path | Purpose |
| --- | --- |
| `GET/POST /api/v1/erp/companies`, `GET …/{id}/accounts` | Companies and their chart of accounts |
| `GET/POST/PUT /api/v1/erp/{customers,suppliers,items}` | Masters (disable instead of delete) |
| `GET/POST/PUT /api/v1/erp/warehouses` | Warehouses |
| `GET/POST /api/v1/erp/documents/{doctype}` | List or create drafts of `quotation`, `sales-order`, `delivery-note`, `sales-invoice`, `purchase-order`, `purchase-receipt`, `purchase-invoice`, `stock-entry`, `payment-entry` |
| `GET/PUT/DELETE …/{doctype}/{id}` | Read a document; edit or delete a draft |
| `POST …/{doctype}/{id}/{submit,cancel,amend}` | Lifecycle |
| `POST …/{doctype}/{id}/make/{target}` | Draft the next document |
| `GET /api/v1/erp/reports/{report}?company_id=…` | Reports; periods default to the year to date |

Amounts are decimals, serialized as strings. Not yet supported: multiple
currencies, price lists, tax templates with several taxes, back-dated stock
reposting, serial and batch numbers, manufacturing and HR. A stock item
billed on a purchase invoice should be received with a purchase receipt.

