# """
# generate_audio.py
#
# Self-contained audio pipeline for slide-text-replacer.
#
# Steps:
#   1. Extract audio from input video (ffmpeg)
#   2. Transcribe with Faster Whisper
#   3. Translate transcript segments (Google Translate via deep-translator)
#   4. Generate TTS per segment (edge-tts)
#   5. Merge into a single timed audio track (ffmpeg)
#
# Install dependencies:
#   pip install faster-whisper deep-translator edge-tts
#
# Output:
#   output/audio/transcript.json           — raw transcription
#   output/audio/transcript_translated.json — translated segments
#   output/audio/tts_chunks/segment_NNN.mp3 — per-segment TTS
#   output/audio/tts_merged.mp3            — final merged audio track
# """
#
# import json
# import os
# import asyncio
# import subprocess
# import time
# from pathlib import Path
#
# # --- CONFIG ---
# VIDEO_PATH       = "input/sample_video.mp4"
# OUTPUT_DIR       = "output/audio"
# TRANSCRIPT_JSON  = f"{OUTPUT_DIR}/transcript.json"
# TRANSLATED_JSON  = f"{OUTPUT_DIR}/transcript_translated.json"
# CHUNKS_DIR       = f"{OUTPUT_DIR}/tts_chunks"
# MERGED_OUTPUT    = f"{OUTPUT_DIR}/tts_merged.mp3"
# WAV_PATH         = f"{OUTPUT_DIR}/audio.wav"
#
# SOURCE_LANG      = "en"    # language spoken in the video
# TARGET_LANG      = "en"    # language to translate/speak into
#
# # Whisper model: tiny/base/small/medium/large-v3
# # Start with "small" for speed, use "medium" for better accuracy
# WHISPER_MODEL    = "small"
#
# # Edge TTS voice for target language
# # German: de-DE-ConradNeural (male), de-DE-KatjaNeural (female)
# VOICE            = "en-US-GuyNeural"
# RATE             = "+0%"
#
# # Translation delay to avoid rate limiting
# TRANSLATE_DELAY  = 0.3
# # --------------
#
# os.makedirs(OUTPUT_DIR, exist_ok=True)
# os.makedirs(CHUNKS_DIR, exist_ok=True)
#
#
# # ── STEP 1: Extract audio ─────────────────────────────────────────────────────
#
# print("=" * 60)
# print("STEP 1: Extracting audio from video")
# print("=" * 60)
#
# if not Path(WAV_PATH).exists():
#     result = subprocess.run([
#         "ffmpeg", "-y",
#         "-i", VIDEO_PATH,
#         "-acodec", "pcm_s16le",
#         "-ar", "16000",
#         "-ac", "1",
#         WAV_PATH
#     ], capture_output=True, text=True)
#
#     if result.returncode != 0:
#         print("ffmpeg error:")
#         print(result.stderr)
#         exit(1)
#     print(f"Audio extracted → {WAV_PATH}")
# else:
#     print(f"Audio already exists, skipping → {WAV_PATH}")
#
#
# # ── STEP 2: Transcribe ────────────────────────────────────────────────────────
#
# print("\n" + "=" * 60)
# print("STEP 2: Transcribing with Faster Whisper")
# print("=" * 60)
#
# if not Path(TRANSCRIPT_JSON).exists():
#     from faster_whisper import WhisperModel
#
#     print(f"Loading Whisper model '{WHISPER_MODEL}' (first run downloads it)...")
#     model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
#
#     print("Transcribing...")
#     segments_iter, info = model.transcribe(WAV_PATH, language=SOURCE_LANG)
#
#     print(f"Detected language: {info.language} ({info.language_probability:.2f})")
#     print(f"Duration: {info.duration:.1f}s\n")
#
#     segments = []
#     for seg in segments_iter:
#         print(f"  [{seg.start:6.2f}s → {seg.end:6.2f}s]  {seg.text.strip()}")
#         segments.append({
#             "start": seg.start,
#             "end": seg.end,
#             "text": seg.text.strip()
#         })
#
#     with open(TRANSCRIPT_JSON, "w", encoding="utf-8") as f:
#         json.dump(segments, f, ensure_ascii=False, indent=2)
#
#     print(f"\nSaved {len(segments)} segments → {TRANSCRIPT_JSON}")
# else:
#     print(f"Transcript already exists, skipping → {TRANSCRIPT_JSON}")
#     with open(TRANSCRIPT_JSON, "r", encoding="utf-8") as f:
#         segments = json.load(f)
#     print(f"Loaded {len(segments)} segments")
#
#
# # ── STEP 3: Translate ─────────────────────────────────────────────────────────
#
# print("\n" + "=" * 60)
# print("STEP 3: Translating transcript")
# print("=" * 60)
#
# if not Path(TRANSLATED_JSON).exists():
#     from deep_translator import GoogleTranslator
#
#     translator = GoogleTranslator(source=SOURCE_LANG, target=TARGET_LANG)
#     cache = {}
#     translated_segments = []
#
#     for i, seg in enumerate(segments):
#         text = seg["text"].strip()
#         if not text:
#             translated_segments.append({**seg, "translated": ""})
#             continue
#
#         if text in cache:
#             translated = cache[text]
#         else:
#             try:
#                 translated = translator.translate(text)
#                 cache[text] = translated
#                 time.sleep(TRANSLATE_DELAY)
#             except Exception as e:
#                 print(f"  Translation failed for segment {i}: {e}")
#                 translated = text  # fall back to original
#
#         translated_segments.append({
#             "start": seg["start"],
#             "end": seg["end"],
#             "original": text,
#             "translated": translated
#         })
#         print(f"  [{seg['start']:.1f}s] {text[:45]}")
#         print(f"         → {translated[:45]}")
#
#     with open(TRANSLATED_JSON, "w", encoding="utf-8") as f:
#         json.dump(translated_segments, f, ensure_ascii=False, indent=2)
#
#     print(f"\nSaved {len(translated_segments)} translated segments → {TRANSLATED_JSON}")
# else:
#     print(f"Translation already exists, skipping → {TRANSLATED_JSON}")
#     with open(TRANSLATED_JSON, "r", encoding="utf-8") as f:
#         translated_segments = json.load(f)
#     print(f"Loaded {len(translated_segments)} segments")
#
#
# # ── STEP 4: Generate TTS ─────────────────────────────────────────────────────
#
# print("\n" + "=" * 60)
# print("STEP 4: Generating TTS with edge-tts")
# print("=" * 60)
# print(f"Voice: {VOICE}\n")
#
# import edge_tts
#
# async def generate_segment(text, output_path):
#     communicate = edge_tts.Communicate(text, VOICE, rate=RATE)
#     await communicate.save(output_path)
#
# async def generate_all():
#     tasks = []
#     for i, seg in enumerate(translated_segments):
#         chunk_path = os.path.join(CHUNKS_DIR, f"segment_{i:03d}.mp3")
#
#         if Path(chunk_path).exists():
#             print(f"[{i:03d}] already exists, skipping")
#             continue
#
#         text = seg.get("translated", "").strip()
#         if not text:
#             print(f"[{i:03d}] empty, writing silence")
#             duration = seg["end"] - seg["start"]
#             subprocess.run([
#                 "ffmpeg", "-y", "-f", "lavfi",
#                 "-i", "anullsrc=r=44100:cl=mono",
#                 "-t", str(duration),
#                 chunk_path
#             ], capture_output=True)
#             continue
#
#         print(f"[{i:03d}] {seg['start']:.1f}s → {seg['end']:.1f}s  {text[:60]}")
#         tasks.append((i, text, chunk_path))
#
#     # Generate in batches of 5
#     batch_size = 5
#     for b in range(0, len(tasks), batch_size):
#         batch = tasks[b:b + batch_size]
#         await asyncio.gather(*[
#             generate_segment(text, path)
#             for _, text, path in batch
#         ])
#         print(f"  Batch {b // batch_size + 1}/{(len(tasks) + batch_size - 1) // batch_size} done")
#
# asyncio.run(generate_all())
# print("\nAll TTS segments generated.")
#
#
# # ── STEP 5: Merge with ffmpeg ─────────────────────────────────────────────────
#
# print("\n" + "=" * 60)
# print("STEP 5: Merging audio with timing offsets")
# print("=" * 60)
#
# total_duration = translated_segments[-1]["end"] + 1.0
#
# inputs = []
# filter_parts = []
# mix_inputs = ""
# valid_count = 0
#
# for i, seg in enumerate(translated_segments):
#     chunk_path = os.path.join(CHUNKS_DIR, f"segment_{i:03d}.mp3")
#     if not Path(chunk_path).exists():
#         continue
#     start_ms = int(seg["start"] * 1000)
#     inputs += ["-i", chunk_path]
#     filter_parts.append(f"[{valid_count}]adelay={start_ms}|{start_ms}[a{valid_count}]")
#     mix_inputs += f"[a{valid_count}]"
#     valid_count += 1
#
# n = valid_count
# filter_complex = ";".join(filter_parts) + f";{mix_inputs}amix=inputs={n}:normalize=0[out]"
#
# cmd = [
#     "ffmpeg", "-y",
#     *inputs,
#     "-filter_complex", filter_complex,
#     "-map", "[out]",
#     "-t", str(total_duration),
#     MERGED_OUTPUT
# ]
#
# print("Running ffmpeg merge...")
# result = subprocess.run(cmd, capture_output=True, text=True)
#
# if result.returncode != 0:
#     print("ffmpeg error:")
#     print(result.stderr[-2000:])
# else:
#     print(f"\nSaved merged audio → {MERGED_OUTPUT}")
#
# print("\n" + "=" * 60)
# print("AUDIO PIPELINE COMPLETE")
# print(f"  Transcript:  {TRANSCRIPT_JSON}")
# print(f"  Translated:  {TRANSLATED_JSON}")
# print(f"  TTS chunks:  {CHUNKS_DIR}/")
# print(f"  Final audio: {MERGED_OUTPUT}")
# print("=" * 60)
# print("\nNext: assemble final video (step 8)")

