"""Rough detection of a track's character from its sound: suggests a genre profile. It is a heuristic, not machine learning:
it always shows the features and the reason, and the result can be changed by hand.
Usage: python detect.py track.mp3 result.json"""
import json, sys
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")


def analyze(path: str, seconds: float = 75.0) -> dict:
    import librosa
    dur = librosa.get_duration(path=path)
    off = max(0.0, dur / 2 - seconds / 2)                       # take a piece from the middle
    y, sr = librosa.load(path, sr=22050, mono=True, offset=off, duration=seconds)
    harm, perc = librosa.effects.hpss(y)
    rh, rp = float(np.sqrt(np.mean(harm ** 2)) + 1e-9), float(np.sqrt(np.mean(perc ** 2)) + 1e-9)
    perc_ratio = rp / (rh + rp)
    onsets = librosa.onset.onset_detect(y=y, sr=sr)
    onset_rate = len(onsets) / (len(y) / sr)
    centroid = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)))
    flatness = float(np.mean(librosa.feature.spectral_flatness(y=y)))
    tempo = float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=sr)[0])[0])
    tempos = librosa.feature.tempo(y=y, sr=sr, aggregate=None)
    tempo_var = float(np.std(tempos) / (np.mean(tempos) + 1e-9)) if len(tempos) > 3 else 0.0
    return dict(duration=float(dur), perc_ratio=round(perc_ratio, 3), onset_rate=round(onset_rate, 2),
                centroid=round(centroid), flatness=round(flatness, 4), tempo=round(tempo, 1),
                tempo_var=round(tempo_var, 3))


def suggest(f: dict):
    """Returns (profile, reasons)."""
    why = []
    if f["onset_rate"] < 1.3 and f["perc_ratio"] < 0.35:
        why.append(f"very few drums and events per second ({f['onset_rate']})")
        return "ambient", why
    if f["onset_rate"] < 3.0 and f["perc_ratio"] < 0.35:
        why.append(f"calm event rate ({f['onset_rate']}/s) and few drums ({f['perc_ratio']:.0%})")
        return "classic", why
    if f["perc_ratio"] >= 0.50 and f["centroid"] < 2300:
        why.append(f"many drums ({f['perc_ratio']:.0%}) and a dark timbre")
        return "rap", why
    if f["onset_rate"] >= 5.0 and f["centroid"] >= 2600 and f["perc_ratio"] < 0.45:
        why.append(f"many fast notes ({f['onset_rate']}/s) and a bright timbre")
        return "chip", why
    if f["perc_ratio"] >= 0.45:
        why.append(f"noticeable beat ({f['perc_ratio']:.0%}) and a bright timbre")
        return "electro", why
    why.append("medium density and a moderate beat")
    return "pop", why


if __name__ == "__main__":
    f = analyze(sys.argv[1])
    prof, why = suggest(f)
    res = dict(features=f, profile=prof, reasons=why,
               notes=(["The tempo drifts noticeably: a tempo map would help (not implemented yet)."] if f["tempo_var"] > 0.12 else []))
    print("Features:", f)
    print("Suggested profile:", prof, "-", "; ".join(why))
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False)
