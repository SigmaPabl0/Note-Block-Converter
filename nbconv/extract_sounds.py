"""Extracts the note block sounds from the Minecraft assets folder and detects the pitch that
value 12 of each instrument plays. From it comes the range: value 0 = an octave lower, 24 = an octave higher.
Usage: calibrate.bat  (or: python extract_sounds.py [--assets path\\to\\assets])"""
import argparse, json, os, shutil, sys
from pathlib import Path
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
UNPITCHED = ("bd", "snare", "hat", "basedrum", "click", "clicks")


def name(m):  # MIDI -> "F#3"
    return f"{NOTE_NAMES[m % 12]}{m // 12 - 1}"


def find_assets(arg):
    cands = [Path(arg)] if arg else []
    appdata = os.environ.get("APPDATA")
    if appdata:
        cands.append(Path(appdata) / ".minecraft" / "assets")
    cands.append(Path.home() / ".minecraft" / "assets")
    for c in cands:
        if (c / "indexes").is_dir():
            return c
    return None


def f0_of(path):
    import librosa
    y, sr = librosa.load(str(path), sr=22050, mono=True)
    y = y[: int(1.5 * sr)]
    f0, voiced, _ = librosa.pyin(y, fmin=40, fmax=2200, sr=sr, frame_length=4096)
    f = f0[~np.isnan(f0)]
    return float(np.median(f)) if len(f) >= 3 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", default=None)
    ap.add_argument("--out", default="calibration")
    a = ap.parse_args()
    assets = find_assets(a.assets)
    if not assets:
        print("The assets folder was not found. Give the path: calibrate.bat --assets \"D:\\...\\assets\"")
        return 1
    best = None
    for idx in sorted((assets / "indexes").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            objs = json.load(open(idx, encoding="utf-8"))["objects"]
        except Exception:
            continue
        keys = [k for k in objs if k.startswith("minecraft/sounds/note/")]
        score = (any("trumpet" in k for k in keys), len(keys))
        if keys and (best is None or score > best[0]):
            best = (score, idx, objs, keys)
    if not best:
        print("The assets indexes contain no note block sounds. Run the game of the right version at least once.")
        return 1
    _, idx, objs, keys = best
    print(f"Assets index: {idx.name}; note block sounds: {len(keys)}; trumpets: "
          f"{'found' if any('trumpet' in k for k in keys) else 'NOT FOUND (game version older than 26.1?)'}")
    out = Path(a.out); out.mkdir(exist_ok=True)
    rows, result = [], {}
    for k in sorted(keys):
        h = objs[k]["hash"]
        src = assets / "objects" / h[:2] / h
        nm = Path(k).stem
        if not src.exists():
            continue
        dst = out / (nm + ".ogg"); shutil.copy(src, dst)
        if any(nm.startswith(u) for u in UNPITCHED):
            rows.append((nm, "no pitch", "", "")); continue
        try:
            f = f0_of(dst)
        except Exception as e:
            f = None
        if not f:
            rows.append((nm, "undetermined", "", "")); continue
        m = 69 + 12 * np.log2(f / 440.0); mi = int(round(m)); cents = int(round((m - mi) * 100))
        rows.append((nm, f"{f:.1f} Hz", f"{name(mi)} ({cents:+d} cents)", f"{name(mi - 12)} .. {name(mi + 12)}"))
        result[nm] = {"hz": round(f, 1), "native_midi": mi, "cents": cents, "lo_midi": mi - 12, "hi_midi": mi + 12}
    w = max(len(r[0]) for r in rows)
    print(f"\n{'file'.ljust(w)}  {'frequency':>12}  {'value 12':<18} range (0..24 clicks)")
    for r in rows:
        print(f"{r[0].ljust(w)}  {r[1]:>12}  {r[2]:<18} {r[3]}")
    json.dump(result, open(out / "ranges.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\nCheck: harp should come out at about 370 Hz (F#4), range F#3 .. F#5.")
    print(f"The files and ranges.json are in {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
