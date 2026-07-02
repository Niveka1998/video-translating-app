# """
# app.py — Gradio frontend for the video localization pipeline.
#
# Pipeline steps:
#   1. extract_slides.py    — detect slide boundaries, extract best frames
#   2. ocr_blocks.py        — block-level OCR (Dutch)
#   3. translate_blocks.py  — translate blocks to target language
#   4. convert_for_painter.py — convert to painter format
#   5. paint_translated_text.py — inpaint + redraw translated text
#   6. generate_audio.py    — transcribe + translate + TTS + merge audio
#   7. assemble.py          — combine redrawn slides + audio into final video
#
# Run:
#   pip install gradio
#   python app.py
# """
#
# import gradio as gr
# import subprocess
# import sys
# import os
# import json
# import shutil
# from pathlib import Path
# from datetime import datetime
#
# # ── helpers ───────────────────────────────────────────────────────────────────
#
# STEPS = [
#     ("extract_slides",        "Detecting slides"),
#     ("ocr_blocks",            "Running OCR"),
#     ("translate_blocks",      "Translating slide text"),
#     ("convert_for_painter",   "Preparing for text replacement"),
#     ("paint_translated_text", "Replacing slide text"),
#     ("generate_audio",        "Generating translated audio"),
#     ("assemble",              "Assembling final video"),
# ]
#
# FONT_MAP = {
#     "en": "fonts/NotoSans-VariableFont_wdth,wght.ttf",
#     "nl": "fonts/NotoSans-VariableFont_wdth,wght.ttf",
#     "es": "fonts/NotoSans-VariableFont_wdth,wght.ttf",
#     "ja": "fonts/NotoSansJP-VariableFont_wght.ttf",
#     "si": "fonts/NotoSansSinhala-VariableFont_wdth,wght.ttf",
# }
#
# # Run from project root so input/output paths resolve correctly
# os.chdir(Path(__file__).parent.parent)
# SRC = Path(__file__).parent
# OUTPUT_VIDEO = Path("output/final/translated_video.mp4")
#
# # Env vars passed to all subprocesses (set by patch_target_lang)
# _PIPELINE_ENV = {}
#
#
# def run_step(script_name, log_fn):
#     script = SRC / f"{script_name}.py"
#     log_fn(f"\n▶ Running {script_name}.py...")
#     env = {**os.environ, **_PIPELINE_ENV}
#     result = subprocess.run(
#         [sys.executable, str(script)],
#         capture_output=True, text=True, encoding="utf-8",
#         cwd=str(Path.cwd()), env=env
#     )
#     if result.stdout:
#         for line in result.stdout.strip().splitlines()[-30:]:  # last 30 lines
#             log_fn(f"   {line}")
#     if result.returncode != 0:
#         log_fn(f"❌ {script_name} failed:")
#         for line in result.stderr.strip().splitlines()[-20:]:
#             log_fn(f"   {line}")
#         return False
#     log_fn(f"✅ {script_name} complete")
#     return True
#
#
# def setup_input_video(video_path):
#     """Copy uploaded video to input/sample_video.mp4"""
#     input_dir = Path("input")
#     input_dir.mkdir(exist_ok=True)
#     dest = input_dir / "sample_video.mp4"
#     shutil.copy(video_path, dest)
#     return str(dest)
#
#
# def run_pipeline(video_file, target_lang, progress=gr.Progress(track_tqdm=True)):
#     if video_file is None:
#         yield "⚠️ Please upload a video first.", None
#         return
#
#     logs = []
#     def log(msg):
#         logs.append(msg)
#
#     # Copy video to expected location
#     log("📁 Preparing input video...")
#     setup_input_video(video_file)
#
#     # Patch target language into relevant scripts before running
#     patch_target_lang(target_lang)
#
#     total = len(STEPS)
#     for i, (script_name, label) in enumerate(STEPS):
#         progress((i) / total, desc=label)
#         log(f"\n{'─'*50}")
#         log(f"Step {i+1}/{total}: {label}")
#         log(f"{'─'*50}")
#
#         success = run_step(script_name, log)
#         if not success:
#             yield "\n".join(logs), None
#             return
#
#         progress((i + 1) / total, desc=f"{label} ✓")
#         yield "\n".join(logs), None
#
#     # Done
#     log("\n" + "="*50)
#     log("🎉 PIPELINE COMPLETE")
#     log("="*50)
#
#     if OUTPUT_VIDEO.exists():
#         yield "\n".join(logs), str(OUTPUT_VIDEO)
#     else:
#         log(f"⚠️ Output video not found at {OUTPUT_VIDEO}")
#         yield "\n".join(logs), None
#
#
# def patch_target_lang(lang_code):
#     """
#     Set language env vars so all subprocesses pick them up cleanly.
#     No file patching — uses VIDLOC_TARGET_LANG and VIDLOC_VOICE env vars.
#     Also patches translate_blocks.py TARGET_LANG directly (simple script).
#     """
#     voice_map = {
#         "en": "en-US-GuyNeural",
#         "nl": "nl-NL-MaartenNeural",
#         "es": "es-ES-AlvaroNeural",
#         "ja": "ja-JP-KeitaNeural",
#         "si": "si-LK-ThiliniNeural",
#     }
#     voice = voice_map.get(lang_code, "en-US-GuyNeural")
#
#     # Set env vars for generate_audio.py
#     _PIPELINE_ENV["VIDLOC_TARGET_LANG"] = lang_code
#     _PIPELINE_ENV["VIDLOC_VOICE"] = voice
#     _PIPELINE_ENV["VIDLOC_FONT"] = FONT_MAP.get(lang_code, "fonts/NotoSans-VariableFont_wdth,wght.ttf")
#
#     # Patch translate_blocks.py directly (it reads TARGET_LANG as a variable)
#     tb_path = SRC / "translate_blocks.py"
#     if tb_path.exists():
#         text = tb_path.read_text(encoding="utf-8")
#         import re
#         text = re.sub(r'TARGET_LANG\s*=\s*["\']\w+["\']', f'TARGET_LANG = "{lang_code}"', text)
#         tb_path.write_text(text, encoding="utf-8")
#
#
# # ── CSS ───────────────────────────────────────────────────────────────────────
#
# CSS = """
# @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Inter:wght@300;400;500;600&display=swap');
#
# :root {
#     --black:      #0a0a0a;
#     --dark:       #111111;
#     --card:       #161616;
#     --border:     #1e1e1e;
#     --cyan:       #00e5ff;
#     --cyan-dim:   #00b8cc;
#     --cyan-glow:  rgba(0, 229, 255, 0.12);
#     --cyan-glow2: rgba(0, 229, 255, 0.04);
#     --text:       #e8e8e8;
#     --muted:      #666;
#     --success:    #00e5ff;
#     --error:      #ff4444;
# }
#
# /* Base */
# body, .gradio-container {
#     background: var(--black) !important;
#     font-family: 'Inter', sans-serif !important;
#     color: var(--text) !important;
# }
#
# /* Hide Gradio footer */
# footer { display: none !important; }
#
# /* Header */
# .app-header {
#     text-align: center;
#     padding: 48px 24px 32px;
#     border-bottom: 1px solid var(--border);
#     margin-bottom: 32px;
#     position: relative;
# }
# .app-header::after {
#     content: '';
#     position: absolute;
#     bottom: -1px;
#     left: 50%;
#     transform: translateX(-50%);
#     width: 120px;
#     height: 2px;
#     background: var(--cyan);
#     box-shadow: 0 0 20px var(--cyan);
# }
# .app-title {
#     font-family: 'JetBrains Mono', monospace;
#     font-size: 28px;
#     font-weight: 600;
#     color: var(--cyan);
#     letter-spacing: -0.5px;
#     margin: 0 0 8px;
#     text-shadow: 0 0 40px rgba(0,229,255,0.4);
# }
# .app-subtitle {
#     font-size: 13px;
#     color: var(--muted);
#     font-weight: 300;
#     letter-spacing: 2px;
#     text-transform: uppercase;
#     margin: 0;
# }
#
# /* Cards */
# .panel {
#     background: var(--card);
#     border: 1px solid var(--border);
#     border-radius: 8px;
#     padding: 24px;
# }
# .panel-label {
#     font-family: 'JetBrains Mono', monospace;
#     font-size: 10px;
#     letter-spacing: 2px;
#     text-transform: uppercase;
#     color: var(--cyan);
#     margin-bottom: 16px;
#     display: block;
# }
#
# /* Upload zone */
# .upload-zone {
#     border: 1.5px dashed var(--border) !important;
#     border-radius: 8px !important;
#     background: var(--cyan-glow2) !important;
#     transition: border-color 0.2s, background 0.2s !important;
# }
# .upload-zone:hover {
#     border-color: var(--cyan-dim) !important;
#     background: var(--cyan-glow) !important;
# }
#
# /* Dropdown */
# select, .gr-dropdown select {
#     background: var(--dark) !important;
#     border: 1px solid var(--border) !important;
#     color: var(--text) !important;
#     border-radius: 6px !important;
#     font-family: 'Inter', sans-serif !important;
# }
#
# /* Run button */
# .run-btn {
#     background: var(--cyan) !important;
#     color: #000 !important;
#     border: none !important;
#     border-radius: 6px !important;
#     font-family: 'JetBrains Mono', monospace !important;
#     font-size: 13px !important;
#     font-weight: 600 !important;
#     letter-spacing: 1px !important;
#     text-transform: uppercase !important;
#     padding: 14px 28px !important;
#     width: 100% !important;
#     cursor: pointer !important;
#     transition: box-shadow 0.2s, transform 0.1s !important;
#     box-shadow: 0 0 24px rgba(0,229,255,0.25) !important;
# }
# .run-btn:hover {
#     box-shadow: 0 0 40px rgba(0,229,255,0.45) !important;
#     transform: translateY(-1px) !important;
# }
# .run-btn:active { transform: translateY(0) !important; }
#
# /* Log terminal */
# .log-terminal textarea {
#     background: #080808 !important;
#     border: 1px solid var(--border) !important;
#     border-radius: 6px !important;
#     color: #a8e8a8 !important;
#     font-family: 'JetBrains Mono', monospace !important;
#     font-size: 11px !important;
#     line-height: 1.7 !important;
# }
#
# /* Step tracker */
# .step-row {
#     display: flex;
#     align-items: center;
#     gap: 10px;
#     padding: 8px 0;
#     border-bottom: 1px solid var(--border);
#     font-size: 13px;
#     color: var(--muted);
# }
# .step-row:last-child { border-bottom: none; }
# .step-num {
#     font-family: 'JetBrains Mono', monospace;
#     font-size: 10px;
#     color: var(--cyan);
#     width: 24px;
#     text-align: right;
#     flex-shrink: 0;
# }
#
# /* Video output */
# .gr-video {
#     border: 1px solid var(--border) !important;
#     border-radius: 8px !important;
#     background: #000 !important;
# }
#
# /* Labels */
# label, .gr-form label {
#     color: var(--muted) !important;
#     font-size: 11px !important;
#     letter-spacing: 1px !important;
#     text-transform: uppercase !important;
#     font-family: 'JetBrains Mono', monospace !important;
# }
#
# /* Inputs */
# input, textarea {
#     background: var(--dark) !important;
#     border: 1px solid var(--border) !important;
#     color: var(--text) !important;
#     border-radius: 6px !important;
# }
# input:focus, textarea:focus {
#     border-color: var(--cyan-dim) !important;
#     box-shadow: 0 0 0 2px var(--cyan-glow) !important;
# }
# """
#
# # ── UI ────────────────────────────────────────────────────────────────────────
#
# LANGUAGES = [
#     ("English", "en"),
#     ("Dutch", "nl"),
#     ("Spanish", "es"),
#     ("Japanese", "ja"),
#     ("Sinhala (optional)", "si"),
# ]
#
# PIPELINE_STEPS = [
#     "01  Detect slide boundaries",
#     "02  OCR — extract Dutch text",
#     "03  Translate slide text",
#     "04  Prepare text replacement",
#     "05  Redraw slides in target language",
#     "06  Transcribe → translate → generate audio",
#     "07  Assemble final video",
# ]
#
# with gr.Blocks(title="VidLoc — Video Localisation") as demo:
#
#     gr.HTML("""
#     <div class="app-header">
#         <p class="app-title">VIDLOC</p>
#         <p class="app-subtitle">Automated Video Localisation Pipeline</p>
#     </div>
#     """)
#
#     with gr.Row(equal_height=False):
#
#         # ── LEFT COLUMN: controls ─────────────────────────────────────────────
#         with gr.Column(scale=1, min_width=320):
#
#             gr.HTML('<div class="panel">')
#             gr.HTML('<span class="panel-label">Input</span>')
#
#             video_input = gr.File(
#                 label="Video file",
#                 file_types=[".mp4", ".mkv", ".mov", ".avi"],
#                 type="filepath",
#                 elem_classes=["upload-zone"]
#             )
#
#             target_lang = gr.Dropdown(
#                 choices=[(label, code) for label, code in LANGUAGES],
#                 value="en",
#                 label="Target language",
#             )
#
#             run_btn = gr.Button(
#                 "▶  Run pipeline",
#                 elem_classes=["run-btn"],
#                 variant="primary"
#             )
#
#             gr.HTML('</div>')
#
#             # Pipeline steps overview
#             steps_html = '<div class="panel" style="margin-top:16px;">'
#             steps_html += '<span class="panel-label">Pipeline</span>'
#             for step in PIPELINE_STEPS:
#                 num, label = step.split("  ", 1)
#                 steps_html += f'''
#                 <div class="step-row">
#                     <span class="step-num">{num}</span>
#                     <span>{label}</span>
#                 </div>'''
#             steps_html += '</div>'
#             gr.HTML(steps_html)
#
#         # ── RIGHT COLUMN: output ──────────────────────────────────────────────
#         with gr.Column(scale=2):
#
#             log_output = gr.Textbox(
#                 label="Pipeline log",
#                 lines=22,
#                 max_lines=22,
#                 interactive=False,
#                 placeholder="Logs will appear here once the pipeline starts...",
#                 elem_classes=["log-terminal"]
#             )
#
#             video_output = gr.Video(
#                 label="Translated video",
#                 height=360,
#             )
#
#     # ── events ────────────────────────────────────────────────────────────────
#
#     run_btn.click(
#         fn=run_pipeline,
#         inputs=[video_input, target_lang],
#         outputs=[log_output, video_output],
#         show_progress=True
#     )
#
#
# if __name__ == "__main__":
#     demo.launch(
#         server_name="0.0.0.0",
#         server_port=7861,
#         show_error=True,
#         inbrowser=True,
#         css=CSS
#     )

