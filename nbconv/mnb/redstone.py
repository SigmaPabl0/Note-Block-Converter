"""Planner of the redstone build.

The "link" module (verified in the game): repeater -> conductor block -> repeater -> ...
The conductor block receives a strong signal from the repeater before it, powers the next repeater
and three neighbouring note blocks: on top (instrument = the conductor block itself) and on the sides (instrument =
the block under a side note block). Repeater delay is 1-4 redstone ticks (= 2-8 game ticks).

The lane is chosen by loudness: the loudest is nearest the listener, quiet ones are farther (see plan()).
Hits that do not fit into a link (3 hits) move to a farther lane, if that is busy - to a nearer one.
"""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from .score import QNote, INSTRUMENTS

# Blocks that reliably conduct a signal, so they can be a conductor with a note block on top.
# Not included: glass, glowstone, packed ice, soul sand (conductivity not verified) -
# such instruments are placed only on the side spots, where only a support block is needed.
SAFE_TOP = {"dirt", "planks", "wool", "clay", "gold block", "bone block", "iron block",
            "pumpkin", "emerald block", "hay bale", "waxed copper block", "waxed exposed copper block",
            "waxed weathered copper block", "waxed oxidized copper block", "cobblestone", "sand"}
FILLER = "stone"   # conductor when there is no note block on top
TICK_OFFSET = 1     # the signal needs at least one repeater before the first block


@dataclass(frozen=True)
class Hit:
    tick: int
    block: str      # block under the note block (instrument)
    value: int      # number of clicks 0..24
    label: str      # instrument name
    vel: float


@dataclass
class Cell:
    tick: int
    delays: List[int]            # repeaters before the block: delays 1..4
    conductor: str
    top: Optional[Hit]
    sides: List[Hit]             # 0..2: left and right along the signal


@dataclass
class Plan:
    lanes: List[List[Cell]]
    total_hits: int
    dropped: int
    stats: Dict
    lane_tiers: List[Tuple[int, int]] = field(default_factory=list)   # per lane: (loudness tier, side 0/1); side is always 0 without pairs
    pairs: bool = False            # True: every tier has two mirrored lanes (minecart between the floors)
    beta: bool = False             # True: 20 ticks/s scheme, odd lanes are shifted by 1 game tick
    lane_shift: List[int] = field(default_factory=list)   # per lane: 0 or 1 game tick (beta only)


def hits_from(q: List[QNote], scale: int = 1) -> List[Hit]:
    best: Dict[Tuple[int, str, int], Hit] = {}
    for x in q:
        if x.drum:
            block, label, value = x.drum[1], x.drum[2], x.drum[3]
        else:
            ins = INSTRUMENTS[x.a.inst]
            block, label, value = ins.block, ins.label, x.a.value
        h = Hit(x.tick + TICK_OFFSET * scale, block, value, label, x.note.vel)
        k = (h.tick, h.block, h.value)
        if k not in best or best[k].vel < h.vel:
            best[k] = h
    return sorted(best.values(), key=lambda h: (h.tick, -h.vel, h.block, h.value))


