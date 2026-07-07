# """
# src/translate_blocks.py
#
# Translates each text block from ocr_blocks.json into the target language.
# Uses deep-translator (Google Translate, no API key needed).
# Caches translations so repeated text is only sent once.
#
# Output:
# - output/slides/blocks_translated.json
# """
#
# import json
# import time
# from deep_translator import GoogleTranslator
#
# # --- CONFIG ---
# INPUT_JSON = "output/slides/ocr_blocks.json"
# OUTPUT_JSON = "output/slides/blocks_translated.json"
#
# SOURCE_LANG = "nl"    # Dutch
# TARGET_LANG = "ja"    # Change to any target: "fr", "es", "ar", "zh-CN", etc.
#
# DELAY = 0.3           # seconds between API calls to avoid rate limiting
#
# # Technical glossary — fixes known mistranslations for this domain
# GLOSSARY = {
#     "laag": "Schicht",
#     "Nikkel laag": "Nickelschicht",
#     "Chroom laag": "Chromschicht",
#     "Keramische laag": "Keramikschicht",
#     "Metallische laag": "Metallische Schicht",
#     "Toplaag": "Deckschicht",
#     "deklagen": "Beschichtungen",
#     "stang": "Kolbenstange",
#     "Basis materiaal": "Grundmaterial",
# }
# # --------------
#
# translator = GoogleTranslator(source=SOURCE_LANG, target=TARGET_LANG)
# cache = {}
#
# def apply_glossary(text):
#     """Replace known terms before translating for accuracy."""
#     import re
#     for nl, trans in sorted(GLOSSARY.items(), key=lambda x: -len(x[0])):
#         text = re.sub(re.escape(nl), trans, text, flags=re.IGNORECASE)
#     return text
#
# def translate(text):
#     text = text.strip()
#     if not text:
#         return ""
#     # Fix known OCR errors
#     text = text.replace(" p (micron)", " µ (micron)")
#     text = text.replace("Ie]", "").strip()
#
#     if text in cache:
#         return cache[text]
#
#     try:
#         glossed = apply_glossary(text)
#         result = translator.translate(glossed)
#         cache[text] = result
#         time.sleep(DELAY)
#         return result
#     except Exception as e:
#         print(f"  Translation failed: '{text[:40]}' — {e}")
#         return text  # fall back to original
#
# print(f"Loading OCR blocks...")
# with open(INPUT_JSON, "r", encoding="utf-8") as f:
#     data = json.load(f)
#
# print(f"Translating {len(data)} slides from {SOURCE_LANG} → {TARGET_LANG}\n")
#
# for slide in data:
#     slide_idx = slide["slide_index"]
#     blocks = slide.get("blocks", [])
#
#     for block in blocks:
#         original = block["text"]
#         translated = translate(original)
#         block["translated"] = translated
#
#     preview_orig = blocks[0]["text"].replace("\n", " ")[:50] if blocks else ""
#     preview_trans = blocks[0].get("translated", "").replace("\n", " ")[:50] if blocks else ""
#     print(f"Slide {slide_idx:03d}: {preview_orig}")
#     print(f"         → {preview_trans}\n")
#
# with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
#     json.dump(data, f, ensure_ascii=False, indent=2)
#
# print(f"Saved to {OUTPUT_JSON}")
# print(f"Cache: {len(cache)} unique translations")
# print("Next: run src/replace_text.py")

"""
src/translate_blocks.py

Translates each text block from ocr_blocks.json into the target language.
Uses deep-translator (Google Translate, no API key needed).
Caches translations so repeated text is only sent once.

Supports: English, Spanish, Japanese, Dutch, Sinhala, German

Output:
- output/slides/blocks_translated.json
"""

import json
import time
import re
from deep_translator import GoogleTranslator

# --- CONFIG ---
INPUT_JSON = "output/slides/ocr_blocks.json"
OUTPUT_JSON = "output/slides/blocks_translated.json"

SOURCE_LANG = "nl"  # Dutch (source language of the video)

# TARGET_LANG is read from environment (set by app.py) or falls back to default
import os

TARGET_LANG = os.environ.get("VIDLOC_TARGET_LANG", "en")

DELAY = 0.3  # seconds between API calls to avoid rate limiting