"""
app.py — Gradio frontend for the video localization pipeline.

Stateful pipeline:
- First run: Extracts slides, runs OCR, transcribes audio (shared data)
- Subsequent runs: Only translates text, paints, generates audio for new language

Pipeline steps:
  1. extract_slides.py    — detect slide boundaries, extract best frames (ONCE)
  2. ocr_blocks.py        — block-level OCR (Dutch) (ONCE)
  3. translate_blocks.py  — translate blocks to target language (PER LANGUAGE)
  4. convert_for_painter.py — convert to painter format (PER LANGUAGE)
  5. paint_translated_text.py — inpaint + redraw translated text (PER LANGUAGE)
  6. generate_audio.py    — transcribe + translate + TTS + merge audio (PER LANGUAGE)
  7. assemble.py          — combine redrawn slides + audio into final video (PER LANGUAGE)

Run:
  pip install gradio
  python app.py
"""

import gradio as gr
import subprocess
import sys
import os
import json
import shutil
import time
from pathlib import Path
from datetime import datetime
import hashlib

# ── helpers ───────────────────────────────────────────────────────────────────

STEPS = {
    "shared": [
        ("extract_slides", "Detecting slides"),
        ("ocr_blocks", "Running OCR"),
    ],
    "per_language": [
        ("translate_blocks", "Translating slide text"),
        ("convert_for_painter", "Preparing for text replacement"),
        ("paint_translated_text", "Replacing slide text"),
        ("generate_audio", "Generating translated audio"),
        ("assemble", "Assembling final video"),
    ]
}

