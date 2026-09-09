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