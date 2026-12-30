# Michael's step-by-step build guide

**Goal:** Build the model that powers NJ-PFO's education-spending pilot. Work through the checkpoints in order. Every checkpoint ends with something you can run or show Sid. The model is not implemented yet; the repository contains starter interfaces, sample records, and two smoke tests. Your job is to write the working logic, add evidence, and test it.

## 0. Understand what we are building (before coding)

Parents and taxpayers often do not have time to dig through dense school budget documents. NJ-PFO should make it easy to see:
1. What expenditure category changed between two budget years?
2. By how much, in dollars and percentages?
3. Where did those numbers come from?
4. What specific, fair question could a resident ask the Board of Education?

The MVP is a **deterministic data analysis and question-generation model**, not a trained neural network or a chatbot that guesses explanations. The first version can run completely in Python without paying for an API. Sid will work on the resident-facing presentation and integration.

### One real example

The NJDOE User-Friendly Budget reports list Princeton's Student Transportation Services (account 11-000-270-XXX):

| Fiscal year | Original budget appropriation |
| --- | ---: |
| 2025–26 | $6,374,310 |
| 2026–27 | $7,003,823 |

Dollar difference = $7,003,823 − $6,374,310 = **$629,513**.

Percentage change = $629,513 / $6,374,310 × 100 = approximately **9.88%**.