LANGUAGES = [
    ("English", "en"),
    ("Dutch", "nl"),
    ("Spanish", "es"),
    ("Japanese", "ja"),
    ("Sinhala", "si"),
]

VOICE_MAP = {
    "en": "en-US-GuyNeural",
    "nl": "nl-NL-MaartenNeural",
    "es": "es-ES-AlvaroNeural",
    "ja": "ja-JP-KeitaNeural",
    "si": "si-LK-ThiliniNeural",
}

FONT_MAP = {
    "en": "fonts/NotoSans-VariableFont_wdth,wght.ttf",
    "nl": "fonts/NotoSans-VariableFont_wdth,wght.ttf",
    "es": "fonts/NotoSans-VariableFont_wdth,wght.ttf",
    "ja": "fonts/NotoSansJP-VariableFont_wght.ttf",
    "si": "fonts/NotoSansSinhala-VariableFont_wdth,wght.ttf",
}

# Run from project root so input/output paths resolve correctly
os.chdir(Path(__file__).parent.parent)
SRC = Path(__file__).parent
OUTPUT_BASE = Path("output")

# Track pipeline state
PIPELINE_STATE = {
    "shared_done": False,
    "video_hash": None,
    "processed_languages": [],
    "available_videos": {},
}

STATE_FILE = OUTPUT_BASE / "pipeline_state.json"


