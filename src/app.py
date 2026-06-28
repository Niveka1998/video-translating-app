"""
app.py — Gradio frontend for the video localization pipeline.

Pipeline steps:
  1. extract_slides.py    — detect slide boundaries, extract best frames
  2. ocr_blocks.py        — block-level OCR (Dutch)
  3. translate_blocks.py  — translate blocks to target language
  4. convert_for_painter.py — convert to painter format
  5. paint_translated_text.py — inpaint + redraw translated text
  6. generate_audio.py    — transcribe + translate + TTS + merge audio
  7. assemble.py          — combine redrawn slides + audio into final video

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
from pathlib import Path
from datetime import datetime

# ── helpers ───────────────────────────────────────────────────────────────────

STEPS = [
    ("extract_slides",        "Detecting slides"),
    ("ocr_blocks",            "Running OCR"),
    ("translate_blocks",      "Translating slide text"),
    ("convert_for_painter",   "Preparing for text replacement"),
    ("paint_translated_text", "Replacing slide text"),
    ("generate_audio",        "Generating translated audio"),
    ("assemble",              "Assembling final video"),
]

# Run from project root so input/output paths resolve correctly
os.chdir(Path(__file__).parent.parent)
SRC = Path(__file__).parent
OUTPUT_VIDEO = Path("output/final/translated_video.mp4")


def run_step(script_name, log_fn):
    script = SRC / f"{script_name}.py"
    log_fn(f"\n▶ Running {script_name}.py...")
    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True, text=True, cwd=str(Path.cwd())
    )
    if result.stdout:
        for line in result.stdout.strip().splitlines()[-30:]:  # last 30 lines
            log_fn(f"   {line}")
    if result.returncode != 0:
        log_fn(f"❌ {script_name} failed:")
        for line in result.stderr.strip().splitlines()[-20:]:
            log_fn(f"   {line}")
        return False
    log_fn(f"✅ {script_name} complete")
    return True


def setup_input_video(video_path):
    """Copy uploaded video to input/sample_video.mp4"""
    input_dir = Path("input")
    input_dir.mkdir(exist_ok=True)
    dest = input_dir / "sample_video.mp4"
    shutil.copy(video_path, dest)
    return str(dest)


def run_pipeline(video_file, target_lang, progress=gr.Progress(track_tqdm=True)):
    if video_file is None:
        yield "⚠️ Please upload a video first.", None
        return

    logs = []
    def log(msg):
        logs.append(msg)

    # Copy video to expected location
    log("📁 Preparing input video...")
    setup_input_video(video_file)

    # Patch target language into relevant scripts before running
    patch_target_lang(target_lang)

    total = len(STEPS)
    for i, (script_name, label) in enumerate(STEPS):
        progress((i) / total, desc=label)
        log(f"\n{'─'*50}")
        log(f"Step {i+1}/{total}: {label}")
        log(f"{'─'*50}")

        success = run_step(script_name, log)
        if not success:
            yield "\n".join(logs), None
            return

        progress((i + 1) / total, desc=f"{label} ✓")
        yield "\n".join(logs), None

    # Done
    log("\n" + "="*50)
    log("🎉 PIPELINE COMPLETE")
    log("="*50)

    if OUTPUT_VIDEO.exists():
        yield "\n".join(logs), str(OUTPUT_VIDEO)
    else:
        log(f"⚠️ Output video not found at {OUTPUT_VIDEO}")
        yield "\n".join(logs), None


def patch_target_lang(lang_code):
    """
    Patch TARGET_LANG in generate_audio.py and translate_blocks.py
    so the user's language choice propagates through the pipeline.
    """
    voice_map = {
        "de": "de-DE-ConradNeural",
        "fr": "fr-FR-HenriNeural",
        "es": "es-ES-AlvaroNeural",
        "it": "it-IT-DiegoNeural",
        "pt": "pt-PT-DuarteNeural",
        "nl": "nl-NL-MaartenNeural",
        "ru": "ru-RU-DmitryNeural",
        "ar": "ar-SA-HamedNeural",
        "zh": "zh-CN-YunxiNeural",
        "ja": "ja-JP-KeitaNeural",
        "ko": "ko-KR-InJoonNeural",
    }
    voice = voice_map.get(lang_code, "en-US-GuyNeural")

    for script_path, replacements in [
        (SRC / "translate_blocks.py", [
            ('TARGET_LANG = "de"', f'TARGET_LANG = "{lang_code}"'),
            ("TARGET_LANG = 'de'", f"TARGET_LANG = '{lang_code}'"),
        ]),
        (SRC / "generate_audio.py", [
            ('TARGET_LANG      = "de"', f'TARGET_LANG      = "{lang_code}"'),
            ("TARGET_LANG      = 'de'", f"TARGET_LANG      = '{lang_code}'"),
            ('VOICE            = "de-DE-ConradNeural"', f'VOICE            = "{voice}"'),
            ("VOICE            = 'de-DE-ConradNeural'", f"VOICE            = '{voice}'"),
        ]),
    ]:
        if script_path.exists():
            text = script_path.read_text(encoding="utf-8")
            for old, new in replacements:
                text = text.replace(old, new)
            script_path.write_text(text, encoding="utf-8")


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

/* Base */
body, .gradio-container {
    background: var(--black) !important;
    font-family: 'Inter', sans-serif !important;
    color: var(--text) !important;
}

/* Hide Gradio footer */
footer { display: none !important; }

/* Header */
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

/* Cards */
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

/* Upload zone */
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

/* Dropdown */
select, .gr-dropdown select {
    background: var(--dark) !important;
    border: 1px solid var(--border) !important;
    color: var(--text) !important;
    border-radius: 6px !important;
    font-family: 'Inter', sans-serif !important;
}

/* Run button */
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

/* Log terminal */
.log-terminal textarea {
    background: #080808 !important;
    border: 1px solid var(--border) !important;
    border-radius: 6px !important;
    color: #a8e8a8 !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 11px !important;
    line-height: 1.7 !important;
}

/* Step tracker */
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

/* Video output */
.gr-video {
    border: 1px solid var(--border) !important;
    border-radius: 8px !important;
    background: #000 !important;
}

/* Labels */
label, .gr-form label {
    color: var(--muted) !important;
    font-size: 11px !important;
    letter-spacing: 1px !important;
    text-transform: uppercase !important;
    font-family: 'JetBrains Mono', monospace !important;
}

/* Inputs */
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
"""