"""
generate_audio.py

Self-contained audio pipeline for slide-text-replacer.

Steps:
  1. Extract audio from input video (ffmpeg)
  2. Transcribe with Faster Whisper
  3. Translate transcript segments (Google Translate via deep-translator)
  4. Generate TTS per segment (edge-tts)
  5. Merge into a single timed audio track (ffmpeg)

Language is read from environment variables so app.py can control it:
  VIDLOC_TARGET_LANG  e.g. "es", "ja", "nl"
  VIDLOC_VOICE        e.g. "es-ES-AlvaroNeural"

Install:
  pip install faster-whisper deep-translator edge-tts
"""

import json
import os
import asyncio
import subprocess
import time
import shutil
from pathlib import Path

# --- CONFIG ---
VIDEO_PATH    = "input/sample_video.mp4"
OUTPUT_DIR    = "output/audio"
TRANSCRIPT_JSON  = f"{OUTPUT_DIR}/transcript.json"
TRANSLATED_JSON  = f"{OUTPUT_DIR}/transcript_translated.json"
CHUNKS_DIR    = f"{OUTPUT_DIR}/tts_chunks"
MERGED_OUTPUT = f"{OUTPUT_DIR}/tts_merged.mp3"
WAV_PATH      = f"{OUTPUT_DIR}/audio.wav"