def load_state():
    """Load pipeline state from disk."""
    global PIPELINE_STATE
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                PIPELINE_STATE = json.load(f)
            print(f"📂 Loaded pipeline state: {len(PIPELINE_STATE.get('processed_languages', []))} languages processed")
        except:
            PIPELINE_STATE = {"shared_done": False, "processed_languages": [], "available_videos": {}}
    return PIPELINE_STATE


def save_state():
    """Save pipeline state to disk."""
    STATE_FILE.parent.mkdir(exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(PIPELINE_STATE, f, indent=2)


def get_video_hash(video_path):
    """Get a hash of the video file to detect changes."""
    if not video_path:
        return None
    # Use file size + modification time as quick hash
    stat = Path(video_path).stat()
    return hashlib.md5(f"{stat.st_size}_{stat.st_mtime}".encode()).hexdigest()


def setup_input_video(video_path):
    """Copy uploaded video to input/sample_video.mp4 and track its hash."""
    input_dir = Path("input")
    input_dir.mkdir(exist_ok=True)
    dest = input_dir / "sample_video.mp4"
    shutil.copy(video_path, dest)

    # Check if video changed
    new_hash = get_video_hash(video_path)
    if PIPELINE_STATE.get("video_hash") != new_hash:
        print("🔄 New video detected - resetting shared state")
        PIPELINE_STATE["shared_done"] = False
        PIPELINE_STATE["video_hash"] = new_hash
        PIPELINE_STATE["processed_languages"] = []
        PIPELINE_STATE["available_videos"] = {}
        save_state()

    return str(dest)


def run_step(script_name, log_fn, env_override=None):
    """Run a single pipeline step."""
    script = SRC / f"{script_name}.py"
    if not script.exists():
        log_fn(f"❌ Script not found: {script}")
        return False

    env = os.environ.copy()
    if env_override:
        env.update(env_override)

    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True, text=True, encoding="utf-8",
        cwd=str(Path.cwd()), env=env
    )

    if result.stdout:
        for line in result.stdout.strip().splitlines()[-30:]:
            log_fn(f"   {line}")

    if result.returncode != 0:
        log_fn(f"❌ {script_name} failed:")
        for line in result.stderr.strip().splitlines()[-20:]:
            log_fn(f"   {line}")
        return False

    log_fn(f"✅ {script_name} complete")
    return True


