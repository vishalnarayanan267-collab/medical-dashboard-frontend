# MediPulseBI — Medical Distribution Analytics Dashboard

## Tagline

A React-based analytics dashboard that turns uploaded CSV datasets into interactive, business-oriented data insights.

## 📌 Overview

**MediPulseBI** is the frontend application for a data-driven business analytics platform designed around medical distribution workflows.

The application provides an interactive interface where users can upload a CSV dataset, send it to the backend for analysis, and visualize the resulting data-quality and statistical insights through a dashboard.

Instead of manually inspecting large spreadsheets, users can submit a dataset and receive structured analytical information through a single web interface.

### Who is it for?

The interface is designed for business users who work with structured CSV data such as:

- Sales records
- Customer data
- Product information
- Inventory-related datasets
- Payment information
- Operational business exports

The current demonstration uses **synthetic medical-distribution data** and does not represent actual business records.

---

## ❗ Problem Statement

Business data is often stored and exchanged as CSV or spreadsheet files.

Before useful analysis can happen, someone may need to manually inspect:

- Dataset structure
- Missing values
- Duplicate records
- Column data types
- Statistical characteristics
- General data quality

This manual process becomes inconvenient as datasets grow.

A dashboard can provide a more accessible way to submit a dataset and understand its characteristics without requiring the user to manually inspect the underlying file.

---

## 💡 Our Solution

MediPulseBI provides a web-based interface for uploading CSV datasets and viewing analytical results returned by a Django backend.

The frontend is responsible for:

1. Accepting the CSV file from the user.
2. Preparing the upload request.
3. Sending the file to the Django API.
4. Receiving structured JSON analysis results.
5. Updating the dashboard state.
6. Presenting the results through an interactive interface.

The frontend therefore acts as the **presentation and interaction layer** of the complete analytics workflow.

---

## ✨ What Makes It Different?

Traditional spreadsheet-based analysis generally requires users to open a file, inspect columns, apply filters or formulas, and manually interpret the results.

MediPulseBI separates the process into a reusable workflow:

```text
CSV Dataset
    ↓
Upload Once
    ↓
Backend Analysis
    ↓
Structured Results
    ↓
Interactive Dashboard

# Life Care BI — TallyPrime integration

Life Care BI is a business-intelligence and workflow-assistance layer for Life Care Medical Agency. **TallyPrime remains the accounting and transaction source of truth.** This application must not recreate accounting, GST filing, or voucher posting.

## Current integration boundary

The first integration phase imports user-exported TallyPrime CSV files in the browser. Imported rows are kept in the browser's local storage for the current browser profile. They are not yet persisted to a shared database, synchronized across devices, or fetched automatically from Tally.

The mapping helpers live in `src/lib/lifecareData.js`. They normalize common Tally column labels for:
- Sales Register
- Stock Summary
- Party / customer ledger exports
- Bills Receivable

Tally report layouts vary by configuration and export options. Review the actual exported headers and the normalized preview before relying on calculated figures. Amount fields may be debit/credit oriented; verify sign and total semantics for each export.

## Suggested TallyPrime export workflow

1. In TallyPrime, select the correct Life Care company and financial period.
2. Open the required report (Sales Register, Stock Summary, Bills Receivable, or the relevant party ledger).
3. Set the report period and any filters.
4. Use **Export** and choose CSV or Excel. For initial CSV import use CSV; convert Excel exports to CSV only after confirming headers and totals.
5. Import one report at a time from Upload Center.
6. Compare imported totals with the same Tally report before treating the dashboard as authoritative.

Use a small, non-sensitive sample for development. Do not commit Tally exports, company backups, customer personal data, credentials, or real financial records to GitHub.

## Phased roadmap

### Phase 1 — safe export/import
- Per-report import and validation
- Header mapping and preview
- Browser-local imports with clear source / timestamp labels
- Reconciliation of dashboard totals to Tally reports

### Phase 2 — business intelligence
- Sales trends, product / brand rankings, customer concentration and recency
- Inventory stock health and reorder analysis (using actual stock, sales velocity and supplier lead times)
- Receivables ageing and customer collection follow-up
- Purchase and supplier analysis where reliable exports are available

### Phase 3 — workflow assistance
- Review queue for follow-ups and reminders
- Draft WhatsApp / email messages for owner approval
- Scheduled reports and alerts only after secure backend persistence and user consent
- Audit log for changes and acknowledgement; never auto-post accounting vouchers

### Phase 4 — secure shared deployment
- Authenticated backend and role-based access
- PostgreSQL persistence, encrypted secrets and backups
- Upload size/type validation, malware-safe file handling and audit trails
- Company / financial-year scoping and import deduplication
- Explicit retention and deletion policy
- Optional automated Tally integration only after validating the licensed TallyPrime interface and the deployment network model

## Important limitations

- Browser-local imports are not a production multi-user system and can be lost when browser data is cleared.
- This project does not currently establish a direct live Tally connection.
- Do not infer profit from sales alone. Reliable purchase cost, returns, discounts, taxes and opening/closing stock are required.
- Do not treat an outstanding report total as an invoice total without checking the report's bill-wise semantics.
- Forecasts and reorder suggestions require sufficient historical data and business-approved lead-time / safety-stock rules.
- Never fabricate metrics when source datasets are missing. Show “Not imported” instead.


## Current implementation status

The feature branch now includes:
- Browser-local CSV import for the four Tally report categories above.
- Sales analytics and inventory tables driven by imported rows.
- Customer purchase ranking based on sales party names.
- Receivables grouped by party with a copy-only reminder draft action.
- A home-page snapshot showing which Tally datasets have been imported.
- A CI workflow that runs lint and production build on pull requests.

The upload path parses CSV in the browser with Papa Parse. It does not send financial records to the earlier generic CSV API. Imports are persisted to localStorage in the same browser profile. This is suitable only for controlled prototyping with anonymised/sample exports; it is not approved for production financial or personal data.

## Current data interpretation caveats

- Tally exports can place voucher values in debit or credit columns depending on report and view. The mapper checks non-zero candidate amount columns, but each company's exact export must be reconciled against Tally before relying on totals.
- Sales Register summary and voucher-level exports may have different shapes. Product-level analysis requires item-level voucher exports; a party-level summary cannot produce product rankings.
- Receivables amounts must be checked against bill-wise outstanding reports and ageing; do not infer overdue status from a plain balance.
- Stock reorder alerts require owner-approved reorder points, supplier lead times and/or historical consumption. The dashboard intentionally does not invent them.
- The existing forecast chart and legacy home charts are demo-only until validated history and models are connected.
