"""
paint_translated_text.py - v2

Fixed:
- Proper multiline text rendering with correct font size
- Font size based on original text line height, not box height
- Text drawn at original position, not centred into tiny boxes
- Better text color detection
"""

import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ── configuration ─────────────────────────────────────────────────────────────
FRAMES_DIR        = Path("output/slides")
OCR_JSON          = Path("output/slides/slides_ocr.json")
TRANSLATIONS_JSON = Path("output/slides/translations.json")
OUTPUT_DIR        = Path("output/slides/translated_frames")
MIN_CONF          = 40
INPAINT_PAD       = 6
INPAINT_RADIUS    = 15
FONT_PATH = os.environ.get("VIDLOC_FONT", "fonts/NotoSans-VariableFont_wdth,wght.ttf")
DEFAULT_FONT_SIZE = 28   # starting font size — will shrink if needed
MIN_FONT_SIZE     = 10
# ──────────────────────────────────────────────────────────────────────────────

def load_font(size):
    if FONT_PATH and os.path.exists(FONT_PATH):
        return ImageFont.truetype(FONT_PATH, size)
    for candidate in [
        "C:/Windows/Fonts/calibri.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
    ]:
        if os.path.exists(candidate):
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()

def sample_text_colour(img_bgr, x, y, w, h):
    H, W = img_bgr.shape[:2]
    pad = INPAINT_PAD * 3
    bx1 = max(x - pad, 0)
    by1 = max(y - pad, 0)
    bx2 = min(x + w + pad, W)
    by2 = min(y + h + pad, H)
    region = img_bgr[by1:by2, bx1:bx2]
    if region.size == 0:
        return (255, 255, 255)
    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
    bright = int((hsv[:,:,2] > 180).sum())
    dark = int((hsv[:,:,2] < 60).sum())
    return (255, 255, 255) if bright >= dark else (0, 0, 0)

def erase_region(img_bgr, x, y, w, h):
    H, W = img_bgr.shape[:2]
    px1 = max(x - INPAINT_PAD, 0)
    py1 = max(y - INPAINT_PAD, 0)
    px2 = min(x + w + INPAINT_PAD, W)
    py2 = min(y + h + INPAINT_PAD, H)
    mask = np.zeros((H, W), dtype=np.uint8)
    mask[py1:py2, px1:px2] = 255
    kernel = np.ones((3,3), np.uint8)
    mask = cv2.dilate(mask, kernel, iterations=2)
    return cv2.inpaint(img_bgr, mask, INPAINT_RADIUS, cv2.INPAINT_TELEA)

def draw_translated_text(draw, text, x, y, w, h, colour):
    """Draw multiline translated text at the original position."""
    if not text.strip():
        return

    lines = [l for l in text.split("\n") if l.strip()]
    if not lines:
        return

    n_lines = len(lines)
    # Estimate font size: fit n lines into the box height
    font_size = max(int((h / n_lines) * 0.80), MIN_FONT_SIZE)

    # Shrink font until the longest line fits in the box width
    while font_size >= MIN_FONT_SIZE:
        font = load_font(font_size)
        max_w = max(
            draw.textbbox((0,0), line, font=font)[2]
            for line in lines
        )
        if max_w <= w:
            break
        font_size -= 1

    font = load_font(font_size)
    line_h = font_size + 4
    outline = (0,0,0) if colour == (255,255,255) else (255,255,255)

    for i, line in enumerate(lines):
        lx = x
        ly = y + i * line_h
        # Draw outline
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx or dy:
                    draw.text((lx+dx, ly+dy), line, font=font, fill=outline)
        draw.text((lx, ly), line, font=font, fill=colour)

def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def build_translation_lookup(translations):
    lookup = {}
    for entry in translations:
        frame = entry.get("frame", "")
        word_map = {}
        for w in entry.get("words", []):
            orig = w.get("original", w.get("text", ""))
            trans = w.get("translated", w.get("translation", orig))
            word_map[orig] = trans
        lookup[frame] = word_map
    return lookup

def patch_frame(frame_path, ocr_words, translation_lookup, out_path):
    img_bgr = cv2.imread(str(frame_path))
    if img_bgr is None:
        print(f"  [skip] cannot read {frame_path}")
        return

    # Filter words to process
    words_to_paint = [
        w for w in ocr_words
        if float(w.get("conf", 0)) >= MIN_CONF
        and w.get("text", "").strip()
    ]

    if not words_to_paint:
        # Just copy original
        cv2.imwrite(str(out_path), img_bgr)
        return

    # PASS 1: erase all original text regions
    for word in words_to_paint:
        img_bgr = erase_region(img_bgr, word["x"], word["y"], word["w"], word["h"])

    # PASS 2: draw translated text
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(img_rgb)
    draw = ImageDraw.Draw(pil_img)

    for word in words_to_paint:
        orig_text = word.get("text", "").strip()
        trans_text = translation_lookup.get(orig_text, orig_text)
        if not trans_text or not trans_text.strip():
            continue

        x, y, w, h = word["x"], word["y"], word["w"], word["h"]
        colour = sample_text_colour(img_bgr, x, y, w, h)
        draw_translated_text(draw, trans_text, x, y, w, h, colour)

    result_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(out_path), result_bgr)
    print(f"  saved → {out_path.name}")

def main():
    OUTPUT_DIR.mkdir(exist_ok=True)

    if not OCR_JSON.exists():
        sys.exit(f"ERROR: {OCR_JSON} not found")
    if not TRANSLATIONS_JSON.exists():
        sys.exit(f"ERROR: {TRANSLATIONS_JSON} not found")

    ocr_data = load_json(OCR_JSON)
    trans_data = load_json(TRANSLATIONS_JSON)
    trans_lookup = build_translation_lookup(trans_data)

    for entry in ocr_data:
        frame_name = entry.get("frame", "")
        frame_path = FRAMES_DIR / frame_name
        if not frame_path.exists():
            print(f"[skip] {frame_name} — not found")
            continue

        frame_trans = trans_lookup.get(frame_name, {})
        out_path = OUTPUT_DIR / frame_path.name

        print(f"patching {frame_name}...")
        patch_frame(frame_path, entry.get("words", []), frame_trans, out_path)

    print(f"\nDone. Output in: {OUTPUT_DIR.resolve()}")

if __name__ == "__main__":
    main()