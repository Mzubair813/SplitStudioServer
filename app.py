import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

app = FastAPI(title="Split Studio Cloud Server", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

RATIO_MAP = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "3:4": (1080, 1440),
    "4:5": (1080, 1350),
    "4:9": (720, 1620),
}


def cleanup_dir(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)


@app.get("/health")
def health():
    return {"status": "ok", "service": "Split Studio Cloud Server"}


@app.post("/merge")
async def merge_video(
    background_tasks: BackgroundTasks,
    video_url: str = Form(...),
    reaction_file: UploadFile = File(...),
    aspect_ratio: str = Form("9:16"),
    camera_mode: str = Form("top"),   # top | bottom | left | right | circle
    split_pct: int = Form(35),        # 18 to 70
    auto_duck: bool = Form(True),
    overlay_text: Optional[str] = Form(None),
):
    """
    Downloads the linked video temporarily on the cloud server,
    merges it with the uploaded camera reaction clip using FFmpeg,
    returns the finished MP4, and deletes all temporary files afterward.
    """
    if not video_url.strip():
        raise HTTPException(status_code=400, detail="video_url is required")

    work_dir = tempfile.mkdtemp(prefix="splitstudio_")
    background_tasks.add_task(cleanup_dir, work_dir)

    out_w, out_h = RATIO_MAP.get(aspect_ratio, (1080, 1920))
    pct = max(18, min(70, split_pct)) / 100.0

    src_path = Path(work_dir) / "source.mp4"
    react_path = Path(work_dir) / "reaction.mp4"
    final_path = Path(work_dir) / "splitstudio_final.mp4"

    # Save uploaded reaction clip
    with open(react_path, "wb") as f:
        shutil.copyfileobj(reaction_file.file, f)

    # Fetch remote video temporarily via yt-dlp
    try:
        subprocess.run(
            [
                "yt-dlp",
                "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
                "--merge-output-format", "mp4",
                "-o", str(src_path),
                video_url.strip(),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Video download timed out on server.")
    except subprocess.CalledProcessError as e:
        raise HTTPException(status_code=400, detail=f"Could not fetch video: {e.stderr[-300:]}")

    # Build FFmpeg filter_complex according to camera_mode
    if camera_mode in ("top", "bottom"):
        cam_h = int(out_h * pct) // 2 * 2
        main_h = (out_h - cam_h) // 2 * 2
        top_part = f"[1:v]scale={out_w}:{cam_h}:force_original_aspect_ratio=increase,crop={out_w}:{cam_h}[cam]"
        main_part = f"[0:v]scale={out_w}:{main_h}:force_original_aspect_ratio=increase,crop={out_w}:{main_h}[main]"
        stack = "[cam][main]vstack=inputs=2[vout]" if camera_mode == "top" else "[main][cam]vstack=inputs=2[vout]"
        v_filter = f"{top_part};{main_part};{stack}"
    elif camera_mode in ("left", "right"):
        cam_w = int(out_w * pct) // 2 * 2
        main_w = (out_w - cam_w) // 2 * 2
        cam_part = f"[1:v]scale={cam_w}:{out_h}:force_original_aspect_ratio=increase,crop={cam_w}:{out_h}[cam]"
        main_part = f"[0:v]scale={main_w}:{out_h}:force_original_aspect_ratio=increase,crop={main_w}:{out_h}[main]"
        stack = "[cam][main]hstack=inputs=2[vout]" if camera_mode == "left" else "[main][cam]hstack=inputs=2[vout]"
        v_filter = f"{cam_part};{main_part};{stack}"
    else:
        # Floating circle overlay in top-left corner
        d = max(180, min(out_w, out_h) // 3)
        v_filter = (
            f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h}[main];"
            f"[1:v]scale={d}:{d}:force_original_aspect_ratio=increase,crop={d}:{d},format=yuva420p,"
            f"geq=lum='p(X,Y)':a='if(lte(hypot(X-{d}/2,Y-{d}/2),{d}/2-4),255,0)'[cam];"
            f"[main][cam]overlay=36:36:shortest=1[vout]"
        )

    main_vol = "0.28" if auto_duck else "0.85"
    a_filter = f"[0:a]volume={main_vol}[a0];[1:a]volume=1.0[a1];[a0][a1]amix=inputs=2:duration=shortest[aout]"

    cmd = [
        "ffmpeg", "-y",
        "-i", str(src_path),
        "-i", str(react_path),
        "-filter_complex", f"{v_filter};{a_filter}",
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        str(final_path),
    ]

    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
    except subprocess.CalledProcessError as e:
        raise HTTPException(status_code=500, detail=f"FFmpeg merge failed: {e.stderr[-300:]}")

    return FileResponse(
        path=str(final_path),
        media_type="video/mp4",
        filename="splitstudio_final.mp4",
    )
