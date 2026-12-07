#!/usr/bin/env python3
"""Build video.mp4 for the Astral Age Sprint entry.

Rebuilds the 60.5-second vertical (1080x1920) pilot from the eight
original stills in assets/shotN.png: each still is animated with a slow
ffmpeg zoompan move (~8 s per shot), shots are joined with 0.5 s
crossfades, and an original synth-pad score is synthesised with ffmpeg
(aevalsrc sine chords, no samples) and mixed in.

Requires: ffmpeg with libx264 and aac (no other dependencies).

Usage:
    python3 build_video.py            # writes video.mp4 next to this file
    python3 build_video.py out.mp4    # writes to the given path
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")

SHOT_SECONDS = 8.0
FADE_SECONDS = 0.5
FPS = 30
WIDTH, HEIGHT = 1080, 1920
# Total = 8 shots * 8 s - 7 fades * 0.5 s = 60.5 s
TOTAL_SECONDS = 8 * SHOT_SECONDS - 7 * FADE_SECONDS

# Original synth-pad chord progression (one chord per ~15 s):
# Am - F - C - G.  Each chord is a sum of sine waves built by aevalsrc.
CHORDS = [
    # Am: A2 C3 E3 A3 (+ soft E4 shimmer)
    [(110.00, 0.20), (130.81, 0.16), (164.81, 0.16), (220.00, 0.12), (329.63, 0.04)],
    # F: F2 A2 C3 F3 (+ soft C4 shimmer)
    [(87.31, 0.20), (110.00, 0.16), (130.81, 0.16), (174.61, 0.12), (261.63, 0.04)],
    # C: C3 E3 G3 C4 (+ soft G4 shimmer)
    [(130.81, 0.20), (164.81, 0.16), (196.00, 0.16), (261.63, 0.12), (392.00, 0.04)],
    # G: G2 B2 D3 G3 (+ soft D4 shimmer)
    [(98.00, 0.20), (123.47, 0.16), (146.83, 0.16), (196.00, 0.12), (293.66, 0.04)],
]
CHORD_SECONDS = TOTAL_SECONDS / len(CHORDS)


def chord_expr(notes):
    terms = " + ".join(
        f"{amp:.2f}*sin(2*PI*{freq:.2f}*t)" for freq, amp in notes
    )
    return terms


def build_filtergraph():
    parts = []
    # Video: slow zoom in on odd shots, slow zoom out on even shots.
    for i in range(1, 9):
        if i % 2 == 1:
            z = "min(zoom+0.00035,1.08)"
        else:
            z = "if(eq(on,0),1.08,max(zoom-0.00035,1.0))"
        parts.append(
            f"[{i - 1}:v]scale=1620:2880,"
            f"zoompan=z='{z}':d={int(SHOT_SECONDS * FPS)}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"s={WIDTH}x{HEIGHT}:fps={FPS},format=yuv420p[v{i - 1}]"
        )
    # Crossfade chain: fade k starts when the running cut reaches
    # k shots minus the fades already spent: offset = k * (8 - 0.5).
    prev = "v0"
    for k in range(1, 8):
        offset = k * (SHOT_SECONDS - FADE_SECONDS)
        out = f"x{k}" if k < 7 else "vout"
        parts.append(
            f"[{prev}][v{k}]xfade=transition=fade:"
            f"duration={FADE_SECONDS}:offset={offset:.1f}[{out}]"
        )
        prev = out
    # Audio: one aevalsrc chord per segment, faded in/out, gentle echo.
    n_chords = len(CHORDS)
    for j, notes in enumerate(CHORDS):
        src = 8 + j
        parts.append(
            f"[{src}:a]afade=t=in:st=0:d=3,"
            f"afade=t=out:st={CHORD_SECONDS - 3:.2f}:d=3,"
            f"aecho=0.8:0.7:80:0.25,volume=0.5[ch{j}]"
        )
    concat_inputs = "".join(f"[ch{j}]" for j in range(n_chords))
    parts.append(
        f"{concat_inputs}concat=n={n_chords}:v=0:a=1,"
        f"atrim=0:{TOTAL_SECONDS:.1f},"
        f"volume=0.6,aformat=sample_rates=48000:channel_layouts=stereo[aout]"
    )
    return ";".join(parts)


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "video.mp4")
    shots = [os.path.join(ASSETS, f"shot{i}.png") for i in range(1, 9)]
    for shot in shots:
        if not os.path.isfile(shot):
            raise SystemExit(f"missing still: {shot}")

    cmd = ["ffmpeg", "-v", "error", "-y"]
    for shot in shots:
        cmd += ["-loop", "1", "-t", str(SHOT_SECONDS), "-i", shot]
    for notes in CHORDS:
        cmd += [
            "-f", "lavfi", "-t", f"{CHORD_SECONDS + 0.5:.2f}",
            "-i", f"aevalsrc={chord_expr(notes)}:s=48000",
        ]
    cmd += [
        "-filter_complex", build_filtergraph(),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-crf", "20", "-preset", "medium",
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-t", f"{TOTAL_SECONDS:.1f}",
        out_path,
    ]
    print("running ffmpeg ...")
    subprocess.run(cmd, check=True)
    size = os.path.getsize(out_path)
    print(f"wrote {out_path} ({size} bytes, {TOTAL_SECONDS:.1f} s)")


if __name__ == "__main__":
    main()