# --- LANGUAGE-SPECIFIC GLOSSARIES ---
# Each glossary fixes known mistranslations for the target language

GLOSSARIES = {
    # German (de)
    "de": {
        "laag": "Schicht",
        "Nikkel laag": "Nickelschicht",
        "Chroom laag": "Chromschicht",
        "Keramische laag": "Keramikschicht",
        "Metallische laag": "metallische Schicht",
        "Toplaag": "Deckschicht",
        "deklagen": "Beschichtungen",
        "stang": "Kolbenstange",
        "Basis materiaal": "Grundmaterial",
        "harde laag": "harte Schicht",
        "zachte laag": "weiche Schicht",
        "slijtvaste laag": "verschleißfeste Schicht",
        "poreus vrij": "porenfrei",
        "Nagenoeg poreus vrij": "nahezu porenfrei",
        "nabehandeling slijpen": "Nachbearbeitung (Schleifen)",
        "Chemische methode": "chemische Methode",
        "Plasma spuiten": "Plasmaspritzen",
        "HVOF spuiten": "HVOF-Spritzen",
        "Poederinjector": "Pulverinjektor",
        "Poedertoevoer": "Pulverversorgung",
        "Waterkoeling": "Wasserkühlung",
        "Verbrandingskamer": "Brennkammer",
        "Inslag deeltjes": "Aufprallpartikel",
        "smelten versnellen": "Schmelzen beschleunigen",
        "plasma gas": "Plasmagas",
        "Beschermgas": "Schutzgas",
        "Substraat": "Substrat",
        "Zuurstof": "Sauerstoff",
        "cladding of oplassen": "Verkleidung oder Auftragschweißen",
        "Laser Assen": "Laserachsen",
        "Roestvaste materialen": "Edelstahlmaterialien",
    },

    # Spanish (es)
    "es": {
        "laag": "capa",
        "Nikkel laag": "capa de níquel",
        "Chroom laag": "capa de cromo",
        "Keramische laag": "capa cerámica",
        "Metallische laag": "capa metálica",
        "Toplaag": "capa superior",
        "deklagen": "revestimientos",
        "stang": "vástago del pistón",
        "Basis materiaal": "material base",
        "harde laag": "capa dura",
        "zachte laag": "capa blanda",
        "slijtvaste laag": "capa resistente al desgaste",
        "poreus vrij": "libre de poros",
        "Nagenoeg poreus vrij": "casi libre de poros",
        "nabehandeling slijpen": "rectificado posterior",
        "Chemische methode": "método químico",
        "Plasma spuiten": "pulverización por plasma",
        "HVOF spuiten": "pulverización HVOF",
        "Poederinjector": "inyector de polvo",
        "Poedertoevoer": "alimentación de polvo",
        "Waterkoeling": "enfriamiento por agua",
        "Verbrandingskamer": "cámara de combustión",
        "Inslag deeltjes": "partículas de impacto",
        "smelten versnellen": "acelerar la fusión",
        "plasma gas": "gas de plasma",
        "Beschermgas": "gas de protección",
        "Substraat": "sustrato",
        "Zuurstof": "oxígeno",
        "cladding of oplassen": "revestimiento o soldadura",
        "Laser Assen": "ejes láser",
        "Roestvaste materialen": "materiales inoxidables",
    },

    # Japanese (ja)
    "ja": {
        "laag": "層",
        "Nikkel laag": "ニッケル層",
        "Chroom laag": "クロム層",
        "Keramische laag": "セラミック層",
        "Metallische laag": "金属層",
        "Toplaag": "最上層",
        "deklagen": "コーティング",
        "stang": "ピストンロッド",
        "Basis materiaal": "基材",
        "harde laag": "硬質層",
        "zachte laag": "軟質層",
        "slijtvaste laag": "耐摩耗層",
        "poreus vrij": "無孔質",
        "Nagenoeg poreus vrij": "ほぼ無孔質",
        "nabehandeling slijpen": "後処理（研磨）",
        "Chemische methode": "化学的方法",
        "Plasma spuiten": "プラズマ溶射",
        "HVOF spuiten": "HVOF溶射",
        "Poederinjector": "粉末インジェクター",
        "Poedertoevoer": "粉末供給",
        "Waterkoeling": "水冷",
        "Verbrandingskamer": "燃焼室",
        "Inslag deeltjes": "衝突粒子",
        "smelten versnellen": "溶融加速",
        "plasma gas": "プラズマガス",
        "Beschermgas": "保護ガス",
        "Substraat": "基板",
        "Zuurstof": "酸素",
        "cladding of oplassen": "クラッディングまたは溶接",
        "Laser Assen": "レーザー軸",
        "Roestvaste materialen": "ステンレス材料",
    },

    # English (en)
    "en": {
        "laag": "layer",
        "Nikkel laag": "nickel layer",
        "Chroom laag": "chromium layer",
        "Keramische laag": "ceramic layer",
        "Metallische laag": "metallic layer",
        "Toplaag": "top layer",
        "deklagen": "coatings",
        "stang": "piston rod",
        "Basis materiaal": "base material",
        "harde laag": "hard layer",
        "zachte laag": "soft layer",
        "slijtvaste laag": "wear-resistant layer",
        "poreus vrij": "porosity-free",
        "Nagenoeg poreus vrij": "nearly porosity-free",
        "nabehandeling slijpen": "post-treatment (grinding)",
        "Chemische methode": "chemical method",
        "Plasma spuiten": "plasma spraying",
        "HVOF spuiten": "HVOF spraying",
        "Poederinjector": "powder injector",
        "Poedertoevoer": "powder feed",
        "Waterkoeling": "water cooling",
        "Verbrandingskamer": "combustion chamber",
        "Inslag deeltjes": "impact particles",
        "smelten versnellen": "accelerate melting",
        "plasma gas": "plasma gas",
        "Beschermgas": "shielding gas",
        "Substraat": "substrate",
        "Zuurstof": "oxygen",
        "cladding of oplassen": "cladding or welding",
        "Laser Assen": "laser axes",
        "Roestvaste materialen": "stainless steel materials",
    },

    # Sinhala (si)
    "si": {
        "laag": "තට්ටුව",
        "Nikkel laag": "නිකල් තට්ටුව",
        "Chroom laag": "ක්‍රෝමියම් තට්ටුව",
        "Keramische laag": "සෙරමික් තට්ටුව",
        "Metallische laag": "ලෝහමය තට්ටුව",
        "Toplaag": "ඉහළම තට්ටුව",
        "deklagen": "ආලේපන",
        "stang": "පිස්ටන් සැරයටිය",
        "Basis materiaal": "මූලික ද්‍රව්‍ය",
        "harde laag": "දැඩි තට්ටුව",
        "zachte laag": "මෘදු තට්ටුව",
        "slijtvaste laag": "ඇඳුම්-ප්‍රතිරෝධී තට්ටුව",
        "poreus vrij": "සිදුරු රහිත",
        "Nagenoeg poreus vrij": "බොහෝ දුරට සිදුරු රහිත",
        "nabehandeling slijpen": "පසු-සැකසුම (ඇඹරීම)",
        "Chemische methode": "රසායනික ක්‍රමය",
        "Plasma spuiten": "ප්ලාස්මා ඉසීම",
        "HVOF spuiten": "HVOF ඉසීම",
        "Poederinjector": "කුඩු එන්නත් කරන්නා",
        "Poedertoevoer": "කුඩු සැපයුම",
        "Waterkoeling": "ජල සිසිලනය",
        "Verbrandingskamer": "දහන කුටිය",
        "Inslag deeltjes": "ගැටීමේ අංශු",
        "smelten versnellen": "ද්‍රවීකරණය වේගවත් කිරීම",
        "plasma gas": "ප්ලාස්මා වායුව",
        "Beschermgas": "ආරක්ෂිත වායුව",
        "Substraat": "උපස්ථරය",
        "Zuurstof": "ඔක්සිජන්",
        "cladding of oplassen": "ආවරණ හෝ වෑල්ඩින්",
        "Laser Assen": "ලේසර් අක්ෂ",
        "Roestvaste materialen": "මල නොබැඳෙන වානේ ද්‍රව්‍ය",
    },

    # Dutch (nl) - source language, just fix OCR errors
    "nl": {
        "Ie]": "",
        " p (micron)": " µ (micron)",
        "_": "",
    }
}