def prepare_for_language(lang_code, log_fn):
    """Prepare pipeline for a specific language."""
    # Set environment variables
    env_vars = {
        "VIDLOC_TARGET_LANG": lang_code,
        "VIDLOC_VOICE": VOICE_MAP.get(lang_code, "en-US-GuyNeural"),
        "VIDLOC_FONT": FONT_MAP.get(lang_code, "fonts/NotoSans-VariableFont_wdth,wght.ttf"),
    }

    for key, value in env_vars.items():
        os.environ[key] = value

    # Patch translate_blocks.py
    tb_path = SRC / "translate_blocks.py"
    if tb_path.exists():
        text = tb_path.read_text(encoding="utf-8")
        import re
        text = re.sub(r'TARGET_LANG\s*=\s*["\']\w+["\']', f'TARGET_LANG = "{lang_code}"', text)
        tb_path.write_text(text, encoding="utf-8")
        log_fn(f"🔧 Patched translate_blocks.py for language: {lang_code}")

    return True


def backup_language_outputs(lang_code, log_fn):
    """Backup language-specific outputs."""
    lang_dir = OUTPUT_BASE / f"lang_{lang_code}"
    lang_dir.mkdir(exist_ok=True)

    # Backup translated blocks
    blocks_trans = OUTPUT_BASE / "slides" / "blocks_translated.json"
    if blocks_trans.exists():
        shutil.copy(blocks_trans, lang_dir / "blocks_translated.json")
        log_fn(f"📁 Backed up translated blocks for {lang_code}")

    # Backup translated audio transcript
    transcript_trans = OUTPUT_BASE / "audio" / "transcript_translated.json"
    if transcript_trans.exists():
        shutil.copy(transcript_trans, lang_dir / "transcript_translated.json")
        log_fn(f"📁 Backed up transcript for {lang_code}")

    # Backup final video
    final_video = OUTPUT_BASE / "final" / "translated_video.mp4"
    if final_video.exists():
        video_path = lang_dir / f"video_{lang_code}.mp4"
        shutil.copy(final_video, video_path)
        log_fn(f"📁 Backed up video for {lang_code} → {video_path}")
        return str(video_path)

    return None


def check_shared_data(log_fn):
    """Check if shared data exists and is valid."""
    required_files = [
        "output/slides/ocr_blocks.json",
        "output/slides/slides_ocr.json",
        "output/slides/timestamps.json",
        "output/audio/transcript.json",
    ]

    missing = []
    for file_path in required_files:
        if not Path(file_path).exists():
            missing.append(file_path)

    if missing:
        log_fn(f"⚠️ Missing shared data: {', '.join(missing)}")
        return False

    log_fn("✅ All shared data available")
    return True


def run_shared_steps(log_fn, progress=gr.Progress(track_tqdm=True)):
    """Run the shared steps (slide extraction and OCR)."""
    log_fn("\n" + "=" * 60)
    log_fn("📋 RUNNING SHARED STEPS (Slide Extraction & OCR)")
    log_fn("=" * 60)

    # Check if shared steps are already done
    if PIPELINE_STATE.get("shared_done", False) and check_shared_data(log_fn):
        log_fn("✅ Shared steps already completed - skipping")
        return True

    total = len(STEPS["shared"])
    for i, (script_name, label) in enumerate(STEPS["shared"]):
        progress((i) / total, desc=label)
        log_fn(f"\n{'─' * 50}")
        log_fn(f"Step {i + 1}/{total}: {label}")
        log_fn(f"{'─' * 50}")

        success = run_step(script_name, log_fn)
        if not success:
            log_fn(f"❌ Shared step failed: {script_name}")
            return False

        progress((i + 1) / total, desc=f"{label} ✓")

    # Mark shared steps as done
    PIPELINE_STATE["shared_done"] = True
    save_state()

    log_fn("\n✅ All shared steps complete")
    return True


