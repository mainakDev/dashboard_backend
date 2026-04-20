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
# ---------------------------------------------------------
# THE DATA SCHEMA (The Bouncer)
# ---------------------------------------------------------
VALID_SCHEMAS = {
    # Table 1: Added 'status' and 'team_name' to create a unique 4-column fingerprint
    "Tutoring_Team_Data": ["course_code", "event_instance_uuid", "status", "team_name"],
    
    # Table 2: Added 'Have Tutoring' and 'enrollment_id' to create a unique 4-column fingerprint
    "Tutoring_Course_Data": ["course_code", "event_instance_uuid", "Have Tutoring", "enrollment_id"],
    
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
            cols = list(df.columns)
            cols[0] = "Metric_Name"
            df.columns = cols
            
            df['Metric_Name'] = df['Metric_Name'].astype(str).str.strip()

            target_metrics = [
                "Paired Student %", 
                "# of Actual Sessions", 
                "Total LCE Usage", 
                "Show Rate %", 
                "No Show Rate %",
                "# of Expected Sessions"
            ]

            # Use .copy() to safely modify the data without Pandas warnings
            clean_df = df[df['Metric_Name'].isin(target_metrics)].copy()
            clean_df = clean_df[["Metric_Name", "Curriculum Coaching"]]
            
            # --- NEW FIX: FORMAT THE NUMBERS EXACTLY LIKE EXCEL ---
            def format_kpi(row):
                val = row['Curriculum Coaching']
                name = row['Metric_Name']
                
                if pd.isna(val) or val == "": 
                    return "N/A"
                
                try:
                    val_float = float(val)
                    # If it's a percentage metric, multiply by 100 and add '%'
                    if "%" in name or "Usage" in name:
                        return f"{round(val_float * 100)}%"
                    else:
                        # If it's a whole number (like 63.0), strip the decimal so it says "63"
                        return f"{int(val_float)}" if val_float.is_integer() else str(val_float)
                except (ValueError, TypeError):
                    return val # Return as-is if it's already text
                    
            # Apply our new formatter to the column
            clean_df['Curriculum Coaching'] = clean_df.apply(format_kpi, axis=1)
            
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
    dashboard_data = await request.json()

    def create_pdf(data):
        with sync_playwright() as p:
            browser = p.chromium.launch()
            
            # --- FIX 1: Widescreen Viewport ---
            # Force the invisible browser to render as a wide desktop monitor
            # This gives your Recharts plenty of room to breathe
            page = browser.new_page(viewport={"width": 1440, "height": 900})

            page.goto("http://localhost:5173/dashboard?print=true")

            data_str = json.dumps(data)
            page.evaluate(
                "([key, value]) => window.localStorage.setItem(key, value)",
                ["dashboardData", data_str]
            )

            page.reload()
            page.wait_for_timeout(1500) 

            # --- FIX 2: Dynamic Sizing ---
            # Ask the browser exactly how wide and tall the rendered HTML is
            dimensions = page.evaluate("""() => {
                return {
                    width: document.documentElement.scrollWidth,
                    height: document.documentElement.scrollHeight
                }
            }""")

            # --- FIX 3: Custom PDF Canvas ---
            # Ditch the "A4" format. Draw a custom PDF using exact pixel dimensions.
            pdf_data = page.pdf(
                width=f"{dimensions['width']}px",
                height=f"{dimensions['height'] + 50}px", # Add 50px so the bottom doesn't cut off tight
                print_background=True,
                margin={"top": "0px", "bottom": "0px", "left": "0px", "right": "0px"}
            )
            
            browser.close()
            return pdf_data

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