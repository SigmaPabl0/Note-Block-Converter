"""Audio preparation and stem separation with Demucs (run as a separate process)."""
from __future__ import annotations
import subprocess
import sys
from pathlib import Path
from typing import Dict


def to_wav(src: Path, dst: Path) -> None:
    import librosa
    import numpy as np
    import soundfile as sf
    y, sr = librosa.load(str(src), sr=44100, mono=False)
    if y.ndim == 1:
        y = np.stack([y, y])
    sf.write(str(dst), y.T, 44100)


def _cuda_works() -> bool:
    """torch.cuda.is_available() is True even when the installed PyTorch has no kernels for the card
    (RTX 50xx with an old PyTorch). So run a tiny real computation on the GPU."""
    try:
        import torch
        if not torch.cuda.is_available():
            return False
        x = torch.randn(64, 64, device="cuda")
        torch.cuda.synchronize()
        float((x @ x).sum())
        torch.nn.functional.conv1d(torch.randn(1, 1, 256, device="cuda"), torch.randn(1, 1, 8, device="cuda"))
        torch.cuda.synchronize()
        return True
    except Exception as e:
        print(f"CUDA is present but does not work with this PyTorch ({str(e).splitlines()[0][:150]}); using the CPU.")
        return False


def run_demucs(wav: Path, outdir: Path, model: str = "htdemucs_6s") -> Dict[str, Path]:
    import os
    dev = "cuda" if _cuda_works() else "cpu"
    # PyTorch >= 2.6 refuses to load the Demucs checkpoints without this
    env = dict(os.environ, TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1")

    def go(d):
        print(f"Demucs: model {model}, device {d}", flush=True)
        subprocess.run([sys.executable, "-m", "demucs", "-n", model, "-d", d, "-o", str(outdir), str(wav)],
                       check=True, env=env)
    try:
        go(dev)
    except subprocess.CalledProcessError:
        if dev == "cpu":
            raise
        print("Demucs failed on the GPU; trying again on the CPU (slower).", flush=True)
        go("cpu")
    folder = outdir / model / wav.stem
    return {p.stem: p for p in folder.glob("*.wav")}
