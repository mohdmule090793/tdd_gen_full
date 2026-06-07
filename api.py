#!/usr/bin/env python3
# ─────────────────────────────────────────────────────────────────────────────
#  api.py  —  FastAPI server for Boomi TDD Generator
#
#  Start:  uvicorn api:app --host 0.0.0.0 --port 8000 --reload
#
#  POST /generate
#    Input  (multipart/form-data):
#      xmls[]          → one or more Boomi XML files    (required)
#      description     → description.txt as UploadFile  (optional)
#      reference_docx  → reference TDD .docx UploadFile (optional)
#      api_key         → OpenRouter API key string      (optional)
#
#    Output:
#      200 → TDD_ProcessName_YYYYMMDD.docx file download
#      422 → {"error": "...", "detail": "..."}
#      500 → {"error": "...", "detail": "..."}
# ─────────────────────────────────────────────────────────────────────────────
import os
import sys
import tempfile
import shutil
import zipfile
import glob as glob_module
from typing import List, Optional

# ── Ensure tdd_generator is on path ──────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from main import run

app = FastAPI(
    title       = "Boomi TDD Generator API",
    description = "Upload Boomi XML files and get a Technical Design Document (.docx) back.",
    version     = "1.0.0",
)

# ── CORS — allow all origins (restrict in production) ────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins     = ["*"],
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)


@app.get("/")
def health():
    return {"status": "ok", "service": "Boomi TDD Generator"}


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/generate")
async def generate_tdd(
    xmls:           List[UploadFile] = File(...,  description="One or more Boomi XML files"),
    description:    Optional[UploadFile] = File(None, description="description.txt file (optional)"),
    reference_docx: Optional[UploadFile] = File(None, description="Reference TDD .docx file (optional)"),
    api_key:        Optional[str]    = Form(None, description="OpenRouter API key override"),
    model_name:     Optional[str]    = Form(None, description="AI Model name override"),
    base_url:       Optional[str]    = Form(None, description="AI Base URL override"),
):
    """
    Generate a Boomi Technical Design Document from XML inputs.

    - **xmls**: Upload one or more Boomi process XML files
    - **description**: Upload your description.txt file (optional)
    - **reference_docx**: Upload your reference TDD .docx (optional)
    - **api_key**: Your OpenRouter API key (optional if set in settings.py)
    - **model_name**: Model name to use (optional)
    - **base_url**: Base URL for the AI API (optional)
    """
    # ── Validate ──────────────────────────────────────────────────────────────
    if not xmls:
        raise HTTPException(status_code=422, detail="At least one XML file is required.")

    # ── Write all uploads to a temp directory ─────────────────────────────────
    tmp_dir = tempfile.mkdtemp(prefix="tdd_gen_")

    try:
        # Save XML files
        xml_paths = []
        for upload in xmls:
            if not upload.filename:
                continue
            dest = os.path.join(tmp_dir, upload.filename)
            content = await upload.read()
            with open(dest, "wb") as f:
                f.write(content)
            xml_paths.append(dest)

        if not xml_paths:
            raise HTTPException(status_code=422, detail="No valid XML files received.")

        # Save description file if provided
        description_text = ""
        if description and description.filename:
            desc_bytes = await description.read()
            description_text = desc_bytes.decode("utf-8", errors="replace")

        # Save reference docx if provided
        reference_path = None
        if reference_docx and reference_docx.filename:
            ref_dest = os.path.join(tmp_dir, reference_docx.filename)
            ref_bytes = await reference_docx.read()
            with open(ref_dest, "wb") as f:
                f.write(ref_bytes)
            reference_path = ref_dest

        # Output path inside temp dir
        output_path = os.path.join(tmp_dir, "output.docx")

        # ── Run the generator ─────────────────────────────────────────────────
        try:
            generated_path = run(
                xml_files      = xml_paths,
                description    = description_text,
                reference_path = reference_path,
                output_path    = output_path,
                api_key        = api_key or "",
                model_name     = model_name or "",
                base_url       = base_url or "",
            )
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        except RuntimeError as e:
            raise HTTPException(status_code=500, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Generation failed: {str(e)}")

        if not os.path.exists(generated_path):
            raise HTTPException(status_code=500, detail="Output file was not created.")

        # ── Derive a clean filename for the download ──────────────────────────
        docx_filename = os.path.basename(generated_path)
        
        # ── Ensure persistent local folder copy ────────────────────────────────
        persistent_output_dir = os.path.join(BASE_DIR, "output")
        os.makedirs(persistent_output_dir, exist_ok=True)

        # ── Find diagram files by pattern (works with any naming scheme) ───────
        svg_files = glob_module.glob(os.path.join(tmp_dir, "*_flow.svg"))
        drawio_files = glob_module.glob(os.path.join(tmp_dir, "*_flow.drawio"))
        svg_path = svg_files[0] if svg_files else None
        drawio_path = drawio_files[0] if drawio_files else None
        svg_exists = svg_path is not None
        drawio_exists = drawio_path is not None

        if svg_exists or drawio_exists:
            # Package docx + any diagram files into a ZIP
            zip_filename = docx_filename.replace(".docx", ".zip")
            zip_path     = os.path.join(tmp_dir, zip_filename)
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.write(generated_path, arcname=docx_filename)
                if svg_exists:
                    zf.write(svg_path, arcname=os.path.basename(svg_path))
                if drawio_exists:
                    zf.write(drawio_path, arcname=os.path.basename(drawio_path))
            
            # Save persistent copy to local output folder
            persistent_zip_path = os.path.join(persistent_output_dir, zip_filename)
            shutil.copy2(zip_path, persistent_zip_path)
            print(f"  [Local Archive] Saved TDD bundle to: {persistent_zip_path}")
            
            extras = ", ".join(filter(None, ["SVG" if svg_exists else "", ".drawio" if drawio_exists else ""]))
            print(f"  Returning ZIP: {docx_filename} + {extras}")
            return FileResponse(
                path       = zip_path,
                media_type = "application/zip",
                filename   = zip_filename,
                background = _cleanup_task(tmp_dir),
            )

        # No SVG (matplotlib not available) — return docx only as before
        # Save persistent copy to local output folder
        persistent_docx_path = os.path.join(persistent_output_dir, docx_filename)
        shutil.copy2(generated_path, persistent_docx_path)
        print(f"  [Local Archive] Saved TDD docx to: {persistent_docx_path}")

        return FileResponse(
            path             = generated_path,
            media_type       = "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename         = docx_filename,
            background       = _cleanup_task(tmp_dir),
        )

    except HTTPException:
        # Clean up on error
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
    except Exception as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")


# ── Background cleanup ────────────────────────────────────────────────────────
from starlette.background import BackgroundTask

def _cleanup_task(tmp_dir: str) -> BackgroundTask:
    """Delete the temp directory after the response has been sent."""
    def _cleanup():
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return BackgroundTask(_cleanup)


# ── Run directly ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)
