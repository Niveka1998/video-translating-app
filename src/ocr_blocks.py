# """
# src/ocr_blocks.py
#
# Extracts text from slide frames as BLOCKS (grouped lines), not individual words.
# Block-level bounding boxes are much better for text replacement because:
# - One clean rectangle per heading/paragraph instead of dozens of tiny word boxes
# - Inpainting works better on larger regions
# - Less chance of gaps between words after erasure
#
# Output:
# - output/slides/ocr_blocks.json
# """
#
# import json
# import os
# import pytesseract
# import numpy as np
# from PIL import Image
# from pathlib import Path
#
# # --- CONFIG ---
# SLIDES_DIR = "output/slides"
# TIMESTAMPS_JSON = "output/slides/timestamps.json"
# OUTPUT_JSON = "output/slides/ocr_blocks.json"
# TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
# OCR_LANG = "nld"
# MIN_CONF = 40
#
# # Block grouping: words within this many pixels vertically = same line
# LINE_GAP = 15
# # Lines within this many pixels vertically = same block
# BLOCK_GAP = 40
#
# # Skip bottom 20% of frame (burned-in English captions)
# CAPTION_THRESHOLD = 0.80
#
# # Skip slides with no text (photo-only slides)
# MIN_WORDS_TO_INCLUDE = 2
# # --------------
#
# pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
#
# def group_words_into_blocks(words, img_h):
#     """
#     Group individual OCR words into text blocks.
#     Step 1: group into lines (words close vertically)
#     Step 2: group lines into blocks (lines close vertically)
#     Returns list of blocks, each with combined text and bounding box.
#     """
#     if not words:
#         return []
#
#     caption_y = img_h * CAPTION_THRESHOLD
#
#     # Filter low confidence, noise, and captions
#     noise = {"•", "*", "_", "€]", "Ie", "€", "]", "|"}
#     filtered = [
#         w for w in words
#         if int(w["conf"]) >= MIN_CONF
#         and w["text"].strip()
#         and w["text"].strip() not in noise
#         and len(w["text"].strip()) > 1
#         and w["top"] < caption_y
#     ]
#
#     if not filtered:
#         return []
#
#     # Sort by y position
#     filtered.sort(key=lambda w: w["top"])
#
#     # Step 1: group into lines
#     lines = []
#     current_line = [filtered[0]]
#     for word in filtered[1:]:
#         if abs(word["top"] - current_line[-1]["top"]) <= LINE_GAP:
#             current_line.append(word)
#         else:
#             lines.append(sorted(current_line, key=lambda w: w["left"]))
#             current_line = [word]
#     lines.append(sorted(current_line, key=lambda w: w["left"]))
#
#     # Step 2: group lines into blocks
#     blocks = []
#     current_block_lines = [lines[0]]
#     for line in lines[1:]:
#         prev_bottom = max(w["top"] + w["height"] for w in current_block_lines[-1])
#         curr_top = min(w["top"] for w in line)
#         if curr_top - prev_bottom <= BLOCK_GAP:
#             current_block_lines.append(line)
#         else:
#             blocks.append(current_block_lines)
#             current_block_lines = [line]
#     blocks.append(current_block_lines)
#
#     # Convert each block to a single bounding box + text
#     result = []
#     for block_lines in blocks:
#         all_words = [w for line in block_lines for w in line]
#         x1 = min(w["left"] for w in all_words)
#         y1 = min(w["top"] for w in all_words)
#         x2 = max(w["left"] + w["width"] for w in all_words)
#         y2 = max(w["top"] + w["height"] for w in all_words)
#
#         # Build text line by line
#         text_lines = []
#         for line in block_lines:
#             line_text = " ".join(w["text"].strip() for w in line)
#             text_lines.append(line_text)
#         full_text = "\n".join(text_lines)
#
#         result.append({
#             "text": full_text,
#             "x": x1,
#             "y": y1,
#             "w": x2 - x1,
#             "h": y2 - y1,
#             "lines": len(block_lines)
#         })
#
#     return result
#
# # Load timestamps
# with open(TIMESTAMPS_JSON, "r") as f:
#     slides = json.load(f)
#
# print(f"Processing {len(slides)} slides...\n")
# all_results = []
#
# for slide in slides:
#     path = slide["path"]
#     slide_idx = slide["slide_index"]
#
#     if not os.path.exists(path):
#         print(f"  Slide {slide_idx:03d}: file not found, skipping")
#         continue
#
#     img = Image.open(path).convert("RGB")
#     img_w, img_h = img.size
#
#     # Run OCR
#     data = pytesseract.image_to_data(
#         img, lang=OCR_LANG,
#         output_type=pytesseract.Output.DICT,
#         config="--psm 6"
#     )
#
#     # Build word list
#     words = []
#     for i in range(len(data["text"])):
#         if data["text"][i].strip():
#             words.append({
#                 "text": data["text"][i],
#                 "left": data["left"][i],
#                 "top": data["top"][i],
#                 "width": data["width"][i],
#                 "height": data["height"][i],
#                 "conf": data["conf"][i]
#             })
#
#     blocks = group_words_into_blocks(words, img_h)
#
#     # Skip slides with too little text
#     total_words = sum(len(b["text"].split()) for b in blocks)
#     if total_words < MIN_WORDS_TO_INCLUDE:
#         print(f"  Slide {slide_idx:03d}: {total_words} words — skipping (no meaningful text)")
#         continue
#
#     all_results.append({
#         "slide_index": slide_idx,
#         "path": path,
#         "start": slide["start"],
#         "end": slide["end"],
#         "blocks": blocks
#     })
#
#     # Print preview
#     preview = " | ".join(b["text"].replace("\n", " ")[:30] for b in blocks[:3])
#     print(f"  Slide {slide_idx:03d}: {len(blocks)} blocks — {preview}")
#
# with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
#     json.dump(all_results, f, ensure_ascii=False, indent=2)
#
# print(f"\nSaved OCR results for {len(all_results)} slides to {OUTPUT_JSON}")
# print("Next: run src/translate_blocks.py")


