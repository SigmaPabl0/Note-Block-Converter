"""Installation check: CUDA, Demucs, Basic Pitch."""
import subprocess, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
import torch
print("PyTorch:", torch.__version__, "| CUDA available:", torch.cuda.is_available(),
      "|", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "running on CPU")
if torch.cuda.is_available():
    sys.path.insert(0, str(Path(__file__).parent))
    from mnb.separate import _cuda_works
    print("GPU test:", "ok" if _cuda_works() else "FAILED (the program will use the CPU; see the setup notes about RTX 50xx)")
import demucs; print("Demucs: import ok")
import librosa, mido, pynbs; print("librosa, mido, pynbs: ok")
root = Path(__file__).parent
py = root / ".venv-bp" / "Scripts" / "python.exe"
r = subprocess.run([str(py), "-c", "import basic_pitch; from basic_pitch.inference import predict; print('Basic Pitch: import ok')"],
                   capture_output=True, text=True)
print(r.stdout.strip() or r.stderr.strip()[-800:])