SOURCE_LANG   = "en"
WHISPER_MODEL = "small"
RATE          = "+0%"
TRANSLATE_DELAY = 0.3

# Read from environment (set by app.py) — fall back to defaults
TARGET_LANG = os.environ.get("VIDLOC_TARGET_LANG", "de")
VOICE       = os.environ.get("VIDLOC_VOICE", "de-DE-ConradNeural")
# --------------

print("=" * 60)
print(f"AUDIO PIPELINE  |  target={TARGET_LANG}  voice={VOICE}")
print("=" * 60)

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(CHUNKS_DIR, exist_ok=True)


# ── STEP 1: Extract audio ─────────────────────────────────────────────────────

print("\n[1/5] Extracting audio...")

if not Path(WAV_PATH).exists():
    result = subprocess.run([
        "ffmpeg", "-y",
        "-i", VIDEO_PATH,
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        WAV_PATH
    ], capture_output=True, text=True)

    if result.returncode != 0:
        print("ffmpeg error:")
        print(result.stderr)
        exit(1)
    print(f"  Audio → {WAV_PATH}")
else:
    print(f"  Already exists, skipping")


# ── STEP 2: Transcribe ────────────────────────────────────────────────────────

print("\n[2/5] Transcribing with Faster Whisper...")

if not Path(TRANSCRIPT_JSON).exists():
    from faster_whisper import WhisperModel

    print(f"  Loading model '{WHISPER_MODEL}'...")
    model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")

    segments_iter, info = model.transcribe(WAV_PATH, language=SOURCE_LANG)
    print(f"  Language: {info.language} ({info.language_probability:.2f}), duration: {info.duration:.1f}s")

    segments = []
    for seg in segments_iter:
        print(f"  [{seg.start:6.2f}s → {seg.end:6.2f}s]  {seg.text.strip()}")
        segments.append({
            "start": seg.start,
            "end": seg.end,
            "text": seg.text.strip()
        })

    with open(TRANSCRIPT_JSON, "w", encoding="utf-8") as f:
        json.dump(segments, f, ensure_ascii=False, indent=2)
    print(f"  Saved {len(segments)} segments")
else:
    with open(TRANSCRIPT_JSON, "r", encoding="utf-8") as f:
        segments = json.load(f)
    print(f"  Loaded {len(segments)} segments (cached)")


# ── STEP 3: Translate ─────────────────────────────────────────────────────────

print(f"\n[3/5] Translating {SOURCE_LANG} → {TARGET_LANG}...")

# Always regenerate translation if target language changed
existing_lang = None
if Path(TRANSLATED_JSON).exists():
    with open(TRANSLATED_JSON, "r", encoding="utf-8") as f:
        existing = json.load(f)
    # Check if it was translated to the right language by spot-checking
    # We store target_lang in the file to detect changes
    existing_lang = existing[0].get("target_lang") if existing else None

