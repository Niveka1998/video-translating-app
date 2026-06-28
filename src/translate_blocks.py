"""
src/translate_blocks.py

Translates each text block from ocr_blocks.json into the target language.
Uses deep-translator (Google Translate, no API key needed).
Caches translations so repeated text is only sent once.

Output:
- output/slides/blocks_translated.json
"""

import json
import time
from deep_translator import GoogleTranslator

# --- CONFIG ---
INPUT_JSON = "output/slides/ocr_blocks.json"
OUTPUT_JSON = "output/slides/blocks_translated.json"

SOURCE_LANG = "nl"    # Dutch
TARGET_LANG = "de"    # Change to any target: "fr", "es", "ar", "zh-CN", etc.

DELAY = 0.3           # seconds between API calls to avoid rate limiting

# Technical glossary — fixes known mistranslations for this domain
GLOSSARY = {
    "laag": "Schicht",
    "Nikkel laag": "Nickelschicht",
    "Chroom laag": "Chromschicht",
    "Keramische laag": "Keramikschicht",
    "Metallische laag": "Metallische Schicht",
    "Toplaag": "Deckschicht",
    "deklagen": "Beschichtungen",
    "stang": "Kolbenstange",
    "Basis materiaal": "Grundmaterial",
}
# --------------

translator = GoogleTranslator(source=SOURCE_LANG, target=TARGET_LANG)
cache = {}

def apply_glossary(text):
    """Replace known terms before translating for accuracy."""
    import re
    for nl, trans in sorted(GLOSSARY.items(), key=lambda x: -len(x[0])):
        text = re.sub(re.escape(nl), trans, text, flags=re.IGNORECASE)
    return text

def translate(text):
    text = text.strip()
    if not text:
        return ""
    # Fix known OCR errors
    text = text.replace(" p (micron)", " µ (micron)")
    text = text.replace("Ie]", "").strip()

    if text in cache:
        return cache[text]

    try:
        glossed = apply_glossary(text)
        result = translator.translate(glossed)
        cache[text] = result
        time.sleep(DELAY)
        return result
    except Exception as e:
        print(f"  Translation failed: '{text[:40]}' — {e}")
        return text  # fall back to original

print(f"Loading OCR blocks...")
with open(INPUT_JSON, "r", encoding="utf-8") as f:
    data = json.load(f)

print(f"Translating {len(data)} slides from {SOURCE_LANG} → {TARGET_LANG}\n")

for slide in data:
    slide_idx = slide["slide_index"]
    blocks = slide.get("blocks", [])

    for block in blocks:
        original = block["text"]
        translated = translate(original)
        block["translated"] = translated

    preview_orig = blocks[0]["text"].replace("\n", " ")[:50] if blocks else ""
    preview_trans = blocks[0].get("translated", "").replace("\n", " ")[:50] if blocks else ""
    print(f"Slide {slide_idx:03d}: {preview_orig}")
    print(f"         → {preview_trans}\n")

with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"Saved to {OUTPUT_JSON}")
print(f"Cache: {len(cache)} unique translations")
print("Next: run src/replace_text.py")