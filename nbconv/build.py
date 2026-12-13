"""score.json -> redstone block map: .litematic schematic, graphical map.html, check."""
import argparse, json, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
from mnb import score as S, redstone as R, layout as L, verify as V, schem, mapview


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("score", help="out\\<track>\\score.json")
    ap.add_argument("--stretch", default="auto")
    ap.add_argument("--sustain", type=float, default=0, help="repeat long notes every N redstone ticks (0 = off); in the beta scheme the step is 0.5 (= every game tick)")
    ap.add_argument("--inst", action="append", metavar="STEM=INSTRUMENT",
                    help="instrument of a stem, e.g. --inst other=trumpet (may be repeated)")
    ap.add_argument("--palette", choices=["rich", "classic"], default="rich",
                    help="rich - many instruments by role and pitch (default); classic - 1-2 per stem")
    ap.add_argument("--allow", default=None, metavar="LIST",
                    help="allowed instruments, comma-separated (the rest are replaced by the nearest by range); drums: drum36,drum38,drum42")
    ap.add_argument("--max-lanes", type=int, default=5,
                    help="floors with lanes; at most 11 (listener on top or bottom) or 22 (cart-mid: 11 above and 11 below the minecart)")
    ap.add_argument("--width", type=int, default=None, help="snake width in blocks (row length); default 100, 10 for the minecart")
    ap.add_argument("--mode", choices=list(L.MODES), default="snake",
                    help="snake - start with a button; cart-top / cart-mid / cart-bottom - minecart track above/between/below the lane floors")
    ap.add_argument("--cart-gap", type=int, default=None, help="blocks from the detector rail to the first powered rails (calculated by default)")
    ap.add_argument("--cart-trim", type=float, default=0.97,
                    help="speed correction (tested: 0.97). The minecart lags behind the sound -> raise (1.01, 1.02), runs ahead -> lower (0.99)")
    ap.add_argument("--beta", action="store_true",
                    help="BETA: 20 ticks/s scheme - every second lane is shifted by 1 game tick (pulse injector + receivers with scaffolding/observers)")
    ap.add_argument("--cart-shift", type=float, default=3.0,
                    help="keep the minecart this many blocks BEHIND the sound (tested: 3)")
    a = ap.parse_args()
    S.PALETTE = a.palette
    S.apply_inst(a.inst)
    S.set_allowed(a.allow)
    path = Path(a.score); out = path.parent; name = out.name
    notes = S.load_json(str(path))
    tps = 20.0 if a.beta else 10.0
    stretch = S.best_stretch(notes, tps) if a.stretch == "auto" else float(a.stretch)
    unit = 2 if a.beta else 1                                      # --sustain is in redstone ticks (0.1 s); beta grid = game ticks
    sus = int(round(a.sustain * unit + 1e-9))
    if a.sustain > 0:
        sus = max(1, sus)
    if not a.beta and abs(a.sustain - round(a.sustain)) > 1e-9:
        print(f"Repeat step {a.sustain} is rounded to {sus} redstone ticks (steps of 0.5 only in the BETA scheme).")
    q, st = S.quantize(notes, tps, stretch, sus)
    cap = 22 if a.mode == "cart-mid" else 11
    if a.max_lanes > cap:
        print(f"Max floors limited to {cap} for this mode (note blocks are heard up to 48 blocks = 12 floors from the listener).")
    paired = a.mode == "cart-mid" and not a.beta
    ml = max(1, min(cap, a.max_lanes))
    if paired and ml % 2:
        print(f"Minecart between the floors: lanes come in mirrored pairs (above + below the minecart), {ml} -> {ml - 1 if ml > 1 else 2}.")
    if a.beta:
        print(f"BETA scheme (20 ticks/s): lanes come in pairs (normal + shifted by 1 game tick) for every loudness level; {ml} -> {2 * max(1, ml // 2)} lanes." + (" Minecart between the floors: normal lanes above the track, shifted lanes below it." if a.mode == "cart-mid" else ""))
    p = R.plan(q, ml, paired, a.beta)
    names = {"drums": "drums"}
    print("Instruments (hits):", ", ".join(f"{k} {v}" for k, v in sorted(st["instruments"].items(), key=lambda kv: -kv[1])))
    print(f"Stretch x{stretch:.4f}, mean snapping error {st['mean_err_ms']:.1f} ms")
    print(R.report(p))
    width = a.width if a.width else (100 if a.mode == "snake" else 10)
    lay = L.build(p, width, a.mode, a.cart_gap, a.cart_trim, a.cart_shift, a.beta)
    if a.mode != "snake":
        print(f"Minecart mode: {a.mode}; floors {lay.levels} (minecart track on floor {lay.cart_level + 1}); "
              f"row length {lay.width}; powered rails {lay.cart['boosters']}; detector {lay.cart['gap']} blocks before the first.")
        if True:
            print(f"  Powered rails placed by the minecart model: {lay.cart['boosters']} (trim {lay.cart['trim']}, shift {lay.cart['shift']} blocks); "
                  f"expected deviation of the minecart from the planned position: {lay.cart['model_err_min']} to {lay.cart['model_err_max']} blocks (+ = ahead).")
            if not 7 <= lay.width <= 20:
                print(f"  ! Row length {lay.width}: the model minecart cannot keep this speed well; 10 is the tested value.")
    print("\nModel check...")
    v = V.verify(lay)
    print(f"  note blocks checked: {v['notes']}; trigger errors: {v['bad_count']}; timing errors: {v['bad_time']}; "
          f"max dust run: {v['max_dust_run']} (up to 14 is allowed)")
    for s in v["issues"][:10]:
        print("  !", s)
    print("  RESULT:", "all correct" if v["ok"] else "PROBLEMS FOUND, do not build this schematic")
    info = schem.save_litematic(lay, str(out / f"{name}.litematic"), name)
    mapview.make_map(lay, str(out / "map.html"), lay.levels)
    (out / "redstone_report.txt").write_text(R.report(p), encoding="utf-8")
    x, y, z = info["size"]
    summary = dict(ok=bool(v["ok"]), issues=v["issues"][:10], notes=p.stats["note_blocks"], lanes=len(p.lanes),
                   repeaters=p.stats["repeaters"], cells=p.stats["cells"], size=[x, y, z], lead_s=lay.lead / (20 if a.beta else 10), beta=bool(a.beta),
                   seconds=p.stats["seconds"], dropped=p.dropped, instruments=st["instruments"], stretch=stretch,
                   mean_err_ms=st["mean_err_ms"], mode=a.mode, cart=lay.cart, materials=dict(p.stats["materials"]), name=name,
                   litematic=f"{name}.litematic", nbs=f"{name}.nbs" if (out / f"{name}.nbs").exists() else None)
    (out / "build_summary.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
    print(f"\nSchematic: size {x}x{y}x{z} (X x Y x Z), total start delay {lay.lead / (20 if a.beta else 10):.1f} s")
    print(f"Written to {out}: {name}.litematic, map.html")
    print("Lanes are stacked in floors (4 blocks apart in height), all play from one spot.")
    if a.mode == "snake":
        print("The start button is at the beginning of the start staircase, top left (green square on the map); press it once.")
    else:
        print("Sit in the minecart on the start powered rail by the wall and press the button on the wall (green square on the map).")
        print("The detector rail starts the melody; at the end of the track the activator rail ejects the player onto the stone block at the side.")


if __name__ == "__main__":
    main()
