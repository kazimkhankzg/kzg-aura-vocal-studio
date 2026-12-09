import os
import json
import uuid
import shutil
import threading
from pathlib import Path
from typing import Dict, Any, Optional

from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.audio_io import probe_audio, load_audio, export_audio, write_wav_f32, compute_waveform_peaks
from backend.analyzer import analyze_reference_audio
from backend.presets import PresetManager, DEFAULT_PRESETS
from backend.dsp_engine import process_audio_pipeline, auto_adapt_params


import sys
if getattr(sys, "frozen", False):
    EXE_DIR = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", EXE_DIR))
    BASE_DIR = EXE_DIR
    FRONTEND_DIR = BUNDLE_DIR / "frontend" if (BUNDLE_DIR / "frontend").exists() else EXE_DIR / "frontend"
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    FRONTEND_DIR = BASE_DIR / "frontend"

DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
PROCESSED_DIR = DATA_DIR / "processed"
PROFILES_PATH = DATA_DIR / "reference_profiles.json"
PRESETS_PATH = DATA_DIR / "presets.json"

for d in (DATA_DIR, UPLOAD_DIR, PROCESSED_DIR):
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="AI Audio Enhancement & Vocal Effects Studio", version="1.0.0")
preset_manager = PresetManager(str(PRESETS_PATH))

# In-memory registries (backed by files on disk)
FILES_DB: Dict[str, Dict[str, Any]] = {}
JOBS_DB: Dict[str, Dict[str, Any]] = {}