"""
src/ocr_blocks.py - v2

Improved block grouping:
- Stricter horizontal separation (left/right side text never merged)
- Captions filtered more aggressively
- Noise tokens filtered before grouping
- Blocks that span too wide (likely merged title+content) are split
"""

import json
import os
import pytesseract
import numpy as np
from PIL import Image
from pathlib import Path

# --- CONFIG ---
SLIDES_DIR = "output/slides"
TIMESTAMPS_JSON = "output/slides/timestamps.json"
OUTPUT_JSON = "output/slides/ocr_blocks.json"
TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
OCR_LANG = "nld"
MIN_CONF = 40

# Block grouping
LINE_GAP = 12        # words within this many px vertically = same line
BLOCK_GAP = 35       # lines within this many px vertically = same block
# Words more than this many px apart horizontally = different columns
COLUMN_SPLIT = 300

# Skip bottom 22% of frame (burned-in captions)
CAPTION_THRESHOLD = 0.78

MIN_WORDS_TO_INCLUDE = 2

NOISE_TOKENS = {
    "•", "*", "_", "€]", "Ie", "Ie]", "€", "]", "|",
    "I", "Il", "II", "mn", "EF", "GEN", "NS", "PZ",
    "AAA", "GAN", "EN", "Dr", "mm"
}
# --------------

pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH

def group_words_into_blocks(words, img_w, img_h):
    if not words:
        return []

    caption_y = img_h * CAPTION_THRESHOLD

    # Filter
    filtered = [
        w for w in words
        if int(w["conf"]) >= MIN_CONF
        and w["text"].strip()
        and w["text"].strip() not in NOISE_TOKENS
        and len(w["text"].strip()) > 1
        and w["top"] < caption_y
    ]
    if not filtered:
        return []

    # Sort by y then x
    filtered.sort(key=lambda w: (w["top"], w["left"]))

    # Step 1: group into lines
    lines = []
    current_line = [filtered[0]]
    for word in filtered[1:]:
        if abs(word["top"] - current_line[-1]["top"]) <= LINE_GAP:
            current_line.append(word)
        else:
            lines.append(sorted(current_line, key=lambda w: w["left"]))
            current_line = [word]
    lines.append(sorted(current_line, key=lambda w: w["left"]))

    # Step 2: split lines into columns based on horizontal gaps
    def split_line_into_columns(line):
        if len(line) <= 1:
            return [line]
        columns = [[line[0]]]
        for word in line[1:]:
            prev = columns[-1][-1]
            gap = word["left"] - (prev["left"] + prev["width"])
            if gap > COLUMN_SPLIT:
                columns.append([word])
            else:
                columns[-1].append(word)
        return columns

    # Flatten lines into column-aware segments
    segments = []  # list of (x_center, line_words)
    for line in lines:
        cols = split_line_into_columns(line)
        for col in cols:
            x_center = np.mean([w["left"] + w["width"]/2 for w in col])
            segments.append((x_center, col))

    # Step 3: group segments into blocks
    # Only group if vertically close AND horizontally in same column
    blocks = [[segments[0]]]
    for seg in segments[1:]:
        x_c, words_seg = seg
        prev_segs = blocks[-1]
        prev_x_c, prev_words = prev_segs[-1]
        prev_bottom = max(w["top"] + w["height"] for w in prev_words)
        curr_top = min(w["top"] for w in words_seg)
        vertical_close = (curr_top - prev_bottom) <= BLOCK_GAP
        horizontal_close = abs(x_c - prev_x_c) < COLUMN_SPLIT * 1.5
        if vertical_close and horizontal_close:
            blocks[-1].append(seg)
        else:
            blocks.append([seg])

    # Step 4: convert to output format
    result = []
    for block_segs in blocks:
        all_words = [w for _, seg_words in block_segs for w in seg_words]
        x1 = min(w["left"] for w in all_words)
        y1 = min(w["top"] for w in all_words)
        x2 = max(w["left"] + w["width"] for w in all_words)
        y2 = max(w["top"] + w["height"] for w in all_words)

        # Build text preserving line structure
        line_groups = {}
        for w in all_words:
            # Round y to nearest LINE_GAP to group into lines
            y_key = round(w["top"] / LINE_GAP) * LINE_GAP
            if y_key not in line_groups:
                line_groups[y_key] = []
            line_groups[y_key].append(w)

        text_lines = []
        for y_key in sorted(line_groups.keys()):
            line_words = sorted(line_groups[y_key], key=lambda w: w["left"])
            text_lines.append(" ".join(w["text"].strip() for w in line_words))

        full_text = "\n".join(text_lines)

        result.append({
            "text": full_text,
            "x": x1,
            "y": y1,
            "w": x2 - x1,
            "h": y2 - y1,
            "lines": len(text_lines)
        })

    return result

with open(TIMESTAMPS_JSON, "r") as f:
    slides = json.load(f)

print(f"Processing {len(slides)} slides...\n")
all_results = []

for slide in slides:
    path = slide["path"]
    slide_idx = slide["slide_index"]

    if not os.path.exists(path):
        print(f"  Slide {slide_idx:03d}: file not found, skipping")
        continue

    img = Image.open(path).convert("RGB")
    img_w, img_h = img.size

    data = pytesseract.image_to_data(
        img, lang=OCR_LANG,
        output_type=pytesseract.Output.DICT,
        config="--psm 6"
    )

    words = []
    for i in range(len(data["text"])):
        if data["text"][i].strip():
            words.append({
                "text": data["text"][i],
                "left": data["left"][i],
                "top": data["top"][i],
                "width": data["width"][i],
                "height": data["height"][i],
                "conf": data["conf"][i]
            })

    blocks = group_words_into_blocks(words, img_w, img_h)

    total_words = sum(len(b["text"].split()) for b in blocks)
    if total_words < MIN_WORDS_TO_INCLUDE:
        print(f"  Slide {slide_idx:03d}: {total_words} words — skipping")
        continue

    all_results.append({
        "slide_index": slide_idx,
        "path": path,
        "start": slide["start"],
        "end": slide["end"],
        "blocks": blocks
    })

    preview = " | ".join(
        f"[{b['x']},{b['y']}] {b['text'].replace(chr(10),' ')[:25]}"
        for b in blocks[:4]
    )
    print(f"  Slide {slide_idx:03d}: {len(blocks)} blocks — {preview}")

with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(all_results, f, ensure_ascii=False, indent=2)

print(f"\nSaved {len(all_results)} slides to {OUTPUT_JSON}")
print("Next: run src/translate_blocks.py")