The two figures are *budgeted appropriations*, not actual expenditures. The records use the same current-year printed "Proposed" column. The [NJDOE index](https://nj.gov/education/budget/ufb/2627/index.shtml) describes the published figures as based on original operating budgets certified for taxes.

Sources: [2025–26 PDF, p. 5](https://www.nj.gov/education/budget/ufb/2526/reports/21/UFB26_4255.pdf#page=5); [2026–27 PDF, p. 4](https://nj.gov/education/budget/ufb/2627/reports/21/UFB27_4255.pdf#page=4).

The resulting question could be: "What share of the $629,513 transportation budget increase reflects changes in contract rates, routes, or enrollment?"

Notice the distinction: the model identifies the increase. It does **not** know the cause.

- [ ] Explain the preceding example in your own words to Sid.

## 1. Set up your workspace

- [ ] Accept the invitation to the private repository from GitHub notifications/email. Sign into your own GitHub account, V-TexMichael.
- [ ] Install Python 3.11 or newer and Git if they are not already installed.
- [ ] Open a terminal in the folder you want to work in. Copy these commands one at a time.

```bash
git clone https://github.com/SidChellappan/nj-pfo-education-pilot.git
cd nj-pfo-education-pilot
git switch -c feature/education-model
python -m venv .venv
```

If the branch already exists on your computer, switch to it instead of creating it again. Activate the virtual environment:

Windows PowerShell:
```powershell
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:
```bash
source .venv/bin/activate
```

If PowerShell blocks activation, do not change machine-wide policy. You can run the virtual environment's Python executable directly instead.

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

Expected: the starter smoke tests pass. This only proves that the scaffold can be imported and the sample fixture exists, not that the model works.

- [ ] Verify `git branch --show-current` is feature/education-model.
- [ ] Confirm the two starter tests run.
- [ ] Tell Sid if blocked (e.g. private repo invite not accepted, Python missing).

## 2. Understand and collect the data

Open `data/seed_records.csv` and `data/README.md` before writing code.

A record has one district, one fiscal year, one account, and one budget stage. The monetary unit is US dollars.

| Field | Meaning |
| --- | --- |
| district_id | NJDOE district identifier, stored as text |
| district_name | Human-readable name |
| fiscal_year | School fiscal year, e.g. 2026-27 |
| account_code | Budget line identifier printed in document |
| category | Consistent descriptive label |
| amount_usd | Exact decimal amount; blank means missing or unknown |
| stage | original_budget, revised_budget or actual; do not mix |
| source_url | Direct authoritative document URL |
| source_page | One-based PDF page |
| source_column | The exact printed column used (e.g. Proposed) |
| document_year | The report year |

**Why match stages?** A proposed appropriation is an estimate; actual spending is what occurred. Comparing one district's actual expenses to another's proposed expenses does not measure the same thing.

### Collect the smallest useful dataset

- [ ] Open both source PDFs for the transportation seed. Locate account 11-000-270-XXX; verify the values against the printed columns.
- [ ] Use the official [Princeton budget archive](https://www.princetonk12.org/board/budget) and state [2026–27 district budget directory](https://nj.gov/education/budget/ufb/2627/index.shtml). Use the matching [2025–26 directory](https://www.nj.gov/education/budget/ufb/2526/index.shtml).
- [ ] Find two or three more matching line items. Good candidates are instruction, special education tuition, or employee benefits. Exact category names and accounting scope may differ; confirm the codes and definition.
- [ ] Append records for both years in the same format as the seed data, or save a second normalized CSV and document how it is combined. Do not rewrite the seed reference unnecessarily.
- [ ] Record source URL, PDF page and printed column for every extracted figure. If a number is absent, preserve missing status. Do not substitute zero.
- [ ] Keep a brief source manifest with the document title, URL, access date and any extraction ambiguity. If downloading public PDFs, keep them in data/raw/ (gitignored) and record SHA-256 hashes. Keep any private resident feedback out of Git entirely.

Checkpoint: approximately 6–8 real source-backed rows, representing three or four categories and two fiscal years. Fewer well-verified categories are better than guessed data.

## 3. Build the ingestion and validation layer

Work in `src/nj_pfo_education/ingest.py`. Read the data classes in `schema.py`. They are contracts: they specify what information each stage receives and returns.

### Implement load_records(path)

Task:
- [ ] Use Python's CSV reader to read the header and each row.
- [ ] Convert each row into a BudgetRecord and construct its SourceRef from the documented columns.
- [ ] Parse money with Decimal, not float. Decimal handles decimal currency quantities without ordinary binary floating-point rounding artifacts.
- [ ] Map an empty amount to None. A string "0" is a real zero; these are not interchangeable.
- [ ] Return a list of BudgetRecord objects. Bad numeric formats and missing required fields should produce understandable validation errors rather than silently coercing values.

### Implement validate_records(records)

- [ ] Verify district_id, account code, category and stage are valid/nonempty as appropriate.
- [ ] Verify fiscal-year format and sequence, report year, positive PDF page, source column and document URL. Prefer official sources; a syntactically valid URL alone does not prove provenance.
- [ ] Ensure no duplicates for the key (district_id, fiscal_year, account_code, stage). A duplicate may indicate double counting.
- [ ] Flag unusual values such as negative appropriations for review rather than guessing their meaning. Document what your validator accepts.
- [ ] Add automated tests for normal input, duplicate rows, blank amounts, exactly zero, malformed currency and missing source data.

Checkpoint: you can load valid fixture rows into Python records and deliberately invalid data produces a clear error. No hard-coded transportation logic.

## 4. Build the change-comparison layer

Work in `src/nj_pfo_education/changes.py`.

The compare(prior, current, min_dollars, min_percent) function returns a BudgetChange. It is the core of the model.

### First decide whether the comparison is valid

- [ ] Same district_id and equivalent account/category definition?
- [ ] Same budget stage?
- [ ] Adjacent fiscal years, ordered older then newer?
- [ ] Both amounts available?

If these are not true, return the appropriate status, missing or incomparable, and do not invent a numeric change. If a whole year/account record is missing, report it as an unmatched record in your runner rather than creating a fraudulent source row.

### Compute changes

For valid records:
- [ ] Compute delta_usd = current amount − prior amount.
- [ ] If the prior amount is positive, compute percent_change = (delta_usd / prior amount) × 100.
- [ ] If the prior amount is zero, return status zero_baseline and percentage None. Dollar difference can still be informative; do not report infinity or fabricate 100%.
- [ ] If the prior is negative or the definition is ambiguous, document how you flag this for review instead of treating the percentage as straightforward.
- [ ] Retain full Decimal precision and round only for display.

### Flag a change

Choose transparent, configurable screening thresholds. For example, a positive increase might be flagged only if **both** delta ≥ $100,000 and percent change ≥ 5%. Those values are illustrative; Sid and you choose the actual criteria. Do not call the threshold a statistical outlier or evidence of waste. Unflagged changes and decreases remain visible.

- [ ] Implement the screening rule and return flagged plus a human-readable flag_reason.
- [ ] Test at, above and below both thresholds.
- [ ] Make the runner accept thresholds as configuration or CLI arguments. No hard-coded condition specific to Princeton.

Checkpoint: transportation produces $629,513 and ~9.88% when tested, with the example threshold flagging the increase.

## 5. Build the resident-question layer

Work in `src/nj_pfo_education/questions.py`.

The generate_question(change) function returns a ResidentQuestion. Think of it as a structured output with the observed change, one clear resident question, explanation status, and cited evidence.

- [ ] Reject or return a transparent unavailable result for records without a meaningful comparison. Never generate a confident explanation when data is missing.
- [ ] Use simple category-specific question templates, not a generic AI answer. The model should fill in the observed numbers, category and fiscal year from the input.
- [ ] For transportation, possible questions ask about contract rates, routes or enrollment. For instructional spending, questions ask about staffing, enrollment or program changes. For tuition, questions ask about changes in placements or rates, without referring to individual students. These are possibilities to investigate, not confirmed causes.
- [ ] Cite both records via SourceRef and include explanation_status = "unknown" unless you have verified independent documentary evidence. Adding causal evidence is a later feature.
- [ ] Make the question neutral, specific, and useful at a Board of Education meeting. Avoid accusations or judgments about what ought to be cut.
- [ ] Test that figures and sources come from inputs and that unknown causes remain questions, not assertions.

Checkpoint: for the transportation example you can show the dollar/% increase, a fair question, and two clickable source citations.

## 6. Connect it into a single runnable model

Create a runner (e.g. `src/nj_pfo_education/runner.py`). You choose the implementation. It should:
1. Read and validate the normalized CSV.
2. Group by district, account, category and budget stage.
3. Sort each group by fiscal year.
4. Compare adjacent years; explicitly list unmatched or incomparable rows.
5. Generate a question for each flagged change with valid evidence.
6. Export structured results to JSON for Sid.

Example run command you can implement using argparse:

```bash
python -m nj_pfo_education.runner --input data/seed_records.csv --output outputs/results.json --min-dollars 100000 --min-percent 5
```

This runner does not exist yet; you must create it. Ensure its output directory is created safely. Use a standard JSON representation with Decimal monetary amounts stored as strings if needed to preserve precision. Give Sid this interface or agree on the schema together.

Example expected **shape**, not a completed output:

```json
{
  "district": "Princeton Public Schools",
  "category": "Student Transportation Services",
  "prior_year": "2025-26",
  "current_year": "2026-27",
  "stage": "original_budget",
  "prior_amount_usd": "6374310",
  "current_amount_usd": "7003823",
  "delta_usd": "629513",
  "percent_change": "9.88",
  "flagged": true,
  "explanation_status": "unknown",
  "question": "<generated neutral question>",
  "sources": ["<prior PDF>", "<current PDF>"]
}
```

Keep flags and reasons, including noncomparable records, in the full output schema. Do not limit results to the example. Test the runner with multiple categories.

Checkpoint: one command produces a JSON file that Sid can read; the JSON is grounded in source records and the thresholds are configurable.

## 7. Write actual tests (smoke tests are not enough)

Add tests in tests/ using the current standard-library unittest format. The original tests remain.

| Condition | Expected behavior |
| --- | --- |
| Transportation fixture | delta 629513; percent about 9.88%; flag with sample thresholds |
| Same amount | zero change; no positive flag |
| Decrease | negative dollar and percent change, retained |
| 100 to 110 | +10 dollars, 10% |
| 100 to 0 | -100 dollars, -100% |
| 0 to 100 | delta 100; percentage undefined, zero_baseline |
| Missing prior amount | missing; no invented percent |
| Different districts/accounts/stages | incomparable |
| Non-adjacent or reversed years | incomparable or clear validation error |
| Duplicate key | validation error |
| Invalid source page or missing URL | validation error |
| Threshold boundaries | consistent inclusive/exclusive behavior, documented |
| Generated question | cites the correct two source records; no fabricated cause |
| Runner | writes valid JSON with every comparable group plus warnings |

- [ ] Run `python -m unittest discover -s tests -v`.
- [ ] Fix failed tests; do not change the expected results just to make tests green.
- [ ] Add at least one test with a different category and numeric pair not copied from the seed.
- [ ] Manually open the source PDFs for your reported results and verify them.

## 8. Send Sid the work

Before committing:
- [ ] Review your changes with `git status` and `git diff`.
- [ ] Check that nothing private, including passwords, tokens or names of study participants, is committed.
- [ ] Update the README with the actual runner command, test command, data scope, chosen threshold, output format, and limitations. Keep any funding/impact or competition claims out of code and documentation unless actually observed.
- [ ] Commit only the intended files and push your feature branch.

```bash
git add src tests data README.md
git commit -m "Implement source-grounded school budget change model"
git push -u origin feature/education-model
```

If you edited other intended code files, add those specifically. Open a pull request into main on the private pilot repo. Do not push to the public NJ-PFO repository or deploy it.

In your PR description include:
- What you implemented.
- How many real source-backed rows/categories you verified.
- Exact local run command and how Sid can integrate the JSON.
- Test command and actual outcome.
- Remaining limitations and any unknown/missing source values.

**Done means:** Sid can run the model from a clean clone, obtain the documented transportation result and other verified comparisons, see citation-backed questions, and pass the behavioral tests. Show him a working run. The team should own and accurately document its actual research and development contributions. A working model is supporting evidence for Diamond, not a prerequisite for the official first-round submission.
