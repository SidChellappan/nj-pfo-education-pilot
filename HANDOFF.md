# Michael — implementation checklist

Goal: implement the education spending model, not a generic chatbot. The initial files are contracts and stubs; do the substantive analysis and code yourselves. Coordinate account selection and peer review with Sid.

## P0 — working model
- [ ] Create a feature branch (`feature/education-model`).
- [ ] Verify the two transportation seed observations against the linked pages. Add two or three further comparable categories (instruction, special education, benefits) for 2025–26 and 2026–27, only when the account definition matches. Keep source page and printed column.
- [ ] Implement `ingest.load_records` and `validate_records`. Preserve Decimal values, reject duplicate keys, maintain missing-vs-zero, enforce source references. Add tests.
- [ ] Implement `changes.compare`: require same district/account/category/stage and adjacent fiscal years; compute delta = current − prior, percent = 100 × delta / prior. If prior is zero or missing, return appropriate status instead of fabricating a percent. Make dollar and percentage flag thresholds configurable; label them as screening thresholds, not significance tests.
- [ ] Implement `questions.generate_question`: one neutral, concrete question per comparable flagged observation. Cite both original records; separate observed facts and unknown causes. Support category-specific question templates before considering an LLM. No external AI/API required for MVP.
- [ ] Add a small runner (CLI or JSON export) returning normalized records, change results and question results. Document the exact run command. Keep original data intact.

## P1 — tests and handoff
- [ ] Happy path: Princeton transportation difference $629,513 and approximately +9.88%; test exact dollar arithmetic and appropriate percentage tolerance.
- [ ] Edge cases: same values, decreases, zero baseline, missing amount, duplicate identifier, different district/account/stage, discontinuous fiscal years, incompatible categories, invalid URL/page.
- [ ] Flag thresholds configurable; unflagged rows remain available. Include a question with source links but do not assert a cause without supporting evidence.
- [ ] Write a completion note: what works, coverage and limitations, test outcomes, and what remains. Open a pull request for Sid to review.

## Optional after P0/P1
- Add a peer-district comparison only after verifying same account definition, stage and year. No school ranking or claim of efficiency.
- Sid can connect the JSON output to the NJ-PFO user interface and coordinate adult resident testing. A small student-made clickable sketch is sufficient for concept communication if the deadline is tight. The competition's first-round narrative and video are separate student-owned deliverables.

**Definition of done:** reproducible local run, traceable verified numbers, correct flagging and neutral source-backed questions, and passing behavior tests. No public-site changes.
