# NJ Public Finance Observatory — Education Pilot

Private collaboration workspace for a small school-budget explorer. This is a **scaffold, not a working model**. The existing NJ-PFO public repo and site are separate and unchanged.

## Scope
Start with Princeton Public Schools and comparable year-over-year school-district appropriations. Help a resident identify what changed, understand the basis of the numbers, open the original public document, and formulate an answerable question for the Board of Education. No municipal ranking, tax advice, or unsupported claim of waste or causation. Construction is outside this pilot.

## Architecture
```
Official NJDOE/district budget PDFs
  -> ingest / normalize / validate
  -> comparable records (data contract)
  -> change detection (absolute and percent, transparent flags)
  -> grounded resident questions (known vs unknown + source links)
  -> local API or static JSON -> student-built UI
```

- `data/seed_records.csv`: two verified example rows from official state budget PDFs.
- `src/nj_pfo_education/schema.py`: interfaces and typed record contracts.
- `src/nj_pfo_education/ingest.py`: TODO ingestion/validation.
- `src/nj_pfo_education/changes.py`: TODO comparison and flagging.
- `src/nj_pfo_education/questions.py`: TODO evidence-grounded question model.
- `tests/`: starter smoke test; add real behavioral tests as work progresses.
- `HANDOFF.md`: implementation checklist and acceptance criteria.

## Start locally
Python 3.11+ recommended. No production dependencies are selected yet.

```bash
git clone https://github.com/SidChellappan/nj-pfo-education-pilot.git
cd nj-pfo-education-pilot
python -m venv .venv
python -m pip install -e .
python -m unittest discover -s tests -v
```

Activate your virtual environment before installing (Windows: `.venv\Scripts\Activate.ps1`; macOS/Linux: `source .venv/bin/activate`). The smoke test checks that the starter modules import and that the reference fixture is present. It does not claim the model works. Do not deploy or merge into the public Observatory without review.

## Collaboration
Use a working branch and a pull request for each milestone. Keep document sources, methodology, tests, and draft outputs reproducible. Do not commit credentials, real personal data, or private interview notes. This initial scaffold was prepared with assistant help; Siddharth and Michael own and document the actual implementation and research contributions.
