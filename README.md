# KnowledgeGraph AI

A local-first document intelligence portfolio MVP. Ingest TXT, Markdown and searchable PDFs, see a real entity/relationship graph, and retrieve cited evidence using TF-IDF or graph-enhanced multi-hop search. No API credentials or external model calls.

## Quick start

Requires Python 3.10+.

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 and press **Load synthetic enterprise corpus**. The UI has separate project identifiers, upload, graph and cited query results. Browse API docs at http://127.0.0.1:8000/docs. The graph is durable in local SQLite, and re-ingesting a same-named document replaces its chunks/edges transactionally.

### Demo presentation (90 seconds)
1. Load the corpus: eleven extracted relationships across four enterprise documents.
2. Ask “Which team manages the database behind Billing Gateway?” with hybrid retrieval. Show cited evidence and two-hop traversals.
3. Switch to lexical mode to compare the retrieved evidence. Ask “What does Unknown Portal use?” to demonstrate abstention.
4. Create a second project and demonstrate separation. Upload a new text document containing e.g. “Orders Service uses Orders Database.” Verify the new node/edge.
5. Describe the measured benchmark rather than claiming untested model quality.

## Architecture
```text
Upload → bounded document parser → sentence-aligned chunks → SQLite (documents/chunks/edges)
                                               └→ capitalized entity + relation rules
Question → TF-IDF lexical ranking + named entity seed → bounded two-hop BFS
         → boosted evidence ranking → citations and paths → browser visualization
```
The hybrid rank adds distance-decayed graph relevance to lexical cosine similarity. Every path edge originates in an ingested chunk; displayed evidence is verbatim with source filename, page/section, and chunk ordinal. The engine abstains on low-overlap queries and some unknown named entities rather than synthesizing unsupported factual prose. It is an extractive GraphRAG-inspired retrieval MVP, not a general reasoning LLM.

