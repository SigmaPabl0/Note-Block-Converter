"""Check of the pipeline parts that need no models: synthetic data."""
import sys, tempfile, random
from pathlib import Path
import numpy as np, soundfile as sf, mido, pynbs
sys.stdout.reconfigure(encoding="utf-8")
from mnb import score as S, export as E, transcribe as T

def check(c, msg):
    print(("OK   " if c else "FAIL ") + msg); assert c

# 1. instrument/octave selection
a = S.assign(60, ["harp"]); check((a.inst, a.value, a.octave_shift) == ("harp", 6, 0), "C4 on piano -> 6 clicks")
a = S.assign(28, ["bass"]); check(a.octave_shift == 1 and a.value == 10, "E1 below the bass range -> +1 octave")
a = S.assign(100, ["harp", "bell"]); check(a.inst == "bell" and a.octave_shift == 0, "E7 -> bells without a shift")

# 2. quantization and stretch selection: notes on a 0.108 s grid (does not fit 0.1, needs x1.08)
random.seed(1)
notes = [S.Note(t=i * 0.108 + random.uniform(-0.004, 0.004), dur=0.1, pitch=60 + i % 12, vel=0.8, stem="piano") for i in range(200)]
s = S.best_stretch(notes, 10.0)
check(abs(s - 1.08) < 0.01, f"stretch found {s:.3f} (expected ~1.08)")
_, st1 = S.quantize(notes, 10.0, 1.0); _, st2 = S.quantize(notes, 10.0, s)
check(st2["mean_err_ms"] < st1["mean_err_ms"] / 3, f"error {st1['mean_err_ms']:.1f} -> {st2['mean_err_ms']:.1f} ms")

# 3. cleanup
raw = [S.Note(0.0, .2, 60, .9, "piano"), S.Note(0.01, .2, 64, .8, "piano"), S.Note(0.01, .2, 67, .7, "piano"),
       S.Note(0.02, .2, 72, .6, "piano"), S.Note(1.0, .2, 60, .05, "piano"), S.Note(2.0, .01, 60, .9, "piano")]
c = S.clean(raw); check(len(c) == 3, "cleanup: quiet/short removed, polyphony <= 3")

# 4. export and reading back
drums = [S.Note(i * 0.5, .05, p, .9, "drums") for i, p in enumerate([36, 42, 38, 42] * 4)]
allnotes = notes[:40] + drums
q, _ = S.quantize(allnotes, 10.0, 1.0)
with tempfile.TemporaryDirectory() as d:
    E.write_nbs(q, d + "/t.nbs", 10.0, "t"); E.write_midi(allnotes, d + "/t.mid")
    n = pynbs.read(d + "/t.nbs")
    check(len(n.notes) == len(q), f"nbs: {len(n.notes)} notes written and read back")
    check(all(33 <= x.key <= 57 for x in n.notes), "nbs: all keys within the game range 33..57")
    check(len({(x.tick, x.layer) for x in n.notes}) == len(n.notes), "nbs: no two notes in the same layer and tick")
    m = mido.MidiFile(d + "/t.mid"); check(m.length > 5, f"mid is readable, length {m.length:.1f} s")

# 5. drums: synthetic kick / snare / hi-hat
sr = 22050; y = np.zeros(sr * 6); rng = np.random.default_rng(0)
def put(t, sig): i = int(t * sr); y[i:i + len(sig)] += sig[:len(y) - i]
tt = np.arange(int(0.15 * sr)) / sr
kick = np.sin(2 * np.pi * 55 * tt) * np.exp(-tt * 25)
snare = (rng.standard_normal(len(tt)) * 0.5 + np.sin(2 * np.pi * 200 * tt)) * np.exp(-tt * 30)
hat = np.diff(rng.standard_normal(len(tt) + 1)) * np.exp(-tt * 80) * 0.8
plan = [(0.5, kick, 36), (1.0, snare, 38), (1.5, hat, 42), (2.0, kick, 36), (2.5, snare, 38), (3.0, hat, 42)]
for t, sig, _ in plan: put(t, sig)
with tempfile.TemporaryDirectory() as d:
    sf.write(d + "/d.wav", y, sr)
    got = T.detect_drums(Path(d + "/d.wav"))
check(len(got) == 6, f"drums: found {len(got)} of 6")
check([g.pitch for g in got] == [p for *_, p in plan], f"drums: classes {[g.pitch for g in got]}")
# 6. sustain and Cyrillic in the title
long_ = [S.Note(0.0, 2.0, 60, .8, "piano")]
q0, _ = S.quantize(long_, 10.0, 1.0, 0); q4, _ = S.quantize(long_, 10.0, 1.0, 4)
check(len(q0) == 1 and len(q4) >= 4, f"sustain: 1 hit -> {len(q4)} repeats in 2 s")
with tempfile.TemporaryDirectory() as d:
    E.write_nbs(q4, d + "/r.nbs", 10.0, "mzlff & playingtheangel - не создать цветы")
    check(len(pynbs.read(d + "/r.nbs").notes) == len(q4), "nbs: a Cyrillic title does not break writing")
