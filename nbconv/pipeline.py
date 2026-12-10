"""mp3 -> (stems) -> notes -> cleanup -> quantization -> .mid / .nbs / score.json / report."""
import argparse, json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
from mnb import score as S, export as E, transcribe as T, separate as SP


def main():
    ap = argparse.ArgumentParser(description="mp3 -> .mid/.nbs for Minecraft note blocks")
    ap.add_argument("audio", help="path to an mp3/wav")
    ap.add_argument("--out", default=None, help="output folder (default out/<name>)")
    ap.add_argument("--model", default="htdemucs_6s", help="htdemucs_6s (6 stems) or htdemucs (4)")
    ap.add_argument("--no-separate", action="store_true", help="do not separate (chiptune): the whole track as one stem")
    ap.add_argument("--drums-from-mix", action="store_true", help="with --no-separate, look for drum hits in the mix itself")
    ap.add_argument("--vocals", action="store_true", help="include vocals as a melody")
    ap.add_argument("--tps", type=float, default=10.0, help="grid ticks per second (10 = redstone tick)")
    ap.add_argument("--stretch", default="auto", help="global time stretch: a number or auto")
    ap.add_argument("--min-vel", type=float, default=0.15)
    ap.add_argument("--sustain", type=int, default=0,
                    help="repeat long notes every N ticks (0 = off; try 4)")
    ap.add_argument("--vocal-inst", default=None, choices=list(S.INSTRUMENTS),
                    help="one instrument for all vocals (by default vocals are split by register: bass, trombone, horn, flute)")
    ap.add_argument("--inst", action="append", metavar="STEM=INSTRUMENT",
                    help="instrument of a stem, e.g. --inst other=trumpet (may be repeated)")
    ap.add_argument("--allow", default=None, metavar="LIST",
                    help="allowed instruments, comma-separated (the rest are replaced by the nearest by range); drums: drum36,drum38,drum42")
    ap.add_argument("--palette", choices=["rich", "classic"], default="rich",
                    help="rich - many instruments by role and pitch (default); classic - 1-2 per stem")
    ap.add_argument("--fast", action="store_true",
                    help="keep fast short notes (arpeggios, fast entrances)")
    ap.add_argument("--poly", type=int, default=None,
                    help="max simultaneous notes per stem (default: bass 1, piano 3, guitar 2, other 2)")
    args = ap.parse_args()

    if args.poly:
        for k in S.MAX_POLY:
            S.MAX_POLY[k] = args.poly if k != "bass" else min(args.poly, 2)
    if args.vocal_inst:
        S.apply_inst([f"vocals={args.vocal_inst}"])
    S.PALETTE = args.palette
    S.apply_inst(args.inst)
    S.set_allowed(args.allow)
    min_len = 40 if args.fast else None
    clean_kw = dict(min_dur=0.03, cluster=0.015) if args.fast else {}

    src = Path(args.audio)
    out = Path(args.out) if args.out else Path("out") / src.stem
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)

    wav = work / f"{src.stem}.wav"
    if not wav.exists():
        print("Converting to wav...")
        SP.to_wav(src, wav)

    notes = []
    if args.no_separate:
        print("Recognizing the whole mix (no separation)...")
        notes += T.transcribe_bp(wav, "mix", work, min_len)
        if args.drums_from_mix:
            notes += T.detect_drums(wav)
    else:
        stems = SP.run_demucs(wav, work / "stems", args.model) if not (work / "stems" / args.model / wav.stem).exists() \
            else {p.stem: p for p in (work / "stems" / args.model / wav.stem).glob("*.wav")}
        for name, path in stems.items():
            if name == "drums":
                print("Drums...")
                notes += T.detect_drums(path)
            elif name == "vocals" and not args.vocals:
                print("Vocals skipped (enable with --vocals)")
            else:
                print(f"Recognizing: {name}...")
                notes += T.transcribe_bp(path, name, work, min_len)

    print(f"Notes recognized: {len(notes)}")
    notes_raw = notes
    notes = S.clean(notes, min_vel=args.min_vel, **clean_kw)
    print(f"After cleanup: {len(notes)}")
    S.save_json(notes, str(out / "score.json"))
    E.write_midi(notes, str(out / f"{src.stem}.mid"))

    stretch = S.best_stretch(notes, args.tps) if args.stretch == "auto" else float(args.stretch)
    q, st = S.quantize(notes, args.tps, stretch, args.sustain)
    E.write_nbs(q, str(out / f"{src.stem}.nbs"), args.tps, src.stem)

    with open(out / "report.txt", "w", encoding="utf-8") as f:
        f.write(f"Grid: {args.tps} ticks/s; time stretch: x{stretch:.4f} "
                f"(>1 = faster than the original)\n")
        for k, v in st.items():
            if k == "instruments":
                f.write("instruments: " + ", ".join(f"{a} {b}" for a, b in sorted(v.items(), key=lambda kv: -kv[1])) + "\n")
            else:
                f.write(f"{k}: {v:.1f}\n" if isinstance(v, float) else f"{k}: {v}\n")
    from collections import Counter
    summ = dict(raw=len(notes_raw), cleaned=len(notes), per_stem=dict(Counter(n.stem for n in notes)),
                stretch=stretch, instruments=st["instruments"], mean_err_ms=st["mean_err_ms"])
    (out / "recognize_summary.json").write_text(json.dumps(summ, ensure_ascii=False), encoding="utf-8")
    print(open(out / "report.txt", encoding="utf-8").read())
    print(f"Done: {out}")


if __name__ == "__main__":
    main()