def run_language_steps(lang_code, log_fn, progress=gr.Progress(track_tqdm=True)):
    """Run the language-specific steps (translation, painting, audio)."""
    log_fn(f"\n{'=' * 60}")
    log_fn(f"🌍 PROCESSING LANGUAGE: {lang_code.upper()}")
    log_fn(f"{'=' * 60}")

    # Check if this language was already processed
    if lang_code in PIPELINE_STATE.get("processed_languages", []):
        log_fn(f"✅ Language {lang_code.upper()} already processed")
        video_path = PIPELINE_STATE.get("available_videos", {}).get(lang_code)
        if video_path and Path(video_path).exists():
            log_fn(f"📁 Found existing video: {video_path}")
            return True, video_path
        else:
            log_fn(f"⚠️ Language processed but video missing - re-running")

    # Prepare for this language
    prepare_for_language(lang_code, log_fn)

    total = len(STEPS["per_language"])
    for i, (script_name, label) in enumerate(STEPS["per_language"]):
        progress((i) / total, desc=f"{label} ({lang_code.upper()})")
        log_fn(f"\n{'─' * 50}")
        log_fn(f"Step {i + 1}/{total}: {label} ({lang_code.upper()})")
        log_fn(f"{'─' * 50}")

        success = run_step(script_name, log_fn)
        if not success:
            log_fn(f"❌ Pipeline failed for {lang_code.upper()} at {script_name}")
            return False, None

        progress((i + 1) / total, desc=f"{label} ✓ ({lang_code.upper()})")

    # Backup outputs for this language
    video_path = backup_language_outputs(lang_code, log_fn)

    # Update state
    if lang_code not in PIPELINE_STATE["processed_languages"]:
        PIPELINE_STATE["processed_languages"].append(lang_code)
    if video_path:
        PIPELINE_STATE["available_videos"][lang_code] = video_path
    save_state()

    log_fn(f"\n✅ Completed language: {lang_code.upper()}")
    return True, video_path


def run_pipeline(video_file, target_lang, progress=gr.Progress(track_tqdm=True)):
    """
    Main pipeline function.
    First run: Does everything.
    Subsequent runs: Only translates, paints, generates audio.
    """
    if video_file is None:
        return "⚠️ Please upload a video first.", None

    logs = []

    def log(msg):
        logs.append(msg)
        print(msg)

    # Load state
    load_state()

    # Copy video and check if changed
    log("📁 Preparing input video...")
    setup_input_video(video_file)

    # Step 1: Run shared steps if not done
    if not run_shared_steps(log, progress):
        return "\n".join(logs), None

    # Step 2: Run language-specific steps
    success, video_path = run_language_steps(target_lang, log, progress)

    if not success:
        return "\n".join(logs), None

    # Final message
    log("\n" + "=" * 60)
    log("🎉 PIPELINE COMPLETE")
    log("=" * 60)
    log(f"✅ Language: {target_lang.upper()}")
    log(f"📁 Output: {video_path}")
    log("\n💡 Tip: Select another language and run again")
    log("   Shared steps (OCR, slides) will be reused")

    return "\n".join(logs), video_path


def reset_pipeline():
    """Reset the pipeline state to force re-running shared steps."""
    global PIPELINE_STATE
    PIPELINE_STATE = {
        "shared_done": False,
        "video_hash": None,
        "processed_languages": [],
        "available_videos": {},
    }
    save_state()
    return "✅ Pipeline state reset. Next run will re-extract slides and OCR.", None


def get_status():
    """Get current pipeline status."""
    load_state()

    status = []
    status.append("=" * 50)
    status.append("📊 PIPELINE STATUS")
    status.append("=" * 50)

    shared_status = "✅ Done" if PIPELINE_STATE.get("shared_done") else "⏳ Not run"
    status.append(f"Shared steps (OCR, slides): {shared_status}")

    processed = PIPELINE_STATE.get("processed_languages", [])
    if processed:
        status.append(f"Processed languages: {', '.join(l.upper() for l in processed)}")
        status.append("\nAvailable videos:")
        for lang, path in PIPELINE_STATE.get("available_videos", {}).items():
            if Path(path).exists():
                size = Path(path).stat().st_size / (1024 * 1024)
                status.append(f"  ✅ {lang.upper()}: {path} ({size:.1f} MB)")
            else:
                status.append(f"  ❌ {lang.upper()}: video missing")
    else:
        status.append("No languages processed yet")

    return "\n".join(status)


