from fastapi import FastAPI, File, UploadFile, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
import pandas as pd
import io
import json
from playwright.sync_api import sync_playwright
from fastapi.concurrency import run_in_threadpool
import sys
import asyncio

# FIX FOR WINDOWS: Prevents NotImplementedError when Playwright launches the browser
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

app = FastAPI(title="Dashboard Data API")

# Allow React to communicate with this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000", 
        "http://localhost:5173", 
        "http://localhost:5174"
    ], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------
# THE DATA SCHEMA (The Bouncer)
# ---------------------------------------------------------
VALID_SCHEMAS = {
    "Tutoring_Data": ["course_code", "event_instance_uuid"],
    "Event_Team_Data": ["team_name"],
    "Student_Activity": ["program_enrolled"], 
    "Coaching_Summary": ["Curriculum Coaching", "Grand Total"],
    "Coach_Performance": ["Coach Name", "# of Actual Sessions", "# of Expected Sessions", "Total LCE Usage"]
}

# ---------------------------------------------------------
# 1. THE UPLOAD ENDPOINT (Auto-Detection)
# ---------------------------------------------------------
@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    # STEP 1: Read the File
    try:
        contents = await file.read()
        if file.filename.endswith('.csv'):
            df = pd.read_csv(io.BytesIO(contents), low_memory=False)
        elif file.filename.endswith(('.xls', '.xlsx')):
            df = pd.read_excel(io.BytesIO(contents))
        else:
            raise HTTPException(status_code=400, detail="Only CSV or Excel files are allowed.")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error reading file format: {str(e)}")

    # STEP 2: Process the Data safely
    try:
        # --- THE BULLETPROOF HEADER FIX ---
        # 1. Strip invisible trailing/leading spaces from existing columns
        df.columns = [str(c).strip() for c in df.columns]

        # 2. Scan the first 5 rows to hunt for buried headers (ignores super-headers)
        for i in range(min(5, len(df))):
            row_vals = [str(val).strip() for val in df.iloc[i].values]
            # If we find ANY of our known required columns in this row, elevate it!
            if "Curriculum Coaching" in row_vals or "team_name" in row_vals or "program_enrolled" in row_vals or "course_code" in row_vals or "Coach Name" in row_vals:
                df.columns = row_vals
                df = df.iloc[i+1:].reset_index(drop=True)
                break

        # 3. Auto-Detect the tag based on our clean columns
        detected_tag = None
        file_columns = set(df.columns)
        sorted_schemas = sorted(VALID_SCHEMAS.items(), key=lambda x: len(x[1]), reverse=True)

        for schema_name, required_columns in sorted_schemas:
            if set(required_columns).issubset(file_columns):
                detected_tag = schema_name
                break

        if not detected_tag:
            # Send exactly what columns it found back to the UI so you can debug!
            raise HTTPException(status_code=400, detail=f"Unknown file. Found columns: {', '.join(df.columns)}")

        # 4. Extract the Data
        if detected_tag == "Coaching_Summary":
            # --- FIX: Rename ONLY the column at index 0 ---
            # This prevents trailing ghost columns from accidentally getting renamed
            cols = list(df.columns)
            cols[0] = "Metric_Name"
            df.columns = cols
            
            # Now it is guaranteed to be a single Series, so .str.strip() will work perfectly
            df['Metric_Name'] = df['Metric_Name'].astype(str).str.strip()

            target_metrics = [
                "Paired Student %", 
                "# of Actual Sessions", 
                "Total LCE Usage", 
                "Show Rate %", 
                "No Show Rate %"
            ]

            clean_df = df[df['Metric_Name'].isin(target_metrics)]
            clean_df = clean_df[["Metric_Name", "Curriculum Coaching"]]
            
        else:
            required_columns = VALID_SCHEMAS[detected_tag]
            clean_df = df[required_columns].dropna(how='all')

        return {
            "status": "success",
            "detected_tag": detected_tag,
            "message": f"File '{file.filename}' identified as '{detected_tag.replace('_', ' ')}'.",
            "full_data": clean_df.fillna("").to_dict(orient='records') 
        }

    except Exception as e:
        # If anything crashes, catch it and send it to the UI instead of causing a CORS error!
        import traceback
        print(traceback.format_exc()) # Prints the exact crash to your python terminal
        raise HTTPException(status_code=400, detail=f"Data processing error: {str(e)}")

# ---------------------------------------------------------
# 2. THE PDF GENERATOR ENDPOINT (Threaded for Windows)
# ---------------------------------------------------------
@app.post("/api/generate-pdf")
async def generate_pdf(request: Request):
    # 1. We must await the JSON data in the main async thread
    dashboard_data = await request.json()

    # 2. We define a purely synchronous function to run Playwright
    def create_pdf(data):
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()

            # Navigate to the frontend in print mode
            page.goto("http://localhost:5173/dashboard?print=true")

            # Inject data into the invisible browser
            data_str = json.dumps(data)
            page.evaluate(
                "([key, value]) => window.localStorage.setItem(key, value)",
                ["dashboardData", data_str]
            )

            page.reload()
            page.wait_for_timeout(1500) # Wait for chart animations

            # Snap the PDF
            pdf_data = page.pdf(
                format="A4",
                print_background=True,
                margin={"top": "15mm", "bottom": "15mm", "left": "10mm", "right": "10mm"}
            )
            browser.close()
            return pdf_data

    # 3. We tell FastAPI to run our synchronous browser function in a separate, safe worker thread
    try:
        pdf_bytes = await run_in_threadpool(create_pdf, dashboard_data)
        
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=Analytics_Report.pdf"}
        )
    except Exception as e:
        import traceback
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail="Failed to generate PDF.")