print(E.safe_name("не создать цветы"))
# 7. redstone planner
from mnb import redstone as R
rn = [S.Note(i * 0.1 * (1 + i % 7), .1, 50 + (i * 7) % 40, .8, ["piano", "bass", "guitar"][i % 3]) for i in range(150)]
rn += [S.Note(i * 0.2, .05, [36, 38, 42][i % 3], .9, "drums") for i in range(60)]
rq, _ = S.quantize(rn, 10.0, 1.0)
rp = R.plan(rq, 5)
t_ok = all(sum(sum(c.delays) for c in lane[:k + 1]) == lane[k].tick and all(1 <= d <= 4 for c in lane[:k + 1] for d in c.delays)
           for lane in rp.lanes for k in range(len(lane)))
check(t_ok, "redstone: sum of repeater delays = link tick, delays 1..4")
check(all(len(c.sides) <= 2 and (c.top is None or c.top.block in R.SAFE_TOP) for l in rp.lanes for c in l),
      "redstone: at most 3 notes per link, only conducting blocks on top")
placed = sum((1 if c.top else 0) + len(c.sides) for l in rp.lanes for c in l)
check(placed + rp.dropped == rp.total_hits, "redstone: every hit is placed or counted as dropped")
# 8a. rich palette: many different instruments, all notes within 0..24
random.seed(9)
pal = [S.Note(i * 0.1, random.choice([0.1, 0.8]), random.randint(30, 100), .8, random.choice(["bass", "guitar", "piano", "other", "vocals"])) for i in range(600)]
pq, ps = S.quantize(pal, 10.0, 1.0)
check(all(0 <= x.a.value <= 24 for x in pq if x.a), "palette: all block values within 0..24")
used = set(ps["instruments"])
check(len(used) >= 12, f"palette: {len(used)} instruments used: {sorted(used)}")
# 8. instrument choice per stem
import copy
old = copy.deepcopy(S.PREFERRED)
S.apply_inst(["other=trumpet", "guitar=trumpet_weathered,banjo"])
qq, _ = S.quantize([S.Note(0.0, .2, 66, .9, "other"), S.Note(0.5, .2, 50, .9, "guitar")], 10.0, 1.0)
check([x.a.inst for x in qq] == ["trumpet", "trumpet_weathered"], "--inst: stems other and guitar play on brass")
S.PREFERRED.clear(); S.PREFERRED.update(old); S.OVERRIDDEN.clear()
# 8b. allowed instruments: a removed one is replaced by the nearest by range
S.set_allowed("harp,bass,drum36")
qq, _ = S.quantize([S.Note(0.0, .2, 60, .9, "piano"), S.Note(0.5, .2, 100, .9, "piano"), S.Note(1.0, .1, 38, .9, "drums")], 10.0, 1.0)
check(all(x.a is None or x.a.inst in ("harp", "bass") for x in qq), "--allow: only allowed instruments are used")
check(len(qq) == 2 and all(x.a for x in qq), "--allow: the disallowed snare drum is gone")
S.set_allowed("trumpet,harp"); S.ALLOWED = {"harp", "bass"}; S._FILT.clear()
S.ALLOWED = None; S.DRUMS_ON = None; S._FILT.clear()
print("\nAll checks passed")

# 9. minecart modes: model check, powered rail step 54
from mnb import layout as LY, verify as VF
random.seed(5)
cn = [S.Note(i * 0.3 + 0.3, .2, 40 + (j * 9 + i) % 50, random.choice([.2, .5, .9]),
             ["piano", "bass", "guitar", "other", "vocals", "piano", "other"][j]) for i in range(120) for j in range(7)]
cq, _ = S.quantize(cn, 10.0, 1.0)
cp = R.plan(cq, 5)
for mode in LY.MODES:
    lay = LY.build(cp, 10, mode)
    v = VF.verify(lay)
    check(v["ok"], f"mode {mode}: the model passes the check ({v['notes']} note blocks)")
    if lay.cart_level >= 0:
        zs = sorted(z for (x, y, z), b in lay.grid.items() if b.kind == "prail" and b.label == "on")
        check(len(zs) >= 2 and lay.cart["model_err_max"] - lay.cart["model_err_min"] < 20,
              f"mode {mode}: {len(zs)} powered rails from the minecart model, error {lay.cart['model_err_min']}..{lay.cart['model_err_max']} blocks")
# 10. volume -> lane: loud ones closer to the listener, overflow moves to neighbouring lanes
lv = [sum(h.vel for c in l for h in ([c.top] if c.top else []) + c.sides) / max(1, sum((1 if c.top else 0) + len(c.sides) for c in l)) for l in cp.lanes]
check(all(a >= b - 1e-9 for a, b in zip(lv, lv[1:])), "lane loudness decreases from the nearest to the farthest: " + ", ".join(f"{v:.2f}" for v in lv))
for mode, top_first in (("snake", True), ("cart-top", True), ("cart-bottom", False)):
    lay = LY.build(cp, 10, mode)
    lvl = {i["lane"]: i["level"] for i in lay.lanes_info}          # plan lane (from 1) -> floor
    ys = [lvl[k] for k in sorted(lvl)]
    check(sorted(lvl) == list(range(1, len(cp.lanes) + 1)), f"mode {mode}: all lane floors are present")
    check(ys == sorted(ys, reverse=top_first), f"mode {mode}: the loudest lane is closest to the listener (floors per lane {ys})")
print("ALL CHECKS PASSED")
