"""
assemble.py

Final assembly: combines redrawn slides + generated audio into a translated video.

Takes:
  - Original video (for timing reference)
  - output/slides/translated_frames/  — redrawn slide PNGs
  - output/slides/timestamps.json     — slide start/end times
  - output/audio/tts_merged.mp3       — translated audio track

Output:
  output/final/translated_video.mp4
"""

import json
import os
import subprocess
import shutil
import cv2
from pathlib import Path

# --- CONFIG ---
ORIGINAL_VIDEO    = "input/sample_video.mp4"
TIMESTAMPS_JSON   = "output/slides/timestamps.json"
TRANSLATED_FRAMES = "output/slides/translated_frames"
AUDIO_TRACK       = "output/audio/tts_merged.mp3"
OUTPUT_DIR        = "output/final"
OUTPUT_VIDEO      = f"{OUTPUT_DIR}/translated_video.mp4"
TEMP_DIR          = "output/final/temp"
# --------------

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(TEMP_DIR, exist_ok=True)

print("=" * 60)
print("ASSEMBLING FINAL VIDEO")
print("=" * 60)

# Load timestamps
try:
    with open(TIMESTAMPS_JSON, "r") as f:
        slides = json.load(f)
    print(f"✅ Loaded {len(slides)} slide segments\n")
except FileNotFoundError:
    print(f"❌ Timestamps file not found: {TIMESTAMPS_JSON}")
    print("   Using default 3-second per slide")
    # Create default timestamps from available slides
    slide_files = sorted([f for f in os.listdir(TRANSLATED_FRAMES) if f.endswith('.png')])
    slides = []
    for i, f in enumerate(slide_files):
        slides.append({
            "slide_index": i,
            "start": i * 3.0,
            "end": (i + 1) * 3.0,
            "path": os.path.join(TRANSLATED_FRAMES, f)
        })
    print(f"   Generated {len(slides)} default slides\n")

# ── STEP 1: Get original video dimensions ────────────────────────────────────

try:
    result = subprocess.run([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate",
        "-of", "csv=p=0",
        ORIGINAL_VIDEO
    ], capture_output=True, text=True, timeout=10)

    if result.returncode != 0 or not result.stdout.strip():
        print("⚠️  ffprobe failed, using default 1280x720 25fps")
        width, height, fps = 1280, 720, 25
    else:
        parts = result.stdout.strip().split(",")
        width = int(parts[0])
        height = int(parts[1])
        # fps can be fraction like "25/1"
        fps_parts = parts[2].split("/")
        fps = int(fps_parts[0]) / int(fps_parts[1]) if len(fps_parts) == 2 else float(fps_parts[0])
        print(f"✅ Video dimensions: {width}x{height} @ {fps:.2f}fps\n")
except Exception as e:
    print(f"⚠️  Error getting video info: {e}")
    print("   Using default 1280x720 25fps")
    width, height, fps = 1280, 720, 25

# ── STEP 2: Create a video clip per slide ────────────────────────────────────

clip_list_path = os.path.join(TEMP_DIR, "clips.txt")
clip_paths = []

# Check if translated frames exist
if not os.path.exists(TRANSLATED_FRAMES):
    print(f"❌ Translated frames directory not found: {TRANSLATED_FRAMES}")
    exit(1)

available_frames = set(os.listdir(TRANSLATED_FRAMES))
print(f"📸 Found {len(available_frames)} frames in {TRANSLATED_FRAMES}")

for slide in slides:
    idx = slide.get("slide_index", 0)
    start = slide.get("start", idx * 3.0)
    end = slide.get("end", (idx + 1) * 3.0)
    duration = round(end - start, 3)

    # Ensure minimum duration
    if duration < 0.5:
        duration = 0.5
        print(f"  ⚠️  Slide {idx:03d}: duration too short, using 0.5s")

    # Find the redrawn frame
    frame_name = None
    possible_names = [
        f"slide_{idx:03d}.png",
        f"slide_{idx:04d}.png",
        f"slide_{idx}_redrawn.png",
        f"slide_{idx:03d}_redrawn.png",
        f"slide_{idx:04d}_redrawn.png"
    ]

    for name in possible_names:
        if name in available_frames:
            frame_name = name
            break

    # If not found, try to find any frame with this index
    if not frame_name:
        for f in available_frames:
            if f"slide_{idx}" in f or f"slide_{idx:02d}" in f or f"slide_{idx:03d}" in f:
                if f.endswith('.png'):
                    frame_name = f
                    break

    if not frame_name:
        print(f"  ⚠️  Slide {idx:03d}: no frame found, skipping")
        continue

    frame_path = os.path.join(TRANSLATED_FRAMES, frame_name)

    # Verify the frame exists
    if not os.path.exists(frame_path):
        print(f"  ❌ Slide {idx:03d}: frame not found at {frame_path}")
        continue

    print(f"  Slide {idx:03d}: {duration:.2f}s → {frame_name}")

    clip_path = os.path.join(TEMP_DIR, f"clip_{idx:03d}.mp4")

    # Create a video clip from static image - using simpler approach
    try:
        # First, try the simple approach
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1",
            "-i", frame_path,
            "-t", str(duration),
            "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black",
            "-r", str(fps),
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-preset", "fast",
            clip_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

        if result.returncode != 0 or not os.path.exists(clip_path) or os.path.getsize(clip_path) == 0:
            print(f"  ⚠️  FFmpeg failed for slide {idx}, trying alternative...")
            # Alternative: use image2pipe
            cmd2 = [
                "ffmpeg", "-y",
                "-framerate", str(fps),
                "-loop", "1",
                "-i", frame_path,
                "-t", str(duration),
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-preset", "fast",
                clip_path
            ]
            result = subprocess.run(cmd2, capture_output=True, text=True, timeout=30)

            if result.returncode != 0:
                print(f"  ❌ Error creating clip for slide {idx}")
                continue

        if os.path.exists(clip_path) and os.path.getsize(clip_path) > 0:
            clip_paths.append(clip_path)
        else:
            print(f"  ❌ Clip file empty or missing for slide {idx}")

    except subprocess.TimeoutExpired:
        print(f"  ⏱️  Timeout creating clip for slide {idx}")
        continue
    except Exception as e:
        print(f"  ❌ Unexpected error for slide {idx}: {e}")
        continue

