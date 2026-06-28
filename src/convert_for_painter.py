"""
src/convert_for_painter.py

Converts blocks_translated.json to the format expected by
paint_translated_text.py (the engineer's inpainting script).

The painter expects:
- slides_ocr.json: list of {frame, words:[{text,x,y,w,h,conf}]}
- translations.json: same structure but with translated text

We use our block-level data which gives much cleaner bounding boxes
than word-level OCR.

Output:
- output/slides/slides_ocr.json       (for painter's OCR input)
- output/slides/translations.json     (for painter's translation input)
"""

import json
import os

INPUT_JSON = "output/slides/blocks_translated.json"
OCR_OUTPUT = "output/slides/slides_ocr.json"
TRANS_OUTPUT = "output/slides/translations.json"

with open(INPUT_JSON, "r", encoding="utf-8") as f:
    data = json.load(f)

ocr_result = []
trans_result = []

for slide in data:
    frame_name = os.path.basename(slide["path"])
    blocks = slide.get("blocks", [])

    ocr_words = []
    trans_words = []

    for block in blocks:
        # Each block becomes one "word" entry with block-level bounding box
        ocr_words.append({
            "text": block["text"],
            "x": block["x"],
            "y": block["y"],
            "w": block["w"],
            "h": block["h"],
            "conf": 90  # we trust our OCR results
        })
        trans_words.append({
            "text": block["text"],
            "original": block["text"],
            "translated": block.get("translated", block["text"]),
            "x": block["x"],
            "y": block["y"],
            "w": block["w"],
            "h": block["h"],
            "conf": 90
        })

    ocr_result.append({
        "frame": frame_name,
        "words": ocr_words
    })
    trans_result.append({
        "frame": frame_name,
        "words": trans_words
    })

with open(OCR_OUTPUT, "w", encoding="utf-8") as f:
    json.dump(ocr_result, f, ensure_ascii=False, indent=2)

with open(TRANS_OUTPUT, "w", encoding="utf-8") as f:
    json.dump(trans_result, f, ensure_ascii=False, indent=2)

print(f"Saved {len(ocr_result)} slides to:")
print(f"  {OCR_OUTPUT}")
print(f"  {TRANS_OUTPUT}")
print("\nNext steps:")
print("1. Copy output/slides/slides_ocr.json → same folder as paint_translated_text.py")
print("2. Copy output/slides/translations.json → same folder as paint_translated_text.py")
print("3. Copy output/slides/slide_*.png → same folder as paint_translated_text.py")
print("4. Run paint_translated_text.py")