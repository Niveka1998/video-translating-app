"""
assemble.py

Final assembly: redrawn slides + translated audio + burned-in subtitles → MP4.

Key fixes:
- drawbox wipes original caption area (bottom 90px) on every frame
- SRT timestamps are remapped to the assembled video timeline (not original)
- Subtitle font size reduced to 16
"""

import json
import os
import subprocess
import shutil
from pathlib import Path

# --- CONFIG ---
ORIGINAL_VIDEO    = "input/sample_video.mp4"
TIMESTAMPS_JSON   = "output/slides/timestamps.json"
TRANSLATED_FRAMES = "output/slides/translated_frames"
ORIGINAL_FRAMES   = "output/slides"
AUDIO_TRACK       = "output/audio/tts_merged.mp3"
TRANSLATED_JSON   = "output/audio/transcript_translated.json"
OUTPUT_DIR        = "output/final"
OUTPUT_VIDEO      = f"{OUTPUT_DIR}/translated_video.mp4"
TEMP_DIR          = "output/final/temp"
SRT_PATH          = f"{OUTPUT_DIR}/subtitles.srt"

# Height of original caption bar to black out (pixels from bottom)
CAPTION_BAR_HEIGHT = 90

SUBTITLE_STYLE = (
    "FontName=Arial,"
    "FontSize=16,"
    "PrimaryColour=&H00FFFFFF,"
    "OutlineColour=&H00000000,"
    "BackColour=&H90000000,"
    "Bold=1,"
    "Alignment=2,"
    "MarginV=8"
)
# --------------

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(TEMP_DIR, exist_ok=True)

print("=" * 60)
print("ASSEMBLING FINAL VIDEO")
print("=" * 60)


# ── STEP 1: Load data ─────────────────────────────────────────────────────────

print("\n[1/6] Loading data...")

with open(TIMESTAMPS_JSON, "r") as f:
    slides = json.load(f)

transcript = []
if Path(TRANSLATED_JSON).exists():
    with open(TRANSLATED_JSON, "r", encoding="utf-8") as f:
        transcript = json.load(f)
    print(f"  {len(slides)} slides, {len(transcript)} transcript segments")
else:
    print(f"  WARNING: No transcript — subtitles will be skipped")


# ── STEP 2: Video dimensions ─────────────────────────────────────────────────

print("\n[2/6] Reading video info...")

result = subprocess.run([
    "ffprobe", "-v", "error",
    "-select_streams", "v:0",
    "-show_entries", "stream=width,height,r_frame_rate",
    "-of", "csv=p=0",
    ORIGINAL_VIDEO
], capture_output=True, text=True)

if result.returncode != 0 or not result.stdout.strip():
    width, height, fps = 1280, 720, 25
    print("  ffprobe failed — using 1280x720 @ 25fps")
else:
    parts = result.stdout.strip().split(",")
    width = int(parts[0])
    height = int(parts[1])
    num, den = parts[2].split("/")
    fps = int(num) / int(den)
    print(f"  {width}x{height} @ {fps:.2f}fps")


# ── STEP 3: Create per-slide clips ───────────────────────────────────────────
# Each clip has a black bar over the original caption area at the bottom.

print("\n[3/6] Creating slide clips...")

clip_paths = []
clip_durations = []   # track actual durations for SRT remapping

for slide in slides:
    idx      = slide["slide_index"]
    duration = round(slide["end"] - slide["start"], 3)
    if duration < 0.5:
        duration = 0.5

    frame_name = f"slide_{idx:03d}.png"
    candidates = [
        Path(TRANSLATED_FRAMES) / frame_name,
        Path(ORIGINAL_FRAMES) / frame_name,
        Path(slide.get("path", "")),
    ]
    frame_path = next((p for p in candidates if p.exists()), None)

    if frame_path is None:
        print(f"  Slide {idx:03d}: no frame — skipping")
        continue

    source = "redrawn" if TRANSLATED_FRAMES in str(frame_path) else "original"
    print(f"  Slide {idx:03d}: {duration:.2f}s ({source})")

    clip_path = Path(TEMP_DIR) / f"clip_{idx:03d}.mp4"

    # Scale + pad + drawbox to black out original caption area
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"drawbox=x=0:y=ih-{CAPTION_BAR_HEIGHT}:w=iw:h={CAPTION_BAR_HEIGHT}"
        f":color=black:t=fill"
    )

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1",
        "-i", str(frame_path),
        "-t", str(duration),
        "-vf", vf,
        "-r", str(fps),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        str(clip_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"    ERROR: {result.stderr[-150:]}")
        continue

    clip_paths.append(clip_path)
    clip_durations.append((slide["start"], slide["end"], duration))

if not clip_paths:
    print("ERROR: No clips generated.")
    exit(1)

print(f"\n  Created {len(clip_paths)} clips")


# ── STEP 4: Concatenate ──────────────────────────────────────────────────────

print("\n[4/6] Concatenating clips...")

clip_list = Path(TEMP_DIR) / "clips.txt"
with open(clip_list, "w", encoding="utf-8") as f:
    for cp in clip_paths:
        safe_path = str(cp.resolve()).replace("\\", "/")
        f.write(f"file '{safe_path}'\n")