## Measured benchmark
Run `python benchmark.py`. Five authored synthetic questions, gold document sets, same corpus and top-2 documents for both methods; per-question outputs in `benchmark-results.json`. Measure mean document recall@2 (fraction of each question's relevant documents retrieved).
- Lexical TF-IDF: **0.90**
- Hybrid lexical + graph: **1.00**

This is a tiny hand-authored benchmark, not a representative production evaluation. No neural embeddings, no general NER quality claim, no latency or precision claims. Further evaluation should use unseen documents, manually labeled answer spans, precision, faithfulness and latency.

## Tests and migration
```bash
python -m unittest discover -s tests -v
python benchmark.py
python export_graph.py enterprise-demo
```
CSV export contains only the local selected project's subject, relation, object and numeric chunk evidence reference. To migrate to Neo4j later, import that CSV with a fixed generic RELATES edge type, storing relation and evidence ID as properties. For example, after putting CSV in a configured Neo4j import directory:
```cypher
LOAD CSV WITH HEADERS FROM 'file:///graph-edges.csv' AS row
MERGE (a:Entity {name: row.subject})
MERGE (b:Entity {name: row.object})
MERGE (a)-[:RELATES {relation: row.relation, chunk: row.chunk}]->(b)
```
Actual Neo4j connection/import was not executed or configured.

## Boundaries and next upgrades
- Ingestion cap: 2 MB, 50 PDF pages, 500K extracted characters per page, 1000 chunks; scanned images need OCR. PDF parsing is not sandboxed; use trusted sample documents only.
- Capitalized-name relation extraction uses a small explicit verb vocabulary; compound/coreferential facts, negations and arbitrary phrasing need stronger NLP. Evidence retrieval and abstention are heuristic, not proof of truth.
- SQLite is real durable local storage; project tags separate queries, but are **not** per-user authorization. Bind to localhost; no production authentication, encryption, malware scanning or public deployment.
- No secrets/API keys required; uploaded content is retained locally in `knowledge.db`. Only upload non-sensitive documents you have permission to use. To remove all local sample data, stop the server and remove that generated database yourself.
- Next: evaluate a Hugging Face sentence-transformer, replace rules with constrained source-backed extraction, add Neo4j adapter and independent benchmark. Add multi-user authorization and isolated parsers before hosted deployment.

## Optional AI and graph integrations (second milestone)

All default operation remains local/extractive. The UI explicitly labels related excerpts (not factual synthesis), abstains for some unknown interrogative terms, and clears stale evidence on a project switch. The edge extractor only accepts complete recognized declarative clauses, excluding obvious questions, negation and uncertainty. It is not comprehensive language understanding.

- **Actual local MCP:** install `mcp`, run `python mcp_server.py` as a stdio MCP server. One tool: `search_knowledge(project, question, method="hybrid", k=5)`; lexical or hybrid only, k 1–10. It opens the existing local `knowledge.db` in SQLite read-only mode and returns structured cited excerpts and paths; no credentials, provider, writes or arbitrary filenames. `python mcp_smoke.py` explicitly creates a small synthetic project and exercises the real local SDK client/server.
- **Optional neural retrieval:** install `sentence-transformers` and `numpy` separately; set `KG_LOCAL_EMBEDDING_MODEL` to an independently acquired, trusted local model directory. Choose neural or neural+graph retrieval. The adapter uses CPU SentenceTransformers with local_files_only and trust_remote_code=False, bounded to 2000 chunks, cosine over actual model vectors. No automatic downloads or substitution if unavailable. Vectors are recomputed per query; a persistent index/cache is a future optimization. The generic SentenceTransformers backend remains unqualified; see the separately qualified CPU ONNX backend below. Model weights are NOT included.
- **Optional Groq quote selection:** set `KG_ENABLE_GROQ=1`, `KG_GROQ_API_KEY`, `KG_GROQ_MODEL` locally. Then explicitly check the external generation box per query, which sends the question and retrieved excerpts to the fixed Groq-compatible endpoint. Only use non-sensitive documents with permission. The provider must return known source IDs and exact contiguous quotes. Unknown IDs, invented wording or unavailable service yield visibly labeled extractive fallback; a quote is not proof that it answers the question. No actual API key or call was used in this project; HTTP contract verified through mock transport.
- **Optional Neo4j:** install `neo4j`; set `KG_ENABLE_NEO4J=1`, `KG_NEO4J_URI`, `KG_NEO4J_USER`, `KG_NEO4J_PASSWORD` and optionally `KG_NEO4J_DATABASE` for your own intended service. `python neo4j_adapter.py mirror enterprise-demo` mirrors typed entities/edges (no raw document text) into parameterized project/snapshot-scoped KGEntity/KG_RELATION records; `python neo4j_adapter.py read enterprise-demo` reads only that project's current mirror. Previous snapshots remain; no deletion. Use a dedicated demo database with appropriate access controls. SQLite remains authoritative. Driver API exercised using fake sessions only, no actual live service.
- Test the follow-up: `python -m unittest discover -s tests -v` (10 cases, optional numpy test skips without it), `node tests/ui_race_test.js` (actual inline JS with delayed mock fetch), `python mcp_smoke.py` (MCP installed). Benchmark unchanged after correctness fixes: lexical 0.90 vs hybrid 1.00 on the same five authored questions.
- All optional packages are listed in `requirements-optional.txt`; install individually to avoid unnecessary large dependencies. No public deployment, paid service or external model inference call. The separately documented public ONNX model was acquired for local CPU qualification.

## Actual CPU neural model qualification (third milestone)

The source now has a **genuine local neural embedding route**, verified on the cloud computer with no external inference API. The model is [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/e9a7bebe3474e74e8193da1a05abb5b5291dcb6a), Apache-2.0, revision `e9a7bebe3474e74e8193da1a05abb5b5291dcb6a`. The original public [ONNX artifact](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/blob/e9a7bebe3474e74e8193da1a05abb5b5291dcb6a/onnx/model.onnx) is 90,405,214 bytes. ONNXRuntime CPU 1.20.1 and tokenizers 0.21.0 with numpy 2.3.5 were used; no Torch/CUDA. Seven extra public Linux wheels totaled about 17MB in this environment. Exact local SHA-256, sizes, license and wheel names are recorded in `onnx-acquisition.json`. The ONNX hash matches Hugging Face's linked-content ETag; this is a content check, not a comprehensive supply-chain security audit.

**Separately install and acquire the model only if you choose the neural mode.** In the project's Python 3.12 environment, `pip install -r requirements-onnx.txt` (CPU packages; platform wheel availability varies). Download these two exact revision files into a new local model folder. The file names must be `model.onnx` and `tokenizer.json`:

```bash
mkdir -p models/minilm
curl --fail --location --max-time 120 --max-filesize 105000000 'https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/e9a7bebe3474e74e8193da1a05abb5b5291dcb6a/onnx/model.onnx' -o models/minilm/model.onnx
curl --fail --location --max-time 30 --max-filesize 2000000 'https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/e9a7bebe3474e74e8193da1a05abb5b5291dcb6a/tokenizer.json' -o models/minilm/tokenizer.json
sha256sum models/minilm/model.onnx models/minilm/tokenizer.json
```

Expected SHA-256:
- model.onnx: `6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452`
- tokenizer.json: `be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037`

The adapter verifies both hashes and model size before loading, requires CPUExecutionProvider, validates input/output schema and uses 256-token truncation, attention-mask mean pooling and L2 normalization in batches of 16. It performs no download or remote code execution. Use a trusted local model directory, not untrusted user uploads. To use the mode on Linux/macOS:

```bash
export KG_EMBEDDING_BACKEND=onnx
export KG_LOCAL_EMBEDDING_MODEL="$PWD/models/minilm"
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Windows PowerShell: use `curl.exe`, compare `Get-FileHash -Algorithm SHA256`, set `$env:KG_EMBEDDING_BACKEND="onnx"` and `$env:KG_LOCAL_EMBEDDING_MODEL=(Join-Path (Get-Location) "models\minilm")`. The exact Windows native wheel path has not been tested.

Choose **Offline neural** or **Offline neural + graph**. To repeat qualification on the same authored synthetic corpus:

```bash
python qualify_onnx.py models/minilm
```

Actual result in `onnx-qualification.json`: finite 384-D unit vectors (3 synthetic sentence probe), maximum unit-norm error about 6e-8, relevant paraphrase cosine about 0.595 vs unrelated cosine about -0.017. Same five-question document recall@2: lexical 0.90, lexical+graph 1.00, neural 0.90, neural+graph 1.00. An actual local HTTP neural+graph query returned both gold documents. This tiny benchmark shows working neural retrieval, not generalized dominance over TF-IDF. It does not establish an LLM's generation quality. The model is not a chat model. The optional Groq and Neo4j integrations are still not live-qualified.

## Docker and continuous integration (portfolio packaging)

Optional Docker Desktop (Windows) or Docker Engine (Linux/macOS) installed separately. Build from the project root:

```bash
docker build -t knowledgegraph-ai .
docker run --rm --name knowledgegraph-ai -p 127.0.0.1:8000:8000 --mount type=volume,src=kg-data,dst=/app/storage knowledgegraph-ai
```

Open http://127.0.0.1:8000. The image installs only base Python dependencies, starts as non-root, uses `/app/storage/knowledge.db` in a named volume and keeps external integrations disabled. This Docker command works as written in PowerShell too. Stop with Ctrl+C or `docker stop knowledgegraph-ai`. Container port 8000 maps **only to host loopback** with the shown command; do not change it to a public binding. The named volume retains uploaded documents; treat it as sensitive and retain or remove it deliberately. Do not mount unrelated host paths. Outside Docker, the existing local `knowledge.db` default is unchanged; an operator may set `KG_DB_PATH` to an absolute intended database filename under a prepared writable directory. MCP uses the same configured DB path in read-only mode, and the project/API does not accept a database path argument. MCP stdio clients must explicitly pass the same absolute KG_DB_PATH in their child-process environment (the SDK does not automatically inherit arbitrary variables); the included smoke client passes only that explicit setting, not provider credentials.

The GitHub Actions workflow `.github/workflows/ci.yml` runs the Python tests, Node UI race regression, genuine local stdio MCP smoke and synthetic benchmark on push/PR, with read-only repository token permissions and external providers off. CI installs ordinary dependencies but does not download model weights, request API keys or use a live external AI or Neo4j service.

The Docker executable was unavailable in the cloud qualification environment, so the image build and container smoke have not run. Workflow YAML syntax and the exact local test commands were checked; hosted GitHub Actions has not run and no repository was pushed or deployed.