# ── CSS ───────────────────────────────────────────────────────────────────────

CSS = """
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Inter:wght@300;400;500;600&display=swap');

:root {
    --black:      #0a0a0a;
    --dark:       #111111;
    --card:       #161616;
    --border:     #1e1e1e;
    --cyan:       #00e5ff;
    --cyan-dim:   #00b8cc;
    --cyan-glow:  rgba(0, 229, 255, 0.12);
    --cyan-glow2: rgba(0, 229, 255, 0.04);
    --text:       #e8e8e8;
    --muted:      #666;
    --success:    #00e5ff;
    --error:      #ff4444;
}

body, .gradio-container {
    background: var(--black) !important;
    font-family: 'Inter', sans-serif !important;
    color: var(--text) !important;
}
footer { display: none !important; }

.app-header {
    text-align: center;
    padding: 48px 24px 32px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 32px;
    position: relative;
}
.app-header::after {
    content: '';
    position: absolute;
    bottom: -1px;
    left: 50%;
    transform: translateX(-50%);
    width: 120px;
    height: 2px;
    background: var(--cyan);
    box-shadow: 0 0 20px var(--cyan);
}
.app-title {
    font-family: 'JetBrains Mono', monospace;
    font-size: 28px;
    font-weight: 600;
    color: var(--cyan);
    letter-spacing: -0.5px;
    margin: 0 0 8px;
    text-shadow: 0 0 40px rgba(0,229,255,0.4);
}
.app-subtitle {
    font-size: 13px;
    color: var(--muted);
    font-weight: 300;
    letter-spacing: 2px;
    text-transform: uppercase;
    margin: 0;
}

.panel {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 24px;
}
.panel-label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    letter-spacing: 2px;
    text-transform: uppercase;
    color: var(--cyan);
    margin-bottom: 16px;
    display: block;
}

.upload-zone {
    border: 1.5px dashed var(--border) !important;
    border-radius: 8px !important;
    background: var(--cyan-glow2) !important;
    transition: border-color 0.2s, background 0.2s !important;
}
.upload-zone:hover {
    border-color: var(--cyan-dim) !important;
    background: var(--cyan-glow) !important;
}

select, .gr-dropdown select {
    background: var(--dark) !important;
    border: 1px solid var(--border) !important;
    color: var(--text) !important;
    border-radius: 6px !important;
    font-family: 'Inter', sans-serif !important;
}

.run-btn {
    background: var(--cyan) !important;
    color: #000 !important;
    border: none !important;
    border-radius: 6px !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    letter-spacing: 1px !important;
    text-transform: uppercase !important;
    padding: 14px 28px !important;
    width: 100% !important;
    cursor: pointer !important;
    transition: box-shadow 0.2s, transform 0.1s !important;
    box-shadow: 0 0 24px rgba(0,229,255,0.25) !important;
}
.run-btn:hover {
    box-shadow: 0 0 40px rgba(0,229,255,0.45) !important;
    transform: translateY(-1px) !important;
}
.run-btn:active { transform: translateY(0) !important; }

.reset-btn {
    background: #dc2626 !important;
    color: #fff !important;
    border: none !important;
    border-radius: 6px !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 12px !important;
    font-weight: 500 !important;
    padding: 10px 20px !important;
    cursor: pointer !important;
    transition: box-shadow 0.2s !important;
}
.reset-btn:hover {
    box-shadow: 0 0 30px rgba(220, 38, 38, 0.3) !important;
}

.status-btn {
    background: #374151 !important;
    color: #fff !important;
    border: none !important;
    border-radius: 6px !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 12px !important;
    font-weight: 500 !important;
    padding: 10px 20px !important;
    cursor: pointer !important;
    transition: box-shadow 0.2s !important;
}
.status-btn:hover {
    box-shadow: 0 0 30px rgba(55, 65, 81, 0.3) !important;
}

.log-terminal textarea {
    background: #080808 !important;
    border: 1px solid var(--border) !important;
    border-radius: 6px !important;
    color: #a8e8a8 !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 11px !important;
    line-height: 1.7 !important;
}

.gr-video {
    border: 1px solid var(--border) !important;
    border-radius: 8px !important;
    background: #000 !important;
}

label, .gr-form label {
    color: var(--muted) !important;
    font-size: 11px !important;
    letter-spacing: 1px !important;
    text-transform: uppercase !important;
    font-family: 'JetBrains Mono', monospace !important;
}

input, textarea {
    background: var(--dark) !important;
    border: 1px solid var(--border) !important;
    color: var(--text) !important;
    border-radius: 6px !important;
}
input:focus, textarea:focus {
    border-color: var(--cyan-dim) !important;
    box-shadow: 0 0 0 2px var(--cyan-glow) !important;
}

.status-info {
    background: var(--cyan-glow) !important;
    border: 1px solid var(--cyan-dim) !important;
    border-radius: 6px !important;
    padding: 12px !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 11px !important;
    line-height: 1.6 !important;
    color: var(--text) !important;
}

.step-row {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 0;
    border-bottom: 1px solid var(--border);
    font-size: 13px;
    color: var(--muted);
}
.step-row:last-child { border-bottom: none; }
.step-num {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    color: var(--cyan);
    width: 24px;
    text-align: right;
    flex-shrink: 0;
}
.step-done {
    color: var(--cyan);
}
.step-pending {
    color: var(--muted);
}
"""