# ── UI ────────────────────────────────────────────────────────────────────────

LANGUAGES = [
    ("German", "de"),
    ("French", "fr"),
    ("Spanish", "es"),
    ("Italian", "it"),
    ("Portuguese", "pt"),
    ("Dutch", "nl"),
    ("Russian", "ru"),
    ("Arabic", "ar"),
    ("Chinese", "zh"),
    ("Japanese", "ja"),
    ("Korean", "ko"),
]

PIPELINE_STEPS = [
    "01  Detect slide boundaries",
    "02  OCR — extract Dutch text",
    "03  Translate slide text",
    "04  Prepare text replacement",
    "05  Redraw slides in target language",
    "06  Transcribe → translate → generate audio",
    "07  Assemble final video",
]

with gr.Blocks(title="VidLoc — Video Localisation") as demo:

    gr.HTML("""
    <div class="app-header">
        <p class="app-title">VIDLOC</p>
        <p class="app-subtitle">Automated Video Localisation Pipeline</p>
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
                value="de",
                label="Target language",
            )

            run_btn = gr.Button(
                "▶  Run pipeline",
                elem_classes=["run-btn"],
                variant="primary"
            )

            gr.HTML('</div>')

            # Pipeline steps overview
            steps_html = '<div class="panel" style="margin-top:16px;">'
            steps_html += '<span class="panel-label">Pipeline</span>'
            for step in PIPELINE_STEPS:
                num, label = step.split("  ", 1)
                steps_html += f'''
                <div class="step-row">
                    <span class="step-num">{num}</span>
                    <span>{label}</span>
                </div>'''
            steps_html += '</div>'
            gr.HTML(steps_html)

        # ── RIGHT COLUMN: output ──────────────────────────────────────────────
        with gr.Column(scale=2):

            log_output = gr.Textbox(
                label="Pipeline log",
                lines=22,
                max_lines=22,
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


if __name__ == "__main__":
    demo.launch(
        server_name="0.0.0.0",
        server_port=7861,
        show_error=True,
        inbrowser=True,
        css=CSS
    )