def _load_profiles() -> Dict[str, Any]:
    if PROFILES_PATH.exists():
        try:
            with open(PROFILES_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _save_profiles(profiles: Dict[str, Any]) -> None:
    with open(PROFILES_PATH, "w", encoding="utf-8") as f:
        json.dump(profiles, f, indent=2)


# ============================================================
# Pydantic Models
# ============================================================
class ProfileSaveReq(BaseModel):
    name: str
    reference_id: Optional[str] = None
    metrics: Dict[str, Any] = {}
    profile: Dict[str, Any]


class PresetCreateReq(BaseModel):
    name: str
    description: str = ""
    params: Dict[str, Any]


class PresetUpdateReq(BaseModel):
    name: Optional[str] = None
    params: Optional[Dict[str, Any]] = None


class ProcessReq(BaseModel):
    raw_id: str
    preset_id: str = "naats"
    auto_mode: bool = True
    intensity: float = 0.75
    custom_params: Optional[Dict[str, Any]] = None
    reference_profile: Optional[Dict[str, Any]] = None


# ============================================================
# Upload Endpoints
# ============================================================
@app.post("/api/upload/{kind}")
async def upload_audio(kind: str, file: UploadFile = File(...)):
    if kind not in ("reference", "raw"):
        raise HTTPException(status_code=400, detail="kind must be 'reference' or 'raw'")

    file_id = f"{kind}_{uuid.uuid4().hex[:12]}"
    ext = Path(file.filename or "audio.wav").suffix.lower() or ".wav"
    save_path = UPLOAD_DIR / f"{file_id}{ext}"

    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    try:
        meta = probe_audio(str(save_path))
        # Generate preview WAV for browser playback if not already WAV
        preview_path = UPLOAD_DIR / f"{file_id}_preview.wav"
        audio, sr = load_audio(str(save_path))
        write_wav_f32(str(preview_path), audio, sr)
        peaks = compute_waveform_peaks(audio, num_points=360)
    except Exception as e:
        if save_path.exists():
            save_path.unlink()
        raise HTTPException(status_code=400, detail=f"Invalid or unsupported audio file: {e}")

    record = {
        "id": file_id,
        "kind": kind,
        "filename": file.filename,
        "path": str(save_path),
        "preview_wav": str(preview_path),
        "duration": meta["duration"],
        "sample_rate": meta["sample_rate"],
        "channels": meta["channels"],
        "codec": meta["codec"],
        "waveform": peaks,
    }
    FILES_DB[file_id] = record
    return record


# ============================================================
# Reference Analyzer & Profile Management
# ============================================================
@app.post("/api/analyze/{ref_id}")
def analyze_reference(ref_id: str):
    if ref_id not in FILES_DB:
        raise HTTPException(status_code=404, detail="Reference audio not found")
    rec = FILES_DB[ref_id]
    try:
        audio, sr = load_audio(rec["path"])
        result = analyze_reference_audio(audio, sr)
        result["reference_id"] = ref_id
        result["filename"] = rec["filename"]
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Reference analysis failed: {e}")


@app.get("/api/profiles")
def list_profiles():
    profiles = _load_profiles()
    return {"profiles": list(profiles.values())}


@app.post("/api/profiles")
def save_profile(req: ProfileSaveReq):
    profiles = _load_profiles()
    pid = "ref_" + "".join(c.lower() if c.isalnum() else "_" for c in req.name).strip("_")
    if not pid or pid == "ref_":
        pid = f"ref_{uuid.uuid4().hex[:8]}"
    profile_obj = {
        "id": pid,
        "name": req.name,
        "reference_id": req.reference_id,
        "metrics": req.metrics,
        "profile": req.profile,
    }
    profiles[pid] = profile_obj
    _save_profiles(profiles)
    return profile_obj


@app.delete("/api/profiles/{pid}")
def delete_profile(pid: str):
    profiles = _load_profiles()
    if pid not in profiles:
        raise HTTPException(status_code=404, detail="Profile not found")
    del profiles[pid]
    _save_profiles(profiles)
    return {"deleted": pid}


# ============================================================
# Preset Management
# ============================================================
@app.get("/api/presets")
def list_presets():
    return {"presets": preset_manager.list_presets()}


@app.post("/api/presets")
def create_preset(req: PresetCreateReq):
    return preset_manager.save_custom_preset(req.name, req.params, req.description)


@app.put("/api/presets/{preset_id}")
def update_preset(preset_id: str, req: PresetUpdateReq):
    try:
        return preset_manager.update_preset(preset_id, name=req.name, params=req.params)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/presets/{preset_id}/duplicate")
def duplicate_preset(preset_id: str, name: Optional[str] = None):
    try:
        return preset_manager.duplicate_preset(preset_id, new_name=name)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/presets/{preset_id}/reset")
def reset_preset(preset_id: str):
    try:
        return preset_manager.reset_preset(preset_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/presets/{preset_id}")
def delete_preset(preset_id: str):
    try:
        preset_manager.delete_preset(preset_id)
        return {"deleted": preset_id}
    except (KeyError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Audio Processing Job
# ============================================================
def _run_process_job(job_id: str, req: ProcessReq):
    job = JOBS_DB[job_id]
    try:
        rec = FILES_DB[req.raw_id]
        job["status"] = "processing"
        job["progress"] = 5
        job["stage"] = "Decoding raw audio..."

        audio, sr = load_audio(rec["path"])

        if req.custom_params is not None:
            params = req.custom_params
        elif req.preset_id == "reference_match" and req.reference_profile is not None:
            params = req.reference_profile
        else:
            params = preset_manager.get_preset(req.preset_id)["params"]

        if req.auto_mode:
            params = auto_adapt_params(audio, sr, params, intensity=req.intensity)

        def on_progress(pct: int, msg: str):
            job["progress"] = pct
            job["stage"] = msg

        processed = process_audio_pipeline(audio, sr, params, progress_cb=on_progress)

        out_wav = PROCESSED_DIR / f"{job_id}_processed.wav"
        write_wav_f32(str(out_wav), processed, sr)
        peaks = compute_waveform_peaks(processed, num_points=360)

        job["status"] = "completed"
        job["progress"] = 100
        job["stage"] = "Ready for playback and export"
        job["processed_wav"] = str(out_wav)
        job["sample_rate"] = sr
        job["channels"] = processed.shape[1]
        job["duration"] = round(len(processed) / sr, 3)
        job["waveform"] = peaks
        job["applied_params"] = params
    except Exception as e:
        job["status"] = "failed"
        job["error"] = str(e)
        job["stage"] = f"Error: {e}"


@app.post("/api/process")
def start_processing(req: ProcessReq):
    if req.raw_id not in FILES_DB:
        raise HTTPException(status_code=404, detail="Raw audio file not found")

    job_id = f"job_{uuid.uuid4().hex[:12]}"
    JOBS_DB[job_id] = {
        "job_id": job_id,
        "raw_id": req.raw_id,
        "status": "queued",
        "progress": 0,
        "stage": "Queued...",
        "error": None,
    }
    t = threading.Thread(target=_run_process_job, args=(job_id, req), daemon=True)
    t.start()
    return JOBS_DB[job_id]


@app.get("/api/jobs/{job_id}")
def get_job_status(job_id: str):
    if job_id not in JOBS_DB:
        raise HTTPException(status_code=404, detail="Job not found")
    return JOBS_DB[job_id]


# ============================================================
# Playback & Export Endpoints
# ============================================================
@app.get("/api/audio/raw/{file_id}")
def stream_raw_audio(file_id: str):
    if file_id not in FILES_DB:
        raise HTTPException(status_code=404, detail="Audio not found")
    return FileResponse(FILES_DB[file_id]["preview_wav"], media_type="audio/wav")


@app.get("/api/audio/processed/{job_id}")
def stream_processed_audio(job_id: str):
    if job_id not in JOBS_DB or JOBS_DB[job_id]["status"] != "completed":
        raise HTTPException(status_code=404, detail="Processed audio not ready")
    return FileResponse(JOBS_DB[job_id]["processed_wav"], media_type="audio/wav")


@app.get("/api/export/{job_id}")
def export_processed(
    job_id: str,
    fmt: str = Query("wav", pattern="^(wav|mp3)$"),
    bit_depth: str = Query("24", pattern="^(16|24|32f)$"),
    sample_rate: str = Query("original", pattern="^(original|44100|48000)$"),
    channels: str = Query("stereo", pattern="^(stereo|mono)$"),
):
    if job_id not in JOBS_DB or JOBS_DB[job_id]["status"] != "completed":
        raise HTTPException(status_code=404, detail="Processed audio not ready")

    job = JOBS_DB[job_id]
    raw_rec = FILES_DB[job["raw_id"]]
    base_name = Path(raw_rec["filename"]).stem

    audio, src_sr = load_audio(job["processed_wav"])
    target_sr = None if sample_rate == "original" else int(sample_rate)

    ext = "mp3" if fmt == "mp3" else "wav"
    out_filename = f"{base_name}_studio_enhanced.{ext}"
    out_path = PROCESSED_DIR / f"{job_id}_export_{bit_depth}_{sample_rate}_{channels}.{ext}"

    export_audio(
        audio=audio,
        src_sr=src_sr,
        out_path=str(out_path),
        fmt=fmt,
        bit_depth=bit_depth,
        target_sr=target_sr,
        channels_mode=channels,
    )
    return FileResponse(str(out_path), filename=out_filename, media_type="application/octet-stream")


@app.get("/api/download/original/{file_id}")
def download_original(file_id: str):
    if file_id not in FILES_DB:
        raise HTTPException(status_code=404, detail="Original audio not found")
    rec = FILES_DB[file_id]
    return FileResponse(rec["path"], filename=rec["filename"], media_type="application/octet-stream")


# Mount static frontend
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