silent_video = Path(TEMP_DIR) / "silent_video.mp4"
result = subprocess.run([
    "ffmpeg", "-y",
    "-f", "concat", "-safe", "0",
    "-i", str(clip_list),
    "-c", "copy",
    str(silent_video)
], capture_output=True, text=True)

if result.returncode != 0:
    print("  Concat copy failed — re-encoding...")
    inputs = []
    for cp in clip_paths:
        inputs += ["-i", str(cp)]
    n = len(clip_paths)
    result = subprocess.run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", f"concat=n={n}:v=1:a=0[v]",
        "-map", "[v]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast",
        str(silent_video)
    ], capture_output=True, text=True)

    if result.returncode != 0:
        print("ERROR concatenating:")
        print(result.stderr[-400:])
        exit(1)

print(f"  Silent video → {silent_video}")


# ── STEP 5: Generate SRT with remapped timestamps ────────────────────────────
# The assembled video timeline starts at 0 and is built from slide durations.
# Original transcript timestamps are relative to the original video.
# We remap by finding which slide each segment falls in and adjusting.

def srt_time(s):
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    ms = int((sec - int(sec)) * 1000)
    return f"{int(h):02d}:{int(m):02d}:{int(sec):02d},{ms:03d}"

srt_path_obj = None

if transcript:
    print("\n[5a] Remapping subtitle timestamps to assembled timeline...")

    # Build a mapping: original_time → assembled_time
    # For each slide: original [start, end] maps to assembled [assembled_start, assembled_end]
    assembled_offset = 0.0
    time_map = []  # list of (orig_start, orig_end, assembled_start, assembled_end)

    for (orig_start, orig_end, dur) in clip_durations:
        assembled_end = assembled_offset + dur
        time_map.append((orig_start, orig_end, assembled_offset, assembled_end))
        assembled_offset = assembled_end

    def remap_time(t):
        """Map original video time to assembled video time."""
        for orig_s, orig_e, asm_s, asm_e in time_map:
            if orig_s <= t <= orig_e:
                # Linear interpolation within the slide
                ratio = (t - orig_s) / max(orig_e - orig_s, 0.001)
                return asm_s + ratio * (asm_e - asm_s)
        # Outside any slide — clamp to last assembled time
        if t < time_map[0][0]:
            return 0.0
        return time_map[-1][3]

    print("\n[5b] Generating SRT...")
    count = 0
    with open(SRT_PATH, "w", encoding="utf-8") as f:
        for i, seg in enumerate(transcript):
            text = seg.get("translated", "").strip()
            if not text:
                continue
            new_start = remap_time(seg["start"])
            new_end   = remap_time(seg["end"])
            if new_end <= new_start:
                new_end = new_start + 2.0
            f.write(f"{count+1}\n{srt_time(new_start)} --> {srt_time(new_end)}\n{text}\n\n")
            count += 1

    srt_path_obj = Path(SRT_PATH)
    print(f"  SRT → {SRT_PATH} ({count} entries, timestamps remapped)")


# ── STEP 5c: Burn subtitles ──────────────────────────────────────────────────

subbed_video = silent_video

if srt_path_obj and srt_path_obj.exists():
    print("\n[5c] Burning subtitles...")
    subbed_video = Path(TEMP_DIR) / "subbed_video.mp4"

    srt_escaped = (
        str(srt_path_obj.resolve())
        .replace("\\", "/")
        .replace(":", "\\:")
    )

    result = subprocess.run([
        "ffmpeg", "-y",
        "-i", str(silent_video),
        "-vf", f"subtitles='{srt_escaped}':force_style='{SUBTITLE_STYLE}'",
        "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
        str(subbed_video)
    ], capture_output=True, text=True)

    if result.returncode != 0:
        print(f"  WARNING: subtitle burn failed — {result.stderr[-200:]}")
        subbed_video = silent_video
    else:
        print(f"  Subtitles burned")
else:
    print("\n[5c] No SRT — skipping")


# ── STEP 6: Mix audio ────────────────────────────────────────────────────────

print("\n[6/6] Mixing audio...")

if not Path(AUDIO_TRACK).exists():
    print(f"  WARNING: No audio — saving without")
    shutil.copy(str(subbed_video), OUTPUT_VIDEO)
else:
    result = subprocess.run([
        "ffmpeg", "-y",
        "-i", str(subbed_video),
        "-i", AUDIO_TRACK,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        OUTPUT_VIDEO
    ], capture_output=True, text=True)

    if result.returncode != 0:
        print("  ERROR mixing audio:")
        print(result.stderr[-400:])
        exit(1)

size_mb = Path(OUTPUT_VIDEO).stat().st_size / (1024*1024) if Path(OUTPUT_VIDEO).exists() else 0

print("\nCleaning up...")
shutil.rmtree(TEMP_DIR, ignore_errors=True)

print("\n" + "=" * 60)
print("ASSEMBLY COMPLETE")
print(f"  Output: {os.path.abspath(OUTPUT_VIDEO)}")
print(f"  Size:   {size_mb:.1f} MB")
print("=" * 60)