"""Note recognition: Basic Pitch (melodic stems) and hit detection (drums)."""
from __future__ import annotations
import json
import subprocess
import sys
from pathlib import Path
from typing import List
import numpy as np
from .score import Note

ROOT = Path(__file__).resolve().parent.parent


def venv_python(name: str) -> str:
    win = ROOT / name / "Scripts" / "python.exe"
    nix = ROOT / name / "bin" / "python"
    for p in (win, nix):
        if p.exists():
            return str(p)
    raise FileNotFoundError(f"Environment {name} not found. Run setup_windows.bat")


# Basic Pitch parameters per stem: (onset, frame, min length ms, fmin, fmax)
BP_PARAMS = {
    "bass":   (0.5, 0.3, 80, 30, 400),
    "piano":  (0.5, 0.3, 100, None, None),
    "guitar": (0.5, 0.3, 100, 80, None),
    "other":  (0.5, 0.3, 100, 60, None),
    "vocals": (0.5, 0.3, 100, 80, 1200),
    "mix":    (0.5, 0.3, 100, 40, None),
}


def transcribe_bp(wav: Path, stem: str, work: Path, min_len=None) -> List[Note]:
    out = work / f"{stem}_bp.json"
    on, fr, ml, fmin, fmax = BP_PARAMS.get(stem, BP_PARAMS["other"])
    ml = min_len or ml
    cmd = [venv_python(".venv-bp"), str(ROOT / "bp_worker.py"), str(wav), str(out),
           str(on), str(fr), str(ml), str(fmin or "none"), str(fmax or "none")]
    subprocess.run(cmd, check=True)
    with open(out) as f:
        ev = json.load(f)
    return [Note(t=s, dur=e - s, pitch=p, vel=min(1.0, a), stem=stem) for s, e, p, a in ev]


def classify_hit(seg: np.ndarray, sr: int) -> int:
    """Rough hit classification by spectrum: 36 kick, 38 snare, 42 hi-hat (GM codes)."""
    seg = seg * np.hanning(len(seg))
    spec = np.abs(np.fft.rfft(seg, n=4096)) ** 2
    f = np.fft.rfftfreq(4096, 1 / sr)
    tot = spec.sum() + 1e-12
    low = spec[(f >= 20) & (f < 150)].sum() / tot
    high = spec[f >= 5000].sum() / tot
    if low > 0.45:
        return 36
    if high > 0.40:
        return 42
    return 38


def detect_drums(wav: Path, min_gap: float = 0.05) -> List[Note]:
    import librosa
    y, sr = librosa.load(str(wav), sr=22050, mono=True)
    hop = 256
    env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    wait = max(1, int(min_gap * sr / hop))
    frames = librosa.onset.onset_detect(onset_envelope=env, sr=sr, hop_length=hop,
                                        wait=wait, delta=0.08, backtrack=False)
    times = librosa.frames_to_time(frames, sr=sr, hop_length=hop)
    win = int(0.06 * sr)
    peaks = []
    for t in times:
        i = int(t * sr)
        peaks.append(np.abs(y[i:i + win]).max() if i < len(y) else 0.0)
    mx = max(peaks) if peaks else 1.0
    notes = []
    for t, pk in zip(times, peaks):
        i = max(0, int(t * sr) - int(0.005 * sr))
        seg = y[i:i + win]
        if len(seg) < win // 2 or pk / mx < 0.08:  # skip empty "ghost" hits on tails
            continue
        notes.append(Note(t=float(t), dur=0.05, pitch=classify_hit(seg, sr),
                          vel=float(pk / mx), stem="drums"))
    return notes