if not clip_paths:
    print("❌ No clips generated. Check that translated_frames exist.")
    print("   Available frames:", available_frames)
    print("   Slides:", [s.get("slide_index") for s in slides])
    exit(1)

print(f"\n✅ Created {len(clip_paths)} clips")

# ── STEP 3: Concatenate all clips ────────────────────────────────────────────

print("\nConcatenating clips...")

with open(clip_list_path, "w") as f:
    for clip_path in clip_paths:
        # Use Windows path format
        abs_path = os.path.abspath(clip_path).replace("\\", "/")
        f.write(f"file '{abs_path}'\n")

silent_video = os.path.join(TEMP_DIR, "silent_video.mp4")

# Try concat demuxer first
cmd = [
    "ffmpeg", "-y",
    "-f", "concat",
    "-safe", "0",
    "-i", clip_list_path,
    "-c", "copy",
    silent_video
]
result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)

if result.returncode != 0 or not os.path.exists(silent_video) or os.path.getsize(silent_video) == 0:
    print("⚠️  Concat demuxer failed, trying concat filter...")
    # Try concat filter instead
    filter_inputs = []
    for i, clip_path in enumerate(clip_paths):
        filter_inputs.extend(["-i", clip_path])

    filter_str = f"concat=n={len(clip_paths)}:v=1:a=0"
    cmd2 = [
        "ffmpeg", "-y"
    ] + filter_inputs + [
        "-filter_complex", filter_str,
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        silent_video
    ]
    result = subprocess.run(cmd2, capture_output=True, text=True, timeout=120)

    if result.returncode != 0:
        print("❌ Error concatenating clips:")
        print(result.stderr[-500:] if result.stderr else "Unknown error")
        exit(1)

if not os.path.exists(silent_video) or os.path.getsize(silent_video) == 0:
    print("❌ Silent video creation failed")
    exit(1)

print(f"✅ Silent video created → {silent_video}")

# ── STEP 4: Mix in translated audio ─────────────────────────────────────────

print("\nMixing in translated audio...")

if not Path(AUDIO_TRACK).exists():
    print(f"⚠️  Audio track not found at {AUDIO_TRACK}")
    print("   Using silent video only...")
    # Verify silent video has video stream
    result = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_type", "-of", "csv=p=0",
        silent_video
    ], capture_output=True, text=True)

    if "video" in result.stdout:
        shutil.copy(silent_video, OUTPUT_VIDEO)
        print(f"✅ Video copied to {OUTPUT_VIDEO}")
    else:
        print("❌ Silent video has no video stream")
        exit(1)
else:
    # Verify audio file exists and is valid
    result = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_type", "-of", "csv=p=0",
        AUDIO_TRACK
    ], capture_output=True, text=True)

    if "audio" not in result.stdout:
        print(f"⚠️  Audio file {AUDIO_TRACK} doesn't seem valid")
        print("   Proceeding without audio...")
        shutil.copy(silent_video, OUTPUT_VIDEO)
    else:
        # Verify silent video has video stream
        result = subprocess.run([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=codec_type", "-of", "csv=p=0",
            silent_video
        ], capture_output=True, text=True)

        if "video" not in result.stdout:
            print("❌ Silent video has no video stream")
            exit(1)

        cmd = [
            "ffmpeg", "-y",
            "-i", silent_video,
            "-i", AUDIO_TRACK,
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            OUTPUT_VIDEO
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

        if result.returncode != 0:
            print("⚠️  Error mixing audio, trying alternative...")
            # Alternative: re-encode both
            cmd2 = [
                "ffmpeg", "-y",
                "-i", silent_video,
                "-i", AUDIO_TRACK,
                "-c:v", "libx264",
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
                OUTPUT_VIDEO
            ]
            result = subprocess.run(cmd2, capture_output=True, text=True, timeout=120)

            if result.returncode != 0:
                print("❌ Error mixing audio:")
                print(result.stderr[-500:] if result.stderr else "Unknown error")
                # Fallback: copy video only
                print("   Falling back to video only...")
                shutil.copy(silent_video, OUTPUT_VIDEO)

# ── STEP 5: Verify output ───────────────────────────────────────────────────

if os.path.exists(OUTPUT_VIDEO) and os.path.getsize(OUTPUT_VIDEO) > 0:
    print(f"\n✅ Final video saved → {OUTPUT_VIDEO}")
    print(f"   Size: {os.path.getsize(OUTPUT_VIDEO) / (1024*1024):.2f} MB")
else:
    print(f"\n❌ Failed to create output video at {OUTPUT_VIDEO}")

# ── STEP 6: Cleanup temp files ───────────────────────────────────────────────

print("\nCleaning up temp files...")
try:
    shutil.rmtree(TEMP_DIR, ignore_errors=True)
except:
    pass

print("\n" + "=" * 60)
print("ASSEMBLY COMPLETE")
if os.path.exists(OUTPUT_VIDEO):
    print(f"  Output: {os.path.abspath(OUTPUT_VIDEO)}")
else:
    print("  ❌ Output file not created")
print("=" * 60)