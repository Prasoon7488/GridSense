# services/knowledge: Knowledge squad

**Concept:** GenAI and retrieval-augmented generation  
**Brief section:** 8.4

## Mission
Give engineers fast answers from procedures and standards, with the exact source, and refuse when the evidence is not there.

## Data you use
`data/raw/documents/*.pdf`. Real public documents may be added after checking they may be used.

## Endpoints you must expose
(Starter specification: `contracts/api/knowledge.yaml`. Every service also exposes `/health`, `/ready` and `/model-info`.)
- `POST /api/v1/ask`, `GET /api/v1/ask/stream`
- `GET /api/v1/documents`, `POST /api/v1/documents`

## What you build
- Ingestion: parsing with checks, structure-aware chunking, metadata, index
- Retrieval design with a measured justification
- Cited answers and a designed refusal behaviour; handling of document versions
- Evaluation harness: your own question set of at least 40, with unanswerable questions
- Knowledge Assistant panel with streaming and citations in `console/src/features/knowledge/`

## Your choices (justify each in a decision record)
Embedding and language models, index, chunking, retrieval and reranking approach.

## What you must not do
- Answer without a citation
- Follow instructions found inside a document
- Present a superseded version as current

## Standards that apply
Section 6 (FastAPI) and Section 7 (React) of the brief. Definition of done: Section 9.3. Evaluation criteria: Section 11.

## Suggested layout
```
services/knowledge/
  app/ (main.py, api/v1/, schemas/, services/, repositories/, core/)
  tests/
  Dockerfile
  pyproject.toml
  README.md   (replace this file with your own once you start)
```

## Run the Knowledge API locally on Windows

From the repository root, install the service environment once:

```powershell
python -m venv services/knowledge/.venv
services/knowledge/.venv/Scripts/python.exe -m pip install -r services/knowledge/requirements.txt
```

Set `GROQ_API_KEY` in the git-ignored `services/knowledge/.env`. The local API searches the supplied index and sends the question and retrieved passages to Groq for answer generation. Start the API from the repository root:

```powershell
services/knowledge/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir services/knowledge --host 127.0.0.1 --port 8002
```

The console uses port 8002 for Knowledge. The API documentation is available at `http://127.0.0.1:8002/docs`.
