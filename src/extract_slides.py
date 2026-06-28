"""
src/extract_slides.py

Two-stage slide extractor:
Stage 1: Detect slide boundaries using frame difference
Stage 2: For each slide, sample multiple frames and pick the one
         with the most OCR-detectable text (the "fullest" version)

This avoids catching half-loaded slides where text is still fading in.

Output:
- output/slides/slide_NNN.png   — best frame per slide
- output/slides/timestamps.json — slide start/end times
"""

import cv2
import json
import os
import numpy as np
import pytesseract
from PIL import Image
from pathlib import Path

# --- CONFIG ---
VIDEO_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "input", "sample_video.mp4")
OUTPUT_DIR = "output/slides"
TIMESTAMPS_JSON = "output/slides/timestamps.json"
TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# Stage 1: frame difference thresholds
HARD_CUT_THRESHOLD = 8.0       # clear slide change
GRADUAL_THRESHOLD = 3.0        # slow fade/animation
LOOKBACK_SECONDS = 3.0         # for gradual detection
COOLDOWN_SECONDS = 1.5         # min gap between detected changes

# Skip intro/outro
SKIP_INTRO_SECONDS = 13.0
SKIP_OUTRO_SECONDS = 13.0

# Stage 2: how many frames to sample per slide to find the fullest one
SAMPLES_PER_SLIDE = 5

# OCR language for text detection scoring
OCR_LANG = "nld"
# --------------

pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
os.makedirs(OUTPUT_DIR, exist_ok=True)

def count_text_pixels(frame_bgr):
    """Quick proxy for 'how much text is on this frame' — used to pick the fullest frame."""
    img = Image.fromarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
    try:
        data = pytesseract.image_to_data(img, lang=OCR_LANG, output_type=pytesseract.Output.DICT)
        return sum(1 for i, t in enumerate(data["text"])
                   if t.strip() and int(data["conf"][i]) > 40)
    except:
        return 0

# ── STAGE 1: detect slide boundaries ──────────────────────────────────────────

print("Stage 1: detecting slide boundaries...")
cap = cv2.VideoCapture(VIDEO_PATH)
if not cap.isOpened() or cap.get(cv2.CAP_PROP_FPS) == 0:
    print(f"ERROR: Cannot open video. Looking for it at:")
    print(f"  {os.path.abspath(VIDEO_PATH)}")
    print(f"  Does that file exist? {os.path.exists(VIDEO_PATH)}")
    exit()
fps = cap.get(cv2.CAP_PROP_FPS)
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
duration = total_frames / fps
lookback_frames = int(LOOKBACK_SECONDS * fps)

print(f"Video: {fps:.0f}fps, {duration:.1f}s total")

frame_buffer = []
boundaries = [SKIP_INTRO_SECONDS]  # first slide starts after intro
last_change_time = -COOLDOWN_SECONDS
prev_gray = None
frame_idx = 0

while True:
    ret, frame = cap.read()
    if not ret:
        break
    frame_idx += 1
    t = frame_idx / fps

    if t < SKIP_INTRO_SECONDS:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        prev_gray = gray
        frame_buffer.append(gray.copy())
        continue
    if t > (duration - SKIP_OUTRO_SECONDS):
        break

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    frame_buffer.append(gray.copy())

    hard_diff = 0.0
    if prev_gray is not None:
        hard_diff = float(np.mean(np.abs(gray.astype(float) - prev_gray.astype(float))))

    gradual_diff = 0.0
    if len(frame_buffer) > lookback_frames:
        ref = frame_buffer[-lookback_frames]
        gradual_diff = float(np.mean(np.abs(gray.astype(float) - ref.astype(float))))

    is_change = (hard_diff >= HARD_CUT_THRESHOLD or gradual_diff >= GRADUAL_THRESHOLD)
    enough_gap = (t - last_change_time) >= COOLDOWN_SECONDS

    if is_change and enough_gap:
        boundaries.append(t)
        last_change_time = t
        frame_buffer = [gray.copy()] * lookback_frames

        # Stop after outro cut (very high diff)
        if hard_diff > 100:
            print("Outro detected — stopping.")
            break

    prev_gray = gray

cap.release()

# Add end boundary
boundaries.append(duration - SKIP_OUTRO_SECONDS)
print(f"Found {len(boundaries)-1} slides\n")

# ── STAGE 2: pick the fullest frame per slide ──────────────────────────────────

print("Stage 2: picking best frame per slide (most text)...")
cap = cv2.VideoCapture(VIDEO_PATH)
slides = []

for i in range(len(boundaries) - 1):
    start = boundaries[i]
    end = boundaries[i + 1]
    duration_s = end - start

    # Sample SAMPLES_PER_SLIDE frames across this slide's duration
    # Start sampling from 30% in to avoid fade-in frames
    sample_times = [start + duration_s * f for f in
                    [0.30, 0.45, 0.60, 0.75, 0.90]]

    best_frame = None
    best_score = -1

    for st in sample_times:
        cap.set(cv2.CAP_PROP_POS_MSEC, st * 1000)
        ret, frame = cap.read()
        if not ret:
            continue
        score = count_text_pixels(frame)
        if score > best_score:
            best_score = score
            best_frame = frame.copy()
            best_time = st

    if best_frame is None:
        print(f"  Slide {i+1}: could not read any frame, skipping")
        continue

    out_path = os.path.join(OUTPUT_DIR, f"slide_{i:03d}.png")
    cv2.imwrite(out_path, best_frame)

    slides.append({
        "slide_index": i,
        "start": round(start, 3),
        "end": round(end, 3),
        "best_frame_time": round(best_time, 3),
        "text_word_count": best_score,
        "path": out_path
    })

    print(f"  Slide {i+1:02d}: {start:.1f}s–{end:.1f}s → best at {best_time:.1f}s ({best_score} words)")

cap.release()

with open(TIMESTAMPS_JSON, "w", encoding="utf-8") as f:
    json.dump(slides, f, indent=2)

print(f"\nSaved {len(slides)} slides to {OUTPUT_DIR}/")
print(f"Timestamps saved to {TIMESTAMPS_JSON}")
print("\nNext: run src/ocr_blocks.py")