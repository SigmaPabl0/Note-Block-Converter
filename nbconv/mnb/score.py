"""Internal score format, instrument table, cleanup and quantization."""
from __future__ import annotations
import json
from collections import Counter
from dataclasses import dataclass, asdict
from typing import Dict, Iterable, List, Tuple

# --- Note blocks -----------------------------------------------------------
# lo = MIDI number of the note at block value 0 (0..24 clicks); C4 = 60, F#3 = 54.
# Ranges are taken from the wiki [to verify in the game]. Brass instruments were not added:
# their ranges are unknown, we will add them after calibration.
@dataclass(frozen=True)
class Inst:
    nbs_id: int      # instrument number in the .nbs format
    lo: int          # MIDI number at value 0
    block: str       # block under the note block
    label: str       # display name


INSTRUMENTS: Dict[str, Inst] = {
    "harp":     Inst(0, 54, "dirt", "Piano"),
    "bass":     Inst(1, 30, "planks", "Bass guitar"),
    "guitar":   Inst(5, 42, "wool", "Guitar"),
    "flute":    Inst(6, 66, "clay", "Flute"),  # F#4-F#6: verified by ear (12 clicks = piano at 24)
    "bell":     Inst(7, 78, "gold block", "Bells"),
    "chime":    Inst(8, 78, "packed ice", "Chimes"),
    "xylophone": Inst(9, 78, "bone block", "Xylophone"),
    "iron_xylophone": Inst(10, 54, "iron block", "Vibraphone"),
    "cow_bell": Inst(11, 66, "soul sand", "Cow bell"),
    "didgeridoo": Inst(12, 30, "pumpkin", "Didgeridoo"),
    "bit":      Inst(13, 54, "emerald block", "8-bit"),
    "banjo":    Inst(14, 54, "hay bale", "Banjo"),
    "pling":    Inst(15, 54, "glowstone", "Electric piano"),
    # Brass instruments (Java 26.1+). Ranges measured from the game 26.2 sounds (calibrate.bat).
    # These instruments do not exist in .nbs: nbs_id is a replacement with the same range, for previewing only.
    "trumpet":           Inst(0, 54, "waxed copper block", "Trumpet"),
    "trumpet_exposed":   Inst(15, 54, "waxed exposed copper block", "Horn"),
    "trumpet_weathered": Inst(5, 42, "waxed weathered copper block", "Trombone"),
    "trumpet_oxidized":  Inst(5, 42, "waxed oxidized copper block", "Tuba"),
}

# Drums: GM code -> (id in .nbs, block under the note block, name, default block value)
DRUMS = {
    36: (2, "cobblestone", "Bass drum (kick)", 12),
    38: (3, "sand", "Snare drum", 12),
    42: (4, "glass", "Sticks (hi-hat)", 12),
}

# Which instruments we prefer for each stem (in order).
PREFERRED: Dict[str, List[str]] = {
    "bass":   ["bass", "didgeridoo"],
    "piano":  ["harp", "iron_xylophone", "bell"],
    "guitar": ["guitar", "banjo"],
    "other":  ["pling", "harp", "bit"],
    "vocals": ["flute"],
    "mix":    ["harp", "pling", "bit"],
}
# For these stems only the first instrument of the list is used (we shift octaves but do not change the timbre).
STRICT_STEMS = set()   # stems where only the first instrument of the list is used (none at the moment)
# How many simultaneous notes are kept per stem (polyphony limit).
MAX_POLY = {"bass": 1, "piano": 3, "guitar": 2, "other": 2, "vocals": 1, "mix": 3}
# General MIDI programs for previewing the .mid
GM_PROGRAM = {"bass": 33, "piano": 0, "guitar": 25, "other": 80, "vocals": 73, "mix": 0}


PALETTE = "rich"      # rich - instruments by role and pitch; classic - one or two per stem
OVERRIDDEN = set()    # stems whose instrument was set by hand (--inst)


def _rich(n, top: bool):
    """List of suitable instruments for a note: by stem, pitch, duration (long notes - sustained
    timbres, short ones - plucked and percussive) and role (top voice = melody). Order = preference."""
    p, long_ = n.pitch, n.dur >= 0.5
    st = n.stem
    if st == "vocals":      # voice: instrument by register, so a low voice does not fly up by octaves
        if p < 42:
            return ["bass", "didgeridoo"]
        if p < 54:
            return ["trumpet_weathered", "trumpet_oxidized"]
        if p < 66:
            return ["trumpet_exposed", "trumpet"]
        if p <= 90:
            return ["flute", "bell"]
        return ["bell", "chime", "xylophone"]
    if st == "bass":
        if long_ and p <= 54:
            return ["didgeridoo", "bass"]
        return ["bass", "trumpet_oxidized", "trumpet_weathered"]
    if st == "guitar":
        return ["guitar", "banjo", "xylophone"]
    if st == "piano":
        if p < 42:
            return ["bass", "guitar"]
        if p < 54:
            return ["guitar", "harp"]
        if p <= 78:
            return ["iron_xylophone", "harp"] if top else ["harp", "banjo"]
        if top:
            return ["chime", "bell", "xylophone"]
        return ["bell", "chime", "xylophone"] if long_ else ["xylophone", "bell", "chime"]
    # other / mix / everything else (synthesizers, mix)
    if p < 54:
        return ["trumpet_oxidized", "trumpet_weathered"] if long_ else ["guitar", "trumpet_weathered"]
    if p <= 78:
        if top:
            return ["trumpet", "trumpet_exposed"] if long_ else ["bit", "pling"]
        return ["trumpet_exposed", "pling"] if long_ else ["pling", "harp"]
    return ["flute", "bell", "chime", "xylophone"]


