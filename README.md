# Dashboard Data API – Backend Service
## Project Overview
The Dashboard Data API is a robust FastAPI-based backend designed to power an analytics dashboard system. It enables seamless ingestion of structured data files (CSV and Excel), automatically identifies their schema, cleans and validates the data, and exposes it to a frontend dashboard. The service also provides automated PDF report generation by rendering the dashboard in a headless browser.
This backend is specifically optimized for real-world operational data, where files may contain inconsistent headers, hidden rows, or formatting irregularities.

## Key Features
### ✅ Smart File Upload & Auto-Detection

Accepts CSV and Excel files.
Automatically detects the dataset type based on predefined schemas.
Handles messy real-world files with:

Extra header rows
Trailing/leading spaces
Super-headers and merged cells


Returns clean, structured JSON data ready for visualization.

### ✅ Schema Validation (Data Bouncer)

Ensures only supported data formats are processed.
Matches uploaded files against known schemas such as:

Tutoring data
Event team data
Student activity data
Coaching summaries
Coach performance data


Provides helpful error feedback when files are unrecognized.

### ✅ Safe & Resilient Data Processing

Gracefully handles malformed files and parsing errors.
Prevents UI-breaking crashes by returning meaningful error messages.
Cleans and normalizes data before exposure to the frontend.

### ✅ Dashboard PDF Generation

Generates downloadable PDFs of the live dashboard.
Uses a headless Chromium browser to:

Load the frontend in “print mode”
Inject dashboard data via browser storage
Render charts and visuals accurately


Produces high-quality, print-ready A4 reports.

### ✅ Windows-Compatible & Thread-Safe

Implements special handling to avoid Playwright runtime issues on Windows.
Runs browser automation in a background thread pool to keep the API responsive.

### ✅ Frontend-Friendly (CORS Enabled)

Configured to work seamlessly with modern frontend frameworks (e.g., React / Vite).
Supports local development environments out of the box.


## API Endpoints
### /api/upload
Purpose:
Uploads a CSV or Excel file, automatically detects its data type, and returns cleaned, structured data.
Capabilities:

File validation
Header correction
Schema detection
Data extraction and normalization

Response Includes:

Identified dataset type
Cleaned records in JSON format
Human-readable success or error messages


### /api/generate-pdf
Purpose:
Generates a downloadable PDF snapshot of the analytics dashboard.
How it works:

Accepts dashboard data as JSON
Loads the frontend dashboard in a headless browser
Injects data into the browser environment
Renders visuals and exports a PDF

Output:

A ready-to-download analytics report (Analytics_Report.pdf)


## Technology Stack

Framework: FastAPI
Data Processing: Pandas
Browser Automation: Playwright (Chromium)
PDF Rendering: Headless browser PDF export
Concurrency: Thread pool execution for stability
Frontend Integration: CORS-enabled for React/Vite apps


## Use Cases

Internal analytics dashboards
Educational or coaching performance reporting
Operations and management insights
Automated reporting pipelines
Data-driven decision systems


## Design Philosophy
This backend is built with a “real data, real problems” mindset:

Accept imperfect files
Fail gracefully
Explain errors clearly
Deliver clean, reliable outputs

It serves as a dependable backbone for analytics-driven applications where usability, resilience, and automation matter.

# Project description
The project was made using Fast API

# Running the script
uvicorn main:app --reloade