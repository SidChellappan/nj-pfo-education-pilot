# Data contract

Each row is one account, district, fiscal year and budget stage. The seed rows compare the same printed "Proposed" column of the respective NJDOE User-Friendly Budget reports. The state index (https://nj.gov/education/budget/ufb/2627/index.shtml) describes these published figures as based on the original operating budget certified for taxes. These are **appropriations, not actual expenditures**. Do not interpret the numeric change as a proven cause.

Required fields: district_id (NJ district code as string), district_name, fiscal_year (YYYY-YY), account_code (as reported), category, amount_usd (decimal or empty if unknown), stage, source_url, source_page (1-based PDF page), source_column, document_year. Keep the source URL and column even when the amount is missing. Empty is not zero.

Use raw source documents as references without altering originals. Add a source manifest with retrieval date and SHA-256 hash if downloading PDFs. Compare only matching definitions, fiscal years and stages. Where category coverage changes or records are missing, flag rather than fill. Do not use student names, personal details, or private records.
