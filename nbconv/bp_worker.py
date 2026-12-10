"""Runs in a separate environment (.venv-bp): Basic Pitch on one wav -> JSON with notes.
A separate environment keeps the Basic Pitch dependencies from conflicting with PyTorch/Demucs."""
import json
import sys


def main():
    wav, out = sys.argv[1], sys.argv[2]
    onset, frame, min_len = float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
    fmin = float(sys.argv[6]) if sys.argv[6] != "none" else None
    fmax = float(sys.argv[7]) if sys.argv[7] != "none" else None
    from basic_pitch.inference import predict
    _, _, events = predict(wav, onset_threshold=onset, frame_threshold=frame,
                           minimum_note_length=min_len,
                           minimum_frequency=fmin, maximum_frequency=fmax)
    res = [[float(s), float(e), int(p), float(a)] for s, e, p, a, *_ in events]
    with open(out, "w") as f:
        json.dump(res, f)
    print(f"basic-pitch: {len(res)} notes")


if __name__ == "__main__":
    main()