def split_delay(g: int) -> List[int]:
    return [4] * (g // 4) + ([g % 4] if g % 4 else [])


def vel_tiers(hits: List[Hit], n: int) -> Dict[Hit, int]:
    """Loudness tier of every hit: 0 = the loudest (lane nearest the listener), n-1 = the quietest.
    The borders are loudness quantiles over the whole track (about the same number of hits per tier);
    hits of equal loudness always land in the same tier."""
    if not hits or n <= 1:
        return {h: 0 for h in hits}
    vs = sorted((h.vel for h in hits), reverse=True)
    thr = [vs[min(len(vs) - 1, (j * len(vs)) // n)] for j in range(1, n)]
    return {h: sum(1 for t in thr if h.vel < t) for h in hits}


def _try_put(slot, h: Hit) -> bool:
    """A spot in a link: one top note block (only on a conducting block) and up to two side ones."""
    if h.block in SAFE_TOP and slot["top"] is None:
        slot["top"] = h
        return True
    if len(slot["sides"]) < 2:
        slot["sides"].append(h)
        return True
    return False


def _order_around(t: int, n: int):
    """Order of attempts: its own tier, then the neighbours - farther from the listener first, then nearer,
    then the next pair, and so on."""
    yield t
    for d in range(1, n):
        if t + d < n:
            yield t + d
        if t - d >= 0:
            yield t - d


def plan(q: List[QNote], max_lanes: int = 5, pairs: bool = False, beta: bool = False) -> Plan:
    """Lane 0 is the nearest to the listener (the loudest), then quieter.
    Every hit goes on the lane of its loudness tier. If there is no room there at that tick
    (a link holds 3 hits), the hit moves to a farther lane, and if that is busy too - to a nearer one.
    pairs=True (minecart between the floors): each tier has TWO lanes, one above the listener and one below
    (mirrored); max_lanes // 2 tiers. A hit goes to the less loaded lane of its tier."""
    if beta:
        # BETA: q is quantized to 20 ticks/s (1 game tick). Every loudness tier has two lanes: parity 0 (starts at game tick 0)
        # and parity 1 (shifted by 1 game tick). A hit on an odd game tick goes to the shifted lane of its tier.
        pairs = False
    hits = hits_from(q, 2 if beta else 1)
    by_tick: Dict[int, List[Hit]] = {}
    for h in hits:
        by_tick.setdefault(h.tick, []).append(h)
    nt = max(1, max_lanes // 2) if (pairs or beta) else max(1, max_lanes)      # tiers
    n = nt * 2 if (pairs or beta) else nt                                       # lanes
    if beta:
        # first the position of the sound (parity: normal or shifted lane), then its loudness: the loudness tiers
        # are computed separately inside each parity group, so both groups use all their lanes evenly
        tier = {}
        for par in (0, 1):
            tier.update(vel_tiers([h for h in hits if (h.tick & 1) == par], nt))
    else:
        tier = vel_tiers(hits, nt)
    lane_cells: List[List[Tuple[int, Optional[Hit], List[Hit]]]] = [[] for _ in range(n)]
    load = [0] * n
    dropped = shifted = 0
    for tick in sorted(by_tick):
        slots = [dict(top=None, sides=[]) for _ in range(n)]
        for h in by_tick[tick]:                       # from loud to quiet: quiet ones get what is left
            done = False
            for tk in _order_around(tier[h], nt):
                ks = [2 * tk + (h.tick & 1)] if beta else ([2 * tk, 2 * tk + 1] if pairs else [tk])
                if pairs and load[ks[1]] < load[ks[0]]:
                    ks.reverse()                      # the less loaded lane of the pair first
                for k in ks:
                    if _try_put(slots[k], h):
                        shifted += (tk != tier[h])
                        load[k] += 1
                        done = True
                        break
                if done:
                    break
            if not done:
                dropped += 1                          # all lanes are busy: the quietest is lost
        for k, sl in enumerate(slots):
            if sl["top"] or sl["sides"]:
                lane_cells[k].append((tick, sl["top"], sl["sides"]))
    lanes: List[List[Cell]] = []
    lane_tiers: List[Tuple[int, int]] = []
    lane_shift: List[int] = []
    for k, lc in enumerate(lane_cells):
        if not lc:
            continue
        lane_tiers.append((k // 2, k % 2) if (pairs or beta) else (k, 0))
        lane_shift.append(k % 2 if beta else 0)
        prev, cells = 0, []
        for tick, top, sides in lc:
            rt = tick // 2 if beta else tick          # cells are in redstone ticks; the parity is the lane's shift
            cells.append(Cell(rt, split_delay(rt - prev), top.block if top else FILLER, top, sides))
            prev = rt
        lanes.append(cells)

    mats: Counter = Counter()
    notes = repeaters = conductors = 0
    lane_len = []
    for cells in lanes:
        ln = 0
        for c in cells:
            repeaters += len(c.delays)
            conductors += 1
            mats[c.conductor] += 1
            for h in ([c.top] if c.top else []) + c.sides:
                notes += 1
            for h in c.sides:
                mats[h.block] += 1
            ln += len(c.delays) + 1
        lane_len.append(ln)
    last = max((c.tick for cells in lanes for c in cells), default=0)
    stats = dict(lanes=len(lanes), cells=conductors, repeaters=repeaters, note_blocks=notes,
                 materials=mats, lane_length=lane_len, last_tick=last,
                 seconds=last / 10.0, width=3 * len(lanes) + 1, shifted=shifted,
                 lane_hits=[sum((1 if c.top else 0) + len(c.sides) for c in cells) for cells in lanes])
    return Plan(lanes, len(hits), dropped, stats, lane_tiers, pairs, beta, lane_shift)


# --- Text output --------------------------------------------------------
def _mmss(tick: int) -> str:
    s = tick / 10.0
    return f"{int(s // 60)}:{s % 60:04.1f}"


def report(p: Plan) -> str:
    s = p.stats
    L = [f"Lanes: {s['lanes']} (build width about {s['width']} blocks)",
         f"Duration: {s['seconds']:.1f} s ({s['last_tick']} redstone ticks)",
         f"Note blocks: {s['note_blocks']}; conductor blocks: {s['cells']}; repeaters: {s['repeaters']}",
         f"Lane lengths in blocks: {', '.join(map(str, s['lane_length']))}",
         f"Hits per lane (from the lane nearest the listener, the loudest, to the farthest, the quietest): {', '.join(map(str, s['lane_hits']))}",
         f"Hits in the plan: {p.total_hits}; moved to a neighbouring lane for lack of room: {s['shifted']}; did not fit at all: {p.dropped}",
         "", "Materials (conductor blocks and support blocks under the side note blocks):"]
    for name, n in s["materials"].most_common():
        L.append(f"  {name}: {n}")
    L.append(f"  note blocks: {s['note_blocks']}, repeaters: {s['repeaters']}")
    return "\n".join(L)


def instructions(p: Plan) -> str:
    out = ["INSTRUCTIONS: redstone line",
           "Each lane is a row at floor level: repeaters face along the signal, conductor blocks sit between them.",
           "All lanes start at the same time: the first repeaters are powered from a shared dust bus (zero delay).",
           "Note blocks: on TOP of the conductor (instrument = conductor material) and on the SIDES (left/right along the signal);",
           "under a side note block lies the instrument block, above any note block - air.", ""]
    for i, cells in enumerate(p.lanes, 1):
        out.append(f"=== Lane {i} ({len(cells)} links) ===")
        mark = 0
        for n, c in enumerate(cells, 1):
            if c.tick // 600 > mark:
                mark = c.tick // 600
                out.append(f"--- mark {mark}:00 ---")
            d = "+".join(map(str, c.delays))
            line = f"Link {n} ({_mmss(c.tick)}): repeaters {d} (delays in ticks) -> conductor: {c.conductor}"
            if c.top:
                line += f"; top: {c.top.label}, {c.top.value} clicks"
            for side, h in zip(("left", "right"), c.sides):
                line += f"; {side}: support {h.block}, {h.label}, {h.value} clicks"
            out.append(line)
        out.append("")
    return "\n".join(out)
