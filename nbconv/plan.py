"""score.json -> redstone build plan: report and text instructions."""
import argparse, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
from mnb import score as S, redstone as R


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("score", help="out\\<track>\\score.json")
    ap.add_argument("--stretch", default="auto")
    ap.add_argument("--sustain", type=int, default=0, help="repeat long notes every N ticks (0 = off)")
    ap.add_argument("--inst", action="append", metavar="STEM=INSTRUMENT",
                    help="instrument of a stem, e.g. --inst other=trumpet (may be repeated)")
    ap.add_argument("--palette", choices=["rich", "classic"], default="rich",
                    help="rich - many instruments by role and pitch (default); classic - 1-2 per stem")
    ap.add_argument("--max-lanes", type=int, default=5, help="max parallel lanes")
    a = ap.parse_args()
    S.PALETTE = a.palette
    S.apply_inst(a.inst)
    path = Path(a.score)
    notes = S.load_json(str(path))
    stretch = S.best_stretch(notes, 10.0) if a.stretch == "auto" else float(a.stretch)
    q, st = S.quantize(notes, 10.0, stretch, a.sustain)   # redstone: the grid is only 10 ticks/s
    p = R.plan(q, a.max_lanes)
    rep = f"Time stretch x{stretch:.4f}; mean snapping error {st['mean_err_ms']:.1f} ms\n" + R.report(p)
    (path.parent / "redstone_report.txt").write_text(rep, encoding="utf-8")
    (path.parent / "redstone_instructions.txt").write_text(R.instructions(p), encoding="utf-8")
    print(rep)
    print(f"\nWritten: {path.parent / 'redstone_report.txt'}\n         {path.parent / 'redstone_instructions.txt'}")


if __name__ == "__main__":
    main()
