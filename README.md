# Reclame Aqui Extraction (HTTP)

HTTP-based data extractor for Reclame Aqui complaints, built without Selenium. It is designed for simple PowerShell execution, resilient retries, optional `Copy as cURL` support, and CSV/JSONL export.

## What this project does

- Collects complaints by company using the `companyComplains` endpoint.
- Accepts `--company` as numeric ID or name (with automatic ID resolution).
- Scans all company categories with `--scan` and consolidates into one CSV.
- Deduplicates records by `id` (fallback: `legacyId` or `url`).
- Supports both `requests` and `curl` transports.

## Requirements

- Python 3.10+
- Windows PowerShell (examples and helper scripts are PowerShell-first)
- `curl.exe` available in PATH (required for `--curl-file` or `--transport curl`)

## Installation

```powershell
# from the repository root
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Quick start

Run with the PowerShell wrapper:

```powershell
.\run.ps1 -Company 928
```

Run category scan:

```powershell
.\run.ps1 -Company 928 -Scan
```

Run directly with Python:

```powershell
python .\requests-reclameAqui.py --company 928
python .\requests-reclameAqui.py --company 928 --scan
```

Note: root `run.ps1` is a compatibility wrapper that forwards to `scripts/run.ps1`.

## Using browser `Copy as cURL`

1. Open DevTools and copy the request as cURL.
2. Save it to a local file (for example: `examples/curl.local.txt`).
3. Run:

```powershell
python .\requests-reclameAqui.py --company 928 --curl-file examples\curl.local.txt
```

Notes:
- If `examples/curl.txt` exists, it is used automatically as default.
- If `--curl-file` is present and `--transport` is `requests`, transport is auto-switched to `curl`.

## Default runtime behavior

- `--transport requests`
- `--page-size 10`
- `--start-page 1`
- `--max-pages 500`
- `--cursor-mode page`
- `--export-csv` enabled
- `--save-jsonl` disabled
- `--save-meta` disabled

## Key CLI options

- `--company`: company ID or name.
- `--scan` / `--scan-categories`: scan all categories for the company.
- `--category-workers`: worker threads used in scan mode (default: `2`).
- `--export-csv` / `--no-export-csv`: enable/disable CSV output.
- `--save-jsonl`: save raw complaints in JSONL.
- `--save-meta`: save execution metadata (`.meta.json`).
- `--page-size`, `--start-page`, `--max-pages`: paging controls.
- `--cursor-mode` (`page` or `offset`) and `--cursor-step`: URL cursor strategy.
- `--empty-tolerance`: consecutive empty pages before stopping.
- `--timeout`: per-request timeout base.
- `--retries`, `--retry-wait`, `--retry-wait-429`: retry/backoff policy.
- `--request-min-interval`: global minimum interval between requests.
- `--header KEY=VALUE`, `--param KEY=VALUE`: extra headers/query params.
- `--referer`, `--accept-language`, `--cookie`: explicit request headers.
- `--use-curl-cursor`: use cURL URL cursor to auto-adjust `--start-page`.

## Outputs

Files are written to `data/` (or the folder configured by `--output-dir`):

- Single run: `reclameaqui_company_<company>_p<start>_<timestamp>.csv`
- Category scan: `reclameaqui_company_<company>_categories.csv`
- Optional: `*.jsonl` and `*.meta.json`

Main CSV columns:

- `id`, `created`, `companyName`, `status`, `solved`, `hasReply`, `title`
- `data` (complaint text from `descriptionMasked`)
- `category`, `problemType`, `producType` (mapped to names when taxonomy is available)

## Company name resolution

When `--company` is not numeric, the CLI tries this sequence:

1. Resolve by local alias in `config/company_aliases.json`.
2. Resolve from `companyComplains` response payload.
3. Resolve by search via `mainSearch` endpoint.

Alias example:

```json
{
  "portoseguro": "764"
}
```

## Project structure

- `requests-reclameAqui.py`: main entrypoint.
- `run.ps1`: compatibility wrapper to `scripts/run.ps1`.
- `scripts/run.ps1`: main PowerShell execution script.
- `src/reclameaqui_extraction/cli.py`: orchestration, retries, pagination, scanning.
- `src/reclameaqui_extraction/services/parsing.py`: cURL, URL, header, and argument parsing.
- `src/reclameaqui_extraction/services/storage.py`: JSONL/CSV writing and deduplication.
- `config/company_aliases.json`: optional company aliases.
- `examples/curl.txt`: sanitized cURL example.
- `requirements.txt`: Python dependencies.

## Troubleshooting

- `403 Forbidden`
  - Generate a fresh `Copy as cURL` and pass `--curl-file`.
  - Refresh browser cookies/session and verify `Referer`.
- `429 Too Many Requests`
  - Increase `--request-min-interval`.
  - Reduce `--category-workers` in scan mode.
- Stops too early due to empty pages
  - Increase `--empty-tolerance`.
  - Validate your filters in `--param`.
- Timeout in `curl` mode
  - Increase `--timeout`.
  - Validate connectivity/network and endpoint availability.

## Legal notice

Use this project responsibly and in compliance with Reclame Aqui Terms of Use, access policies, and applicable laws.