ALLOWED = None        # None - all instruments allowed; otherwise a set of allowed INSTRUMENTS keys
DRUMS_ON = None        # None - all drums; otherwise a set of allowed codes (36/38/42)
DRUM_KEYS = {"drum36": 36, "drum38": 38, "drum42": 42}
_FILT: Dict[tuple, List[str]] = {}


def set_allowed(spec):
    """Limit the set of instruments: 'harp,bass,drum36,...'. A removed instrument is replaced by the nearest by range
    of those that remain. If no melodic one is selected there is no restriction. Drums: drum36 kick, drum38 snare, drum42 hi-hat."""
    global ALLOWED, DRUMS_ON
    _FILT.clear()
    if not spec:
        return
    keys = [k.strip() for k in str(spec).split(",") if k.strip()]
    bad = [k for k in keys if k not in INSTRUMENTS and k not in DRUM_KEYS]
    if bad:
        raise SystemExit(f"Unknown instrument {bad}. Available: {', '.join(list(INSTRUMENTS) + list(DRUM_KEYS))}")
    pit = {k for k in keys if k in INSTRUMENTS}
    dr = {DRUM_KEYS[k] for k in keys if k in DRUM_KEYS}
    ALLOWED = pit if pit and len(pit) < len(INSTRUMENTS) else None
    DRUMS_ON = dr if len(dr) < len(DRUM_KEYS) else None


def _filter_allowed(prefs: List[str]) -> List[str]:
    """Remove the disallowed instruments; append all allowed ones at the end by closeness of range to the first removed one
    (assign looks at the octave shift first, so the note is taken by the nearest instrument by range)."""
    if ALLOWED is None:
        return prefs
    key = tuple(prefs)
    r = _FILT.get(key)
    if r is None:
        keep = [p for p in prefs if p in ALLOWED]
        if len(keep) == len(prefs):
            r = list(prefs)
        else:
            ref = INSTRUMENTS[next(p for p in prefs if p not in ALLOWED)].lo
            order = list(INSTRUMENTS)
            rest = sorted((k for k in ALLOWED if k not in keep), key=lambda k: (abs(INSTRUMENTS[k].lo - ref), order.index(k)))
            r = keep + rest
        _FILT[key] = r
    return r


def pick_prefs(n, top: bool) -> List[str]:
    stem = n.stem
    if stem in STRICT_STEMS:
        r = PREFERRED.get(stem, ["flute"])[:1]
    elif stem in OVERRIDDEN or PALETTE != "rich":
        r = PREFERRED.get(stem, PREFERRED["other"])
    else:
        r = _rich(n, top)
    return _filter_allowed(r)


def _top_ids(notes, cluster: float = 0.03):
    """The "top" note of every chord of a stem (the highest within cluster seconds) is the melody."""
    tops = set()
    by: Dict[str, List[Note]] = {}
    for n in notes:
        if n.stem != "drums":
            by.setdefault(n.stem, []).append(n)
    for lst in by.values():
        lst.sort(key=lambda n: n.t)
        i = 0
        while i < len(lst):
            j = i
            while j + 1 < len(lst) and lst[j + 1].t - lst[i].t < cluster:
                j += 1
            tops.add(id(max(lst[i:j + 1], key=lambda n: n.pitch)))
            i = j + 1
    return tops


def apply_inst(specs):
    """Override the instruments of stems: ['other=trumpet', 'guitar=banjo,guitar'].
    For a stem the first of the list is used, the rest are fallbacks when a note does not fit the range."""
    for sp in specs or []:
        stem, _, names = sp.partition("=")
        lst = [n.strip() for n in names.split(",") if n.strip()]
        if stem not in PREFERRED:
            raise SystemExit(f"Unknown stem '{stem}'. Available: {', '.join(PREFERRED)}")
        bad = [n for n in lst if n not in INSTRUMENTS]
        if not lst or bad:
            raise SystemExit(f"Unknown instrument {bad or names!r}. Available: {', '.join(INSTRUMENTS)}")
        PREFERRED[stem] = lst
        OVERRIDDEN.add(stem)


@dataclass
class Note:
    t: float        # start, seconds (in the source mp3)
    dur: float      # duration, seconds
    pitch: int      # MIDI (for drums: 36/38/42)
    vel: float      # 0..1
    stem: str       # bass / piano / guitar / other / vocals / mix / drums


@dataclass
class Assigned:
    inst: str       # key in INSTRUMENTS
    value: int      # 0..24 (number of clicks)
    octave_shift: int  # by how many octaves the note was shifted to fit the range


