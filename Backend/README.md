# Backend — Cohort Refinement Assistant

Python Flask backend with LangGraph-orchestrated AI agents for cohort definition refinement.

## Cohort Workflow

The browser pauses after inference, expansion, and drafting. The draft shows the
search terms the user is approving alongside the eligibility and timing rules.
For ambiguous or missing terms, the draft review also shows catalog alternatives.
A mapping approval applies to one term and preserves the draft. A related concept
that may change eligibility goes through a draft correction and approval.

| Agent | Prompt | Purpose |
|-------|--------|---------|
| `inference_agent` | `study_inference.txt` | Infer study type, population, exposure, outcome |
| `expansion_agent` | `criteria_expansion.txt` | Expand criteria across 10 dimensions |
| `drafting_agent` | `cohort_draft.txt` | Produce structured cohort definition |
| `terminology_agent` | — | Look up exact names or codes within the approved domain and attach recorded ICD codes by OMOP ID |
| `verification_agent` | — | Report observed catalog coverage and unresolved checks |

After drafting, the graph keeps the definition fixed. Missing and ambiguous
matches appear in the verification results. Catalog counts describe individual
concepts. Age eligibility, event ordering, observation time, and final cohort
counts require a patient-level OMOP query.

## Catalog Ingestion

At startup, `catalog_service.py` reads all CSVs from `catelogue/`:
- Domain summary, vocabulary usage
- Standard concepts (conditions, drugs, procedures, devices, visits)
- Source code coverage (conditions, measurements, drugs, procedures, devices, visits)
- Demographic coverage (gender, race, ethnicity)
- Note/NLP presence

The workflow uses SQLite for exact catalog queries and the condition source
coverage CSV for recorded ICD-10-CM codes and the ICD-9-CM fallback.
Each new review starts with a new inference call. Approving each stage runs the
next stage, and final approval runs new catalog queries and reads the ICD
source coverage CSV for that terminology pass.

### i2b2 ontology

Import an i2b2 CSV export with `C_FULLNAME` and `C_NAME` columns from the project root.

```sh
python Backend/import_i2b2_ontology.py /path/to/i2b2_ontology_data
```

The command builds `database/i2b2_ontology.sqlite3` next to the default CORA
database. Set `I2B2_DB_PATH` to use a different location. Rerun the import to
replace the index when the export changes.

Results show matching i2b2 names and hierarchy paths for the same vocabulary
code. If a diagnosis has no direct match, CORA checks its recorded ICD source
codes and labels those paths separately. Codes embedded in a parent path and
labels without vocabulary evidence are excluded from matching.

## Prompt System

All prompts are stored in `prompts/` as editable `.txt` files. Prompts use:
- **Graph-of-Thought**: Study inference (step-by-step reasoning)
- **Structured Output**: Criteria expansion, cohort drafting (JSON output)

## API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Health check |
| `/api/catalog/summary` | GET | EHR domain summary |
| `/api/refine-cohort/review` | POST | Review inference, expansion, and drafting before automatic refinement |
| `/api/refine-cohort` | POST | SSE streaming refinement |
| `/api/refine-cohort-sync` | POST | Synchronous refinement |
| `/api/refine-cohort/export-pdf` | POST | Download a report from the final cohort definition, terminology mappings, and verification results |

The browser starts the review with `{"action":"start","user_input":"…","model":"…"}`.
Each response includes a proposal, a review ID, and a version. Send the current
`review_id` and `version` with the `approve`, `revise`, or `discard` action.
`revise` also takes a plain-language `correction` and returns a new proposal for
the same stage. Approving the draft starts the automatic catalog checks and
streams their progress and result. The draft also accepts `catalog_choice` with
an `issue_id` and approved `concept_id`. Send `null` as the concept ID to undo a
mapping decision. A draft correction refreshes the catalog suggestions and keeps
mapping decisions for unchanged questions. If final approval reaches unresolved
catalog mappings, CORA returns the current draft and the terms that need review.
To continue with them unresolved, send `approve` with the returned version and
the listed issue IDs in `unresolved_mapping_ids`. Paused reviews expire after two hours of
inactivity. The two batch endpoints support clients that run the full workflow
without the browser reviews.

## Configuration

All settings in `.env`:
```
GOOGLE_API_KEY=...
OPENAI_API_KEY=...
LLM_MODEL=gpt-6-luna
SQLITE_DB_PATH=./database/cohort.db
```

CORA defaults to GPT-6 Luna with high reasoning effort. The browser model picker
also offers Gemini 3.1 Flash-Lite Preview.