if existing_lang == TARGET_LANG:
    translated_segments = existing
    print(f"  Loaded {len(translated_segments)} segments (cached for {TARGET_LANG})")
else:
    if existing_lang and existing_lang != TARGET_LANG:
        print(f"  Language changed ({existing_lang} → {TARGET_LANG}) — regenerating")
        # Clear old TTS chunks since language changed
        shutil.rmtree(CHUNKS_DIR, ignore_errors=True)
        os.makedirs(CHUNKS_DIR, exist_ok=True)
        if Path(MERGED_OUTPUT).exists():
            Path(MERGED_OUTPUT).unlink()

    from deep_translator import GoogleTranslator
    translator = GoogleTranslator(source=SOURCE_LANG, target=TARGET_LANG)
    cache = {}
    translated_segments = []

    for i, seg in enumerate(segments):
        text = seg["text"].strip()
        if not text:
            translated_segments.append({
                "start": seg["start"], "end": seg["end"],
                "original": text, "translated": "", "target_lang": TARGET_LANG
            })
            continue

        if text in cache:
            translated = cache[text]
        else:
            try:
                translated = translator.translate(text)
                cache[text] = translated
                time.sleep(TRANSLATE_DELAY)
            except Exception as e:
                print(f"  Translation failed for segment {i}: {e}")
                translated = text

        translated_segments.append({
            "start": seg["start"],
            "end": seg["end"],
            "original": text,
            "translated": translated,
            "target_lang": TARGET_LANG
        })
        print(f"  [{seg['start']:.1f}s] {text[:45]}")
        print(f"         → {translated[:45]}")

    with open(TRANSLATED_JSON, "w", encoding="utf-8") as f:
        json.dump(translated_segments, f, ensure_ascii=False, indent=2)
    print(f"  Saved {len(translated_segments)} segments")


# ── STEP 4: Generate TTS ─────────────────────────────────────────────────────

print(f"\n[4/5] Generating TTS  |  voice: {VOICE}...")

import edge_tts

async def generate_segment(text, output_path):
    communicate = edge_tts.Communicate(text, VOICE, rate=RATE)
    await communicate.save(output_path)

async def generate_all():
    tasks = []
    for i, seg in enumerate(translated_segments):
        chunk_path = os.path.join(CHUNKS_DIR, f"segment_{i:03d}.mp3")

        if Path(chunk_path).exists():
            print(f"  [{i:03d}] cached")
            continue

        text = seg.get("translated", "").strip()
        if not text:
            duration = seg["end"] - seg["start"]
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "anullsrc=r=44100:cl=mono",
                "-t", str(duration), chunk_path
            ], capture_output=True)
            continue

        print(f"  [{i:03d}] {seg['start']:.1f}s → {seg['end']:.1f}s  {text[:55]}")
        tasks.append((i, text, chunk_path))

    batch_size = 5
    total_batches = (len(tasks) + batch_size - 1) // batch_size
    for b in range(0, len(tasks), batch_size):
        batch = tasks[b:b + batch_size]
        await asyncio.gather(*[generate_segment(t, p) for _, t, p in batch])
        print(f"  Batch {b // batch_size + 1}/{total_batches} done")

asyncio.run(generate_all())
print("  All segments generated")


# ── STEP 5: Merge ─────────────────────────────────────────────────────────────

print("\n[5/5] Merging audio track...")

total_duration = translated_segments[-1]["end"] + 1.0
inputs, filter_parts, mix_inputs, n = [], [], "", 0

for i, seg in enumerate(translated_segments):
    chunk_path = os.path.join(CHUNKS_DIR, f"segment_{i:03d}.mp3")
    if not Path(chunk_path).exists():
        continue
    start_ms = int(seg["start"] * 1000)
    inputs += ["-i", chunk_path]
    filter_parts.append(f"[{n}]adelay={start_ms}|{start_ms}[a{n}]")
    mix_inputs += f"[a{n}]"
    n += 1

filter_complex = ";".join(filter_parts) + f";{mix_inputs}amix=inputs={n}:normalize=0[out]"

result = subprocess.run([
    "ffmpeg", "-y", *inputs,
    "-filter_complex", filter_complex,
    "-map", "[out]",
    "-t", str(total_duration),
    MERGED_OUTPUT
], capture_output=True, text=True)

if result.returncode != 0:
    print("ffmpeg error:")
    print(result.stderr[-1000:])
    exit(1)

print(f"  Merged → {MERGED_OUTPUT}")

print("\n" + "=" * 60)
print("AUDIO PIPELINE COMPLETE")
print(f"  Transcript:  {TRANSCRIPT_JSON}")
print(f"  Translated:  {TRANSLATED_JSON}  [{TARGET_LANG}]")
print(f"  Final audio: {MERGED_OUTPUT}")
print("=" * 60)