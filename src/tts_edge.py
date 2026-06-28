"""
Step 5 (v2): Generate target language audio using edge-tts.

Reads output/transcript_translated.json (from step 4), generates
audio for each segment using Microsoft Edge TTS (free, no API key),
then merges into a single timed audio track using ffmpeg.

Install: pip install edge-tts

Voices: https://docs.microsoft.com/en-us/azure/cognitive-services/speech-service/language-support
"""

import json
import os
import asyncio
import subprocess
from pathlib import Path
import edge_tts

# --- CONFIG ---
TRANSCRIPT_INPUT = "output/transcript_translated.json"
CHUNKS_DIR       = "output/tts_chunks"
MERGED_OUTPUT    = "output/tts_merged.mp3"

# Target language voice — change as needed
# German options: de-DE-ConradNeural (male), de-DE-KatjaNeural (female)
VOICE = "de-DE-ConradNeural"

# Speech rate adjustment (optional): "+0%", "+10%", "-10%" etc.
RATE = "+0%"
# --------------

os.makedirs(CHUNKS_DIR, exist_ok=True)

with open(TRANSCRIPT_INPUT, "r", encoding="utf-8") as f:
    segments = json.load(f)

print(f"Loaded {len(segments)} segments. Voice: {VOICE}\n")


async def generate_segment(text, output_path):
    """Generate a single TTS segment asynchronously."""
    communicate = edge_tts.Communicate(text, VOICE, rate=RATE)
    await communicate.save(output_path)


async def generate_all(segments):
    """Generate all segments, skipping existing ones."""
    tasks = []
    for i, segment in enumerate(segments):
        chunk_path = os.path.join(CHUNKS_DIR, f"segment_{i:03d}.mp3")

        if Path(chunk_path).exists():
            print(f"[{i:03d}] already exists, skipping")
            continue

        text = segment.get("translated", "").strip()
        if not text:
            print(f"[{i:03d}] empty text, skipping")
            # Write silence via ffmpeg as placeholder
            duration = segment["end"] - segment["start"]
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "anullsrc=r=44100:cl=mono",
                "-t", str(duration),
                chunk_path
            ], capture_output=True)
            continue

        print(f"[{i:03d}] {segment['start']:.1f}s → {segment['end']:.1f}s  {text[:60]}")
        tasks.append((i, text, chunk_path))

    # Generate in batches of 5 to avoid overwhelming the API
    batch_size = 5
    for batch_start in range(0, len(tasks), batch_size):
        batch = tasks[batch_start:batch_start + batch_size]
        await asyncio.gather(*[
            generate_segment(text, path)
            for _, text, path in batch
        ])
        print(f"  Batch {batch_start//batch_size + 1} done")


# Run async generation
asyncio.run(generate_all(segments))
print("\nAll segments generated.")

# --- MERGE with ffmpeg using adelay ---
print("\nMerging with timing offsets...")

total_duration = segments[-1]["end"] + 1.0

inputs = []
filter_parts = []
mix_inputs = ""
valid_count = 0

for i, segment in enumerate(segments):
    chunk_path = os.path.join(CHUNKS_DIR, f"segment_{i:03d}.mp3")
    if not Path(chunk_path).exists():
        continue
    start_ms = int(segment["start"] * 1000)
    inputs += ["-i", chunk_path]
    filter_parts.append(f"[{valid_count}]adelay={start_ms}|{start_ms}[a{valid_count}]")
    mix_inputs += f"[a{valid_count}]"
    valid_count += 1

n = valid_count
filter_complex = ";".join(filter_parts) + f";{mix_inputs}amix=inputs={n}:normalize=0[out]"

cmd = [
    "ffmpeg", "-y",
    *inputs,
    "-filter_complex", filter_complex,
    "-map", "[out]",
    "-t", str(total_duration),
    MERGED_OUTPUT
]

print("Running ffmpeg merge...")
result = subprocess.run(cmd, capture_output=True, text=True)

if result.returncode != 0:
    print("ffmpeg error:")
    print(result.stderr[-2000:])  # last 2000 chars to avoid spam
else:
    print(f"\nSaved merged audio → {MERGED_OUTPUT}")
    print("Done! Next: assemble final video (step 8).")