# --- FALLBACK GLOSSARY (used if language not in GLOSSARIES) ---
FALLBACK_GLOSSARY = {
    "laag": "layer",
    "stang": "rod",
    "deklagen": "coatings",
}


def get_glossary(target_lang):
    """Get the glossary for the target language."""
    glossary = GLOSSARIES.get(target_lang, {})

    # Always include common technical terms as fallback
    if target_lang not in GLOSSARIES:
        glossary.update(FALLBACK_GLOSSARY)

    return glossary


def apply_glossary(text, glossary):
    """Replace known terms before translating for accuracy."""
    if not glossary:
        return text

    # Sort by length (longest first) to avoid partial matches
    for term, translation in sorted(glossary.items(), key=lambda x: -len(x[0])):
        # Use word boundaries for better matching
        pattern = r'\b' + re.escape(term) + r'\b'
        text = re.sub(pattern, translation, text, flags=re.IGNORECASE)

    return text


def translate_text(text, translator, glossary, cache):
    """Translate a single text block with caching and glossary support."""
    text = text.strip()
    if not text:
        return ""

    # Fix known OCR errors (language-independent)
    text = text.replace(" p (micron)", " µm")
    text = text.replace("Ie]", "").strip()
    text = text.replace("*_", "").strip()

    if text in cache:
        return cache[text]

    try:
        # Apply glossary before translation
        glossed = apply_glossary(text, glossary)

        # Translate
        result = translator.translate(glossed)

        # Cache the result
        cache[text] = result
        time.sleep(DELAY)
        return result
    except Exception as e:
        print(f"  Translation failed: '{text[:40]}' — {e}")
        return text  # fall back to original