# ── UI ────────────────────────────────────────────────────────────────────────

PIPELINE_STEPS = [
    ("01", "Detect slide boundaries", "extract_slides"),
    ("02", "OCR — extract Dutch text", "ocr_blocks"),
    ("03", "Translate slide text", "translate_blocks"),
    ("04", "Prepare text replacement", "convert_for_painter"),
    ("05", "Redraw slides in target language", "paint_translated_text"),
    ("06", "Transcribe → translate → generate audio", "generate_audio"),
    ("07", "Assemble final video", "assemble"),
]

with gr.Blocks(title="VidLoc — Video Localisation") as demo:
    gr.HTML("""
    <div class="app-header">
        <p class="app-title">VIDLOC</p>
        <p class="app-subtitle">Stateful Video Localisation Pipeline</p>
    </div>
    """)

    with gr.Row(equal_height=False):
        # ── LEFT COLUMN: controls ─────────────────────────────────────────────
        with gr.Column(scale=1, min_width=320):
            gr.HTML('<div class="panel">')
            gr.HTML('<span class="panel-label">Input</span>')

            video_input = gr.File(
                label="Video file",
                file_types=[".mp4", ".mkv", ".mov", ".avi"],
                type="filepath",
                elem_classes=["upload-zone"]
            )

            target_lang = gr.Dropdown(
                choices=[(label, code) for label, code in LANGUAGES],
                value="en",
                label="Target language"
            )

            run_btn = gr.Button(
                "▶  Run pipeline for selected language",
                elem_classes=["run-btn"],
                variant="primary"
            )

            gr.HTML('</div>')

            # Status panel
            gr.HTML('<div class="panel" style="margin-top:16px;">')
            gr.HTML('<span class="panel-label">Pipeline Status</span>')

            status_output = gr.Textbox(
                label="",
                lines=6,
                max_lines=6,
                interactive=False,
                value="Click 'Check Status' to see pipeline state",
                elem_classes=["status-info"]
            )

            with gr.Row():
                status_btn = gr.Button(
                    "📊 Check Status",
                    elem_classes=["status-btn"],
                    size="sm"
                )
                reset_btn = gr.Button(
                    "🔄 Reset Pipeline",
                    elem_classes=["reset-btn"],
                    size="sm"
                )

            gr.HTML('</div>')

            # Pipeline steps overview
            steps_html = '<div class="panel" style="margin-top:16px;">'
            steps_html += '<span class="panel-label">Pipeline Steps</span>'
            for num, label, _ in PIPELINE_STEPS:
                steps_html += f'''
                <div class="step-row">
                    <span class="step-num">{num}</span>
                    <span id="step_{num}">{label}</span>
                </div>'''
            steps_html += '</div>'
            gr.HTML(steps_html)

        # ── RIGHT COLUMN: output ──────────────────────────────────────────────
        with gr.Column(scale=2):
            log_output = gr.Textbox(
                label="Pipeline log",
                lines=20,
                max_lines=20,
                interactive=False,
                placeholder="Logs will appear here once the pipeline starts...",
                elem_classes=["log-terminal"]
            )

            video_output = gr.Video(
                label="Translated video",
                height=360,
            )

    # ── events ────────────────────────────────────────────────────────────────

    run_btn.click(
        fn=run_pipeline,
        inputs=[video_input, target_lang],
        outputs=[log_output, video_output],
        show_progress=True
    )

    status_btn.click(
        fn=get_status,
        inputs=[],
        outputs=[status_output]
    )

    reset_btn.click(
        fn=reset_pipeline,
        inputs=[],
        outputs=[status_output, video_output]
    )

if __name__ == "__main__":
    # Load state on startup
    load_state()
    print(
        f"🚀 VidLoc started. State: shared_done={PIPELINE_STATE.get('shared_done')}, processed={PIPELINE_STATE.get('processed_languages', [])}")

    demo.launch(
        server_name="0.0.0.0",
        server_port=7861,
        show_error=True,
        inbrowser=True,
        css=CSS
    )