def assign(pitch: int, preferred: List[str]) -> Assigned:
    """Pick an instrument and a block value; when out of range, shift by octaves.
    The variant with the smallest shift wins; on a tie - the more preferred instrument."""
    best = None
    for rank, name in enumerate(preferred):
        lo = INSTRUMENTS[name].lo
        for k in range(-5, 6):
            p = pitch + 12 * k
            if lo <= p <= lo + 24:
                cand = (abs(k), rank, name, p - lo, k)
                if best is None or cand[:2] < best[:2]:
                    best = cand
    _, _, name, value, k = best
    return Assigned(name, value, k)


# --- Cleanup ----------------------------------------------------------------
def clean(notes: Iterable[Note], min_vel: float = 0.15, min_dur: float = 0.06,
          cluster: float = 0.03) -> List[Note]:
    """Remove quiet and short notes, equal pitches within one cluster and excess polyphony."""
    out: List[Note] = []
    by_stem: Dict[str, List[Note]] = {}
    for n in notes:
        by_stem.setdefault(n.stem, []).append(n)
    for stem, lst in by_stem.items():
        if stem == "drums":
            out.extend(n for n in lst if n.vel >= min_vel * 0.5)
            continue
        lst = [n for n in lst if n.vel >= min_vel and n.dur >= min_dur]
        lst.sort(key=lambda n: n.t)
        poly = MAX_POLY.get(stem, 2)
        i = 0
        while i < len(lst):
            j = i
            while j + 1 < len(lst) and lst[j + 1].t - lst[i].t < cluster:
                j += 1
            group: Dict[int, Note] = {}
            for n in lst[i:j + 1]:
                if n.pitch not in group or n.vel > group[n.pitch].vel:
                    group[n.pitch] = n
            out.extend(sorted(group.values(), key=lambda n: -n.vel)[:poly])
            i = j + 1
    out.sort(key=lambda n: (n.t, n.stem, n.pitch))
    return out


# --- Quantization ------------------------------------------------------------
@dataclass
class QNote:
    tick: int
    note: Note
    a: Assigned | None
    drum: Tuple[int, str, str, int] | None


def quantize(notes: List[Note], tps: float = 10.0, stretch: float = 1.0, sustain: int = 0):
    """Snap notes to a grid of tps ticks per second; stretch is the global time stretch
    (stretch>1 speeds the track up). sustain - if >0, long notes are repeated every sustain ticks
    while they sound (a note block cannot sustain a note). Returns (notes, error statistics)."""
    q: Dict[Tuple[int, str, int], QNote] = {}
    errs: List[float] = []
    tops = _top_ids(notes)
    for n in notes:
        tick = max(0, int(round(n.t / stretch * tps)))
        if n.stem == "drums":
            if DRUMS_ON is not None and n.pitch not in DRUMS_ON:
                continue
            key = (tick, "drums", n.pitch)
            drum, a = DRUMS[n.pitch], None
        else:
            a = assign(n.pitch, pick_prefs(n, id(n) in tops))
            key = (tick, n.stem, n.pitch)
            drum = None
        if key in q and q[key].note.vel >= n.vel:
            continue
        q[key] = QNote(tick, n, a, drum)
        errs.append(abs(tick / tps * stretch - n.t))
        if sustain > 0 and drum is None:
            end = int(round((n.t + n.dur) / stretch * tps))
            tk = tick + sustain
            while tk <= end - sustain // 2 and tk - tick <= 400:
                k2 = (tk, n.stem, n.pitch)
                if k2 not in q:
                    q[k2] = QNote(tk, n, a, None)
                tk += sustain
    res = sorted(q.values(), key=lambda x: (x.tick, x.note.stem, x.note.pitch))
    stats = {
        "notes_in": len(notes), "notes_out": len(res),
        "mean_err_ms": 1000 * sum(errs) / len(errs) if errs else 0.0,
        "max_err_ms": 1000 * max(errs) if errs else 0.0,
        "shifted_octaves": sum(1 for x in res if x.a and x.a.octave_shift),
        "instruments": dict(Counter(("drums" if x.drum else x.a.inst) for x in res)),
    }
    return res, stats


def best_stretch(notes: List[Note], tps: float = 10.0, lo: float = 0.9, hi: float = 1.1,
                 steps: int = 201) -> float:
    """Pick the global stretch that minimizes the grid snapping error (simple brute force)."""
    ts = [n.t for n in notes]
    if not ts:
        return 1.0
    best, best_err = 1.0, float("inf")
    for i in range(steps):
        s = lo + (hi - lo) * i / (steps - 1)
        e = 0.0
        for t in ts:
            x = t / s * tps
            e += abs(x - round(x))  # error in fractions of a tick: independent of the grid scale
        if e < best_err:
            best, best_err = s, e
    return best


def save_json(notes: List[Note], path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump([asdict(n) for n in notes], f, ensure_ascii=False, indent=0)


def load_json(path: str) -> List[Note]:
    with open(path, encoding="utf-8") as f:
        return [Note(**d) for d in json.load(f)]