def main():
    """Main translation function."""
    print("=" * 60)
    print(f"🌍 TRANSLATION PIPELINE")
    print(f"   Source: {SOURCE_LANG.upper()}")
    print(f"   Target: {TARGET_LANG.upper()}")
    print("=" * 60)

    # Load OCR data
    print(f"\nLoading OCR blocks from {INPUT_JSON}...")
    with open(INPUT_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"Found {len(data)} slides\n")

    # Setup translator and glossary
    translator = GoogleTranslator(source=SOURCE_LANG, target=TARGET_LANG)
    glossary = get_glossary(TARGET_LANG)
    cache = {}

    print(f"📚 Glossary loaded: {len(glossary)} terms")
    if glossary:
        print("   Sample terms:")
        for i, (term, trans) in enumerate(list(glossary.items())[:5]):
            print(f"     {term} → {trans}")
        if len(glossary) > 5:
            print(f"     ... and {len(glossary) - 5} more")
    print()

    # Translate each slide
    total_blocks = 0
    translated_blocks = 0

    for slide in data:
        slide_idx = slide["slide_index"]
        blocks = slide.get("blocks", [])
        total_blocks += len(blocks)

        for block in blocks:
            original = block["text"]
            translated = translate_text(original, translator, glossary, cache)
            block["translated"] = translated
            if translated != original:
                translated_blocks += 1

        # Preview first block
        if blocks:
            preview_orig = blocks[0]["text"].replace("\n", " ")[:50]
            preview_trans = blocks[0].get("translated", "").replace("\n", " ")[:50]
            print(f"Slide {slide_idx:03d}: {preview_orig}")
            print(f"         → {preview_trans}\n")

    # Save results
    print(f"\n💾 Saving to {OUTPUT_JSON}...")
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    # Summary
    print("\n" + "=" * 60)
    print("📊 TRANSLATION SUMMARY")
    print("=" * 60)
    print(f"Slides processed:  {len(data)}")
    print(f"Blocks processed:  {total_blocks}")
    print(f"Blocks translated: {translated_blocks}")
    print(f"Cache size:        {len(cache)} unique phrases")
    print(f"Target language:   {TARGET_LANG.upper()}")
    print(f"Glossary terms:    {len(glossary)}")
    print("=" * 60)
    print(f"\n✅ Saved to {OUTPUT_JSON}")
    print("Next: run src/convert_for_painter.py")


if __name__ == "__main__":
    main()