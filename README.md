# NJ Public Finance Observatory — Education Pilot

## Local Princeton spending monitor

The historical monitor extends the two-year model with versioned NJDOE reports, separate proposed and actual series, source coverage, and screening in both directions. From this repository root, install the monitor dependency and run the local entry point.

```powershell
python -m pip install -e ".[monitor]"
python -m nj_pfo_education.monitor refresh
python -m nj_pfo_education.monitor serve --port 8765
```

Review [the localhost monitor](http://127.0.0.1:8765/). Four dated NJDOE archive captures anchor the series in 2015–16. Running `refresh` again checks the live state indexes for new or revised reports and reuses validated archival captures. The original runner command below continues to reproduce the two-year demo.

## GitHub Pages snapshot

The [public demo](https://sidchellappan.github.io/nj-pfo-education-pilot/) serves a verified data snapshot. To rebuild the files for the `gh-pages` branch after a successful local source refresh, run:

```powershell
python -m nj_pfo_education.monitor build-pages --output outputs/pages
```

The publishing root contains `index.html`, the frontend assets, and the public history and coverage downloads. The localhost monitor has the live source-refresh control.

## Private visit counts

The separate `analytics/` Vercel function records one visit when the published monitor loads successfully, including when opened in a new tab. Browser reloads are skipped. Its new-user count estimates first-time browsers using a local storage marker. The counter stores totals and a bounded log of recent request IDs in the project's **private** Blob store. The public collector accepts visits and returns an empty response.

The project owner can sign in to [Manage Blobs](https://vercel.com/sidchellappan-6910s-projects/princeton-monitor-visits/stores/blob/store_sQGvVgfyd19FfitV/manage-blobs) and open `princeton-visit-totals.json`. In that file, `totalVisits` is the number of recorded page loads and `newUsers` is the first-time browser estimate. Clearing site storage or using another browser can start a new marker. The dashboard preview can lag by about a minute. Visit counting begins when the Pages build with the collector endpoint is published.

Deploy `analytics/` to the counter project, attach a private Vercel Blob store to its Production environment, and redeploy the collector after attaching the store. Once the endpoint accepts and stores a visit, rebuild the Pages branch with:

```powershell
python -m nj_pfo_education.monitor build-pages --output outputs/pages --visit-endpoint https://princeton-monitor-visits.vercel.app/api/visits
```

The analytics tests run with `npm test` from `analytics/`.

Private collaboration workspace for a small school-budget explorer. This repository contains the working source-grounded budget comparison model (ingest, validation, change screening, resident question generation, and JSON export). The existing NJ-PFO public repo and site are separate and unchanged.

## Scope
Start with Princeton Public Schools and comparable year-over-year school-district appropriations. Help a resident identify what changed, understand the basis of the numbers, open the original public document, and formulate an answerable question for the Board of Education. No municipal ranking, tax advice, or unsupported claim of waste or causation. Construction is outside this pilot.

### Verified Data Scope
Current verified records cover **Princeton Public Schools (District ID `4255`)** across **4 General Fund appropriation categories** and **2 fiscal years (`2025-26` and `2026-27`, `original_budget` / `Proposed` stage)**, extracted directly from official New Jersey Department of Education (NJDOE) User Friendly Budget (UFB) Summaries (`UFB26_4255.pdf` p. 5 and `UFB27_4255.pdf` p. 4):

- **Student Transportation Services (`11-000-270-XXX`)**: `$6,374,310` (2025–26 Proposed) → `$7,003,823` (2026–27 Proposed) | `+$629,513` (`+9.88%`)
- **Regular Programs-Instruction (`11-1XX-100-XXX`)**: `$29,701,658` (2025–26 Proposed) → `$29,549,428` (2026–27 Proposed) | `-$152,230` (`-0.51%`)
- **Special Education-Instruction (`11-2XX-100-XXX`)**: `$10,316,032` (2025–26 Proposed) → `$10,940,393` (2026–27 Proposed) | `+$624,361` (`+6.05%`)
- **Personal Services-Employee Benefits (`11-XXX-XXX-2XX`)**: `$20,684,860` (2025–26 Proposed) → `$22,984,358` (2026–27 Proposed) | `+$2,299,498` (`+11.12%`)

## Architecture

```text
Official NJDOE/district budget PDFs
  -> ingest / normalize / validate
  -> comparable records (data contract)
  -> change detection (absolute and percent, transparent flags)
  -> grounded resident questions (known vs unknown + source links)
  -> local API or static JSON -> student-built UI
```

- `data/seed_records.csv`: two verified transportation reference rows from official state budget PDFs.
- `data/princeton_budget_normalized.csv`: eight verified source-backed rows across four Princeton Public Schools categories (`2025-26` and `2026-27`).
- `src/nj_pfo_education/schema.py`: interfaces and typed record contracts (`SourceRef`, `BudgetRecord`, `BudgetChange`, `ResidentQuestion`).
- `src/nj_pfo_education/ingest.py`: CSV ingestion, `Decimal` currency parsing, provenance checks, and duplicate key validation.
- `src/nj_pfo_education/changes.py`: adjacent-year comparison, zero/negative/missing baseline handling, and configurable threshold screening.
- `src/nj_pfo_education/questions.py`: neutral, category-specific Board of Education question templates with `SourceRef` citations.
- `src/nj_pfo_education/runner.py`: end-to-end `argparse` CLI runner exporting structured JSON.
- `tests/`: standard-library `unittest` suite (`test_scaffold.py`, `test_ingest.py`, `test_changes.py`, `test_questions.py`, `test_runner.py`).
- `HANDOFF.md`: implementation checklist and acceptance criteria.

## Start locally
Python 3.11+ recommended. Uses Python's standard library only (no third-party runtime dependencies required).

```bash
git clone https://github.com
cd nj-pfo-education-pilot
python -m venv .venv
python -m pip install -e .
python -m unittest discover -s tests -v
```

Activate your virtual environment before installing (Windows: `.venv\Scripts\Activate.ps1`; macOS/Linux: `source .venv/bin/activate`). If running without an editable install, set `PYTHONPATH=src` (Windows PowerShell: `$env:PYTHONPATH="src"; python -m unittest discover -s tests -v`).

### Running the Model
Run the end-to-end pipeline from the repository root with configurable screening thresholds:

```bash
python -m nj_pfo_education.runner --input data/princeton_budget_normalized.csv --output outputs/results.json --min-dollars 100000 --min-percent 5
```

(On Windows PowerShell without `pip install -e .`, prepend `$env:PYTHONPATH="src"; `.)

To run against the 2-row transportation seed fixture only:

```bash
python -m nj_pfo_education.runner --input data/seed_records.csv --output outputs/results.json --min-dollars 100000 --min-percent 5
```

## Screening Thresholds & Output Format

### Chosen Thresholds
- **Default criteria**: `--min-dollars 100000` (`$100,000`) **AND** `--min-percent 5` (`5%`), evaluated inclusively (`delta_usd > 0`, `delta_usd >= min_dollars`, and `percent_change >= min_percent`).
- **Interpretation**: Thresholds serve strictly as a transparent screening filter to identify notable year-over-year increases for public Board of Education questions. Flagged items are **not** statistical outliers or evidence of waste, and unflagged changes or decreases remain visible in the output.

### JSON Output Schema
The runner writes a UTF-8 JSON file containing `config`, `summary`, `warnings`, `comparisons`, and `unmatched_records`. Monetary `Decimal` values are stored as strings to preserve exact precision:

```json
{
  "config": {
    "min_dollars": "100000",
    "min_percent": "5"
  },
  "summary": {
    "total_records": 2,
    "total_comparisons": 1,
    "flagged_comparisons": 1,
    "unmatched_records": 0,
    "warnings_count": 0
  },
  "warnings": [],
  "comparisons": [
    {
      "district_id": "4255",
      "district": "Princeton Public Schools",
      "account_code": "11-000-270-XXX",
      "category": "Student Transportation Services",
      "prior_year": "2025-26",
      "current_year": "2026-27",
      "stage": "original_budget",
      "status": "comparable",
      "prior_amount_usd": "6374310",
      "current_amount_usd": "7003823",
      "delta_usd": "629513",
      "percent_change": "9.88",
      "flagged": true,
      "flag_reason": "Increase of \$629,513.00 (9.88%) meets or exceeds screening thresholds (\$100,000.00 and 5%).",
      "observed_change": "Student Transportation Services (11-000-270-XXX, original_budget) increased by \$629,513 (9.88%), from \$6,374,310 in 2025-26 to \$7,003,823 in 2026-27.",
      "explanation_status": "unknown",
      "question": "What portion of the \$629,513 (9.88%) increase in Student Transportation Services (11-000-270-XXX) between 2025-26 and 2026-27 is attributable to contracted route rates, new or modified bus routes, or changes in eligible student ridership?",
      "sources": [
        "<prior_source_url>",
        "<current_source_url>"
      ],
      "source_details": [
        {
          "url": "<prior_source_url>",
          "page": 5,
          "column": "Proposed",
          "document_year": "2025-26"
        },
        {
          "url": "<current_source_url>",
          "page": 4,
          "column": "Proposed",
          "document_year": "2026-27"
        }
      ]
    }
  ],
  "unmatched_records": []
}
```

## Limitations
- **Unknown causal explanations (`explanation_status = "unknown"`)**: UFB summary PDFs report aggregate line-item appropriations only; the model generates neutral questions for public inquiry and never asserts confirmed causes.
- **Rolled-up UFB account codes**: Summary line items use masked account codes (e.g., `11-000-270-XXX`) that combine sub-accounts (salaries, contracted services, aid-in-lieu) only separable in full detailed district budgets.
- **Same-stage comparisons only**: Adjacent-year comparisons require identical `stage` values (`original_budget`, `revised_budget`, or `actual`). Cross-stage or non-adjacent pairs are reported as `incomparable`, and single-year rows are listed under `unmatched_records`.
- **State on-behalf payments excluded**: Per NJDOE UFB conventions, `11-XXX-XXX-2XX` reflects district-paid employee benefits and excludes State on-behalf TPAF pension and Social Security contributions.

## Collaboration
Use a working branch and a pull request for each milestone. Keep document sources, methodology, tests, and draft outputs reproducible. Do not commit credentials, real personal data, or private interview notes. Do not deploy or merge into the public Observatory without review. This initial scaffold was prepared with assistant help; Siddharth and Michael own and document the actual implementation and research contributions.
