"""Block map of the redstone build: lanes stacked in FLOORS with an identical pattern.

All lanes follow the same snake: tick T lies in cell number 2*T along the path
(1 tick = 2 cells), so at any moment all instruments play from one place, and the lanes
differ only in height (floor = 4 blocks). Long pauses are filled with redstone dust
(zero delay) between repeaters, so position and time stay consistent.

Floor k: support at y=4k, the line (repeaters, conductors, dust, side note blocks) at y=4k+1,
top note blocks at y=4k+2, air above them.
Start: button -> dust staircase going up (a repeater on every floor) -> a branch to the floor
(equalizing repeaters give all lanes the same total delay).
Snake rows: even rows go east, odd rows go west, row spacing 3, transitions are dust "bridges".
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional
from .redstone import Plan, Cell, split_delay, FILLER
from . import cartsim as CS

# block name -> (block id, instrument in the note block state)
BLOCKS: Dict[str, Tuple[str, Optional[str]]] = {
    "dirt": ("minecraft:dirt", "harp"),
    "planks": ("minecraft:oak_planks", "bass"),
    "sand": ("minecraft:sand", "snare"),
    "cobblestone": ("minecraft:cobblestone", "basedrum"),
    "glass": ("minecraft:glass", "hat"),
    "wool": ("minecraft:white_wool", "guitar"),
    "clay": ("minecraft:clay", "flute"),
    "gold block": ("minecraft:gold_block", "bell"),
    "packed ice": ("minecraft:packed_ice", "chime"),
    "bone block": ("minecraft:bone_block", "xylophone"),
    "iron block": ("minecraft:iron_block", "iron_xylophone"),
    "soul sand": ("minecraft:soul_sand", "cow_bell"),
    "pumpkin": ("minecraft:pumpkin", "didgeridoo"),
    "emerald block": ("minecraft:emerald_block", "bit"),
    "hay bale": ("minecraft:hay_block", "banjo"),
    "glowstone": ("minecraft:glowstone", "pling"),
    "waxed copper block": ("minecraft:waxed_copper_block", "trumpet"),
    "waxed exposed copper block": ("minecraft:waxed_exposed_copper", "trumpet_exposed"),
    "waxed weathered copper block": ("minecraft:waxed_weathered_copper", "trumpet_weathered"),
    "waxed oxidized copper block": ("minecraft:waxed_oxidized_copper", "trumpet_oxidized"),
    "stone": ("minecraft:stone", None),
}


LEVEL = 4          # floor height
Z0 = 2             # z of the first row
ZS = -5            # z of the start staircase
STAIR_STEP = 6     # x step between floors on the staircase
MODES = ("snake", "cart-top", "cart-mid", "cart-bottom")
INJ_RT = 3         # BETA: estimated delay of the pulse injector (torch, torch, observer) in redstone ticks, for the minecart model only
V_START = 4.0      # rough minecart speed at the start, blocks/s (for the automatic detector -> powered rails distance)


@dataclass
class Blk:
    kind: str                      # rep / dust / cond / note / support / floor / button / stone / rail / prail / drail / arail / rsb
    dx: int = 0                    # signal direction (for rep)
    dz: int = 0
    delay: int = 0
    mat: str = ""                  # block name (cond/support)
    inst: str = ""                 # instrument (note)
    value: int = 0                 # clicks (note)
    tick: int = 0                  # expected tick of the sound (note, without the common start delay)
    label: str = ""
    lane: int = 0


@dataclass
class Layout:
    grid: Dict[Tuple[int, int, int], Blk]
    lead: int                      # common start delay (redstone ticks)
    start: Tuple[int, int, int]    # coordinates of the block under the button
    lanes_info: List[dict]
    bbox: Tuple[int, int, int, int, int, int]
    width: int = 0
    mode: str = "snake"
    levels: int = 0                # number of floors (lanes + the minecart floor)
    cart_level: int = -1           # floor index of the minecart track (-1 = none)
    cart: dict = field(default_factory=dict)
    beta: bool = False             # BETA scheme: `lead` and block timings are in GAME ticks (1/20 s)


def path_pos(i: int, width: int):
    """Path cell number i (from 1): (x, z, direction along x)."""
    r, c = divmod(i - 1, width)
    d = 1 if r % 2 == 0 else -1
    return (c if d == 1 else width - 1 - c), Z0 + 3 * r, d


def _put(grid, pos, blk):
    assert pos not in grid, f"cell {pos} is taken: {grid[pos].kind} and {blk.kind}"
    grid[pos] = blk


def _support(grid, pos, mat="stone", lane=0):
    if pos not in grid:
        grid[pos] = Blk("floor", mat=mat, lane=lane)


def _place_lane(grid, cells: List[Cell], k: int, width: int):
    y = LEVEL * k + 1
    last_T = cells[-1].tick
    n_idx = 2 * last_T
    occupied = {}
    prev_T = 0
    for c in cells:
        P0 = 2 * prev_T
        tau = 0
        for d in c.delays:
            tau += d
            occupied[P0 + 2 * tau - 1] = ("R", d)
        occupied[2 * c.tick] = ("C", c)
        prev_T = c.tick
    for i in range(1, n_idx + 1):
        x, z, s = path_pos(i, width)
        kind = occupied.get(i)
        if kind is None:
            _put(grid, (x, y, z), Blk("dust", lane=k))
            _support(grid, (x, y - 1, z), lane=k)
        elif kind[0] == "R":
            _put(grid, (x, y, z), Blk("rep", dx=s, delay=kind[1], lane=k))
            _support(grid, (x, y - 1, z), lane=k)
        else:
            cell = kind[1]
            _put(grid, (x, y, z), Blk("cond", mat=cell.conductor, lane=k))
            _support(grid, (x, y - 1, z), lane=k)
            if cell.top:
                h = cell.top
                _put(grid, (x, y + 1, z), Blk("note", inst=BLOCKS[h.block][1], value=h.value, tick=h.tick,
                                              label=h.label, mat=h.block, lane=k))
            for h, dz in zip(cell.sides, (-1, 1)):
                _put(grid, (x, y, z + dz), Blk("note", inst=BLOCKS[h.block][1], value=h.value, tick=h.tick,
                                               label=h.label, mat=h.block, lane=k))
                grid[(x, y - 1, z + dz)] = Blk("support", mat=h.block, lane=k)
                if BLOCKS[h.block][0] == "minecraft:sand":
                    grid[(x, y - 2, z + dz)] = Blk("floor", mat="stone", lane=k)
        # transition between rows: after a cell whose number is a multiple of width, if the path continues
        if i % width == 0 and i < n_idx:
            r = (i - 1) // width
            xe, ze = x, z
            for (jx, jz) in [(xe + s, ze), (xe + 2 * s, ze), (xe + 2 * s, ze + 1), (xe + 2 * s, ze + 2),
                             (xe + 2 * s, ze + 3), (xe + s, ze + 3)]:
                _put(grid, (jx, y, jz), Blk("dust", lane=k))
                _support(grid, (jx, y - 1, jz), lane=k)


def _injector(grid, ax, y, az, d):
    """BETA: turns the long signal of the source (button / detector rail on the conductor A at (ax, y, az)) into a short pulse.
    d = +1 / -1: direction along x away from A. Layout along x (A = 0):
      0: A (conductor, source on top)      1: torch T1 on A's side, above it conductor B (y+1)
      2: torch T2 on B's far side (y+1), under it redstone dust D (y)      3: observer looking at D; its output is at 4.
    Returns the position of the observer (start of the model check). Position 4 is the first cell of the circuit (dust)."""
    def put(pos, blk):
        assert pos not in grid, f"injector: cell {pos} is taken by {grid[pos].kind}"
        grid[pos] = blk
    put((ax + d, y, az), Blk("torch", dx=d, lane=-1))                 # attached to A, faces away from it
    put((ax + d, y + 1, az), Blk("inj", mat="stone", lane=-1))        # B
    put((ax + 2 * d, y + 1, az), Blk("torch", dx=d, lane=-1))         # attached to B, faces away from it
    put((ax + 2 * d, y, az), Blk("idust", lane=-1))                   # D, under T2
    _support(grid, (ax + 2 * d, y - 1, az))
    put((ax + 3 * d, y, az), Blk("obs", dx=d, lane=-1))               # looks at D (towards A), the output is behind it
    _support(grid, (ax + 3 * d, y - 1, az))
    return (ax + 3 * d, y, az)


def _receiver(grid, y, xc, z, lane):
    """BETA: input of a lane shifted by 1 game tick; the whole element delays by 3 game ticks (unshifted lanes get one
    1-tick repeater = 2 game ticks instead, so the shifted lane is exactly 1 game tick later).
    Along x from xc: C (conductor, powered by the repeater before it) with scaffolding S1 on top; at xc+1: scaffolding S2 (y+1)
    with a trapdoor under it (y); at xc+2: observer (y+1) looking at S2; at xc+3: conductor E (y+1) with the lane dust under it (y)."""
    grid[(xc, y, z)] = Blk("rcv", dx=3, delay=3, lane=lane)
    _support(grid, (xc, y - 1, z), lane=lane)
    grid[(xc, y + 1, z)] = Blk("scaf", lane=lane)
    grid[(xc + 1, y + 1, z)] = Blk("scaf", lane=lane)
    grid[(xc + 1, y, z)] = Blk("trap", lane=lane)
    _support(grid, (xc + 1, y - 1, z), lane=lane)
    grid[(xc + 2, y + 1, z)] = Blk("obs", dx=1, lane=lane)
    grid[(xc + 3, y + 1, z)] = Blk("inj", mat="stone", lane=lane)


def _feeder_cells(xk: int):
    """Cells of the branch from the staircase to the start of the path: down along z to Z0, then east to x=-1.
    Returns a list of (x, z, dx, dz, straight)."""
    cells = []
    x = xk + 1
    for z in range(ZS + 1, Z0):
        cells.append((x, z, 0, 1, True))
    cells.append((x, Z0, 0, 0, False))           # corner
    for xx in range(x + 1, 0):
        cells.append((xx, Z0, 1, 0, True))
    return cells


def _boosters(cells):
    """Indices of cells that need booster repeaters (at most every 7 cells, straight sections only)."""
    idx, run = [], 0
    for i, (_, _, _, _, straight) in enumerate(cells):
        run += 1
        if run >= 7 and straight:
            idx.append(i); run = 0
    return idx


def level_plan(L: int, mode: str):
    """Floor layout. Returns (total floors, minecart floor or -1, floor for rank r),
    where rank 0 is the loudest: loud sounds are closer to the minecart (in snake mode - higher, as with a track on top), quiet ones farther."""
    if mode == "snake":                                # like cart-top without the minecart: the listener is on top, loud sounds go on the upper floors
        return L, -1, [L - 1 - r for r in range(L)]
    if mode == "cart-top":
        return L + 1, L, [L - 1 - r for r in range(L)]
    if mode == "cart-bottom":
        return L + 1, 0, [1 + r for r in range(L)]
    m = (L + 1) // 2                                   # at least as many lower lanes as upper ones
    lower, upper = list(range(m - 1, -1, -1)), list(range(m + 1, L + 1))
    order = []
    while lower or upper:
        if lower: order.append(lower.pop(0))
        if upper: order.append(upper.pop(0))
    return L + 1, m, order


def pair_floors(lane_tiers, beta=False):
    """Minecart between the floors, two mirrored lanes per loudness tier: side 0 below the track, side 1 above.
    Returns (total floors, minecart floor, floor of every plan lane). Tiers without lanes are skipped."""
    used = sorted({t for t, _ in lane_tiers})
    rank = {t: i for i, t in enumerate(used)}
    m = len(used)
    if beta:        # BETA: normal lanes (side 0) above the track, lanes shifted by a game tick (side 1) below it
        fl = [(m + 1 + rank[t]) if side == 0 else (m - 1 - rank[t]) for t, side in lane_tiers]
    else:
        fl = [(m - 1 - rank[t]) if side == 0 else (m + 1 + rank[t]) for t, side in lane_tiers]
    return 2 * m + 1, m, fl


def _trigger_line(xr, ys, zd, x_end, z_stair, n_extra):
    """Dust line from the stone under the detector to the start of the start staircase: along -z, then along -x, then +z.
    Goes down (or up) to y=1, with a repeater on level ground every 12 cells.
    Returns (list of cells (x, y, z, dx, dz, delay) - delay>0 means a repeater, the delay in ticks)."""
    zc = z_stair - 2 - n_extra
    stp = -1 if zd >= zc else 1                      # the detector may lie farther than the line row: then go +z first
    pts = [(xr - 1, z) for z in range(zd, zc + stp, stp)]
    pts += [(x, zc) for x in range(xr - 2, x_end - 1, -1)]
    pts += [(x_end, z) for z in range(zc + 1, z_stair)]
    n = len(pts)
    def straight(i):
        return 0 < i < n - 1 and (pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]) == \
            (pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
    reps, c = set(), 11
    while c < n - 1:
        while c < n - 1 and not (straight(c) and (c + 1) not in reps):
            c += 1
        if c < n - 1:
            reps.add(c); c += 12
    hs, h = [], ys
    for i in range(n):
        if i == 0:
            hs.append(h); continue
        if not (i in reps or (i - 1) in reps):
            h += (h < 1) - (h > 1)
        hs.append(h)
    cells = []
    for i, (x, z) in enumerate(pts):
        nx, nz = (pts[i + 1] if i < n - 1 else (x, z + 1))
        cells.append((x, hs[i], z, nx - x, nz - z, 1 if i in reps else 0))
    return cells, len(reps), hs[-1] == 1


def _cart_track(grid, xr, m, zd, zlast, rails):
    """Minecart track on floor m: wall + button, start powered rail, detector (the stone under it is the signal source),
    rails with powered rails where the minecart model puts them (a redstone block under them), at the end an activator rail and a wall."""
    ry, fy = LEVEL * m + 1, LEVEL * m
    zw = zd - 2
    grid[(xr, ry, zw)] = Blk("floor", mat="stone", lane=-2)
    grid[(xr, ry + 1, zw)] = Blk("button", lane=-2)
    grid[(xr, ry, zd - 1)] = Blk("prail", lane=-2)                    # starts the movement: powered by the button through the wall
    grid[(xr, fy, zd - 1)] = Blk("floor", mat="stone", lane=-2)
    grid[(xr, ry, zd)] = Blk("drail", lane=-2)
    grid[(xr, fy, zd)] = Blk("stone", lane=-2)
    za = zlast + 1                                                    # activator rails at the end
    z0b = Z0 - 1                                                      # the first powered rails are at the first snake line
    boosters = sorted(r for r in rails if zd < r < za)                # positions come from the minecart model (cartsim.py)
    bset = set(boosters)
    for z in range(zd + 1, za):
        if z in bset:
            grid[(xr, ry, z)] = Blk("prail", label="on", lane=-2)
            grid[(xr, fy, z)] = Blk("rsb", lane=-2)
        else:
            grid[(xr, ry, z)] = Blk("rail", lane=-2)
            grid[(xr, fy, z)] = Blk("floor", mat="stone", lane=-2)
    grid[(xr, ry, za)] = Blk("arail", label="on", lane=-2)
    grid[(xr, fy, za)] = Blk("rsb", lane=-2)
    grid[(xr + 1, fy, za)] = Blk("floor", mat="stone", lane=-2)      # the player gets out here
    grid[(xr, ry, za + 1)] = Blk("floor", mat="stone", lane=-2)
    return dict(rail_x=xr, rail_y=ry, detector_z=zd, wall_start_z=zw, end_z=za, boosters=len(boosters),
                length=za - zw + 1)


def build(plan: Plan, width: int = 100, mode: str = "snake", cart_gap=None, cart_trim: float = 0.97,
          cart_shift: float = 3.0, beta: bool = False) -> Layout:
    assert mode in MODES, f"unknown mode {mode}"
    if width % 2:
        width += 1
    lanes = plan.lanes
    assert lanes, "the plan has no notes"
    L = len(lanes)
    if (plan.pairs or beta) and mode == "cart-mid":
        NL, cart, fl = pair_floors(plan.lane_tiers, beta)
        level_of = {k: fl[k] for k in range(L)}
    else:
        NL, cart, lvl_of_rank = level_plan(L, mode)
        # the plan lanes are already ordered by the planner: 0 is the loudest (nearest the listener), then quieter
        level_of = {r: lvl_of_rank[r] for r in range(L)}
    lane_at = {j: k for k, j in level_of.items()}                      # floor -> plan lane
    shift_at = {j: (plan.lane_shift[k] if beta else 0) for j, k in lane_at.items()}   # floor -> 1 = lane shifted by a game tick
    NS = max(lane_at) + 1                                             # floors the start staircase must reach (the minecart floor on top needs no redstone)
    grid: Dict[Tuple[int, int, int], Blk] = {}
    for k, cells in enumerate(lanes):
        _place_lane(grid, cells, level_of[k], width)

    xs0 = -(STAIR_STEP * (NS - 1)) - 8
    xk = [xs0 + STAIR_STEP * j for j in range(NS)]
    feeders = {j: _feeder_cells(xk[j]) for j in lane_at}
    used = {j: (feeders[j][:-4] if shift_at[j] else feeders[j]) for j in lane_at}      # a shifted lane ends with the receiver (4 cells)
    boost = {j: sorted(set(_boosters(used[j])) | ({len(used[j]) - 1} if shift_at[j] else set())) for j in lane_at}
    G = max((j + 1) + len(boost[j]) for j in lane_at)
    # start staircase (through all floors, including the minecart floor)
    for j in range(NS):
        y = LEVEL * j + 1
        grid[(xk[j], y, ZS)] = Blk("rep", dx=1, delay=1, lane=-1)
        _support(grid, (xk[j], y - 1, ZS))
        grid[(xk[j] + 1, y, ZS)] = Blk("dust", lane=-1)
        _support(grid, (xk[j] + 1, y - 1, ZS))
        if j < NS - 1:
            for t in range(1, 5):
                grid[(xk[j] + 1 + t, y + t, ZS)] = Blk("dust", lane=-1)
                grid[(xk[j] + 1 + t, y + t - 1, ZS)] = Blk("floor", mat="stone")
    y0 = 1
    for xx in (xk[0] - 2, xk[0] - 1):
        grid[(xx, y0, ZS)] = Blk("dust", lane=-1)
        _support(grid, (xx, y0 - 1, ZS))
    cart_info = {}
    lead_extra = 0
    if cart < 0:
        ax = xk[0] - 6 if beta else xk[0] - 3
        grid[(ax, y0, ZS)] = Blk("stone")
        _support(grid, (ax, y0 - 1, ZS))
        grid[(ax, y0 + 1, ZS)] = Blk("button")
        start = _injector(grid, ax, y0, ZS, 1) if beta else (ax, y0, ZS)
    else:
        xr = (width - 1) // 2
        ys = LEVEL * cart
        n_idx = max(2 * c[-1].tick for c in lanes)
        rows = -(-n_idx // width)
        zlast = Z0 + 3 * (rows - 1) + 1
        xl = xr - 3 if beta else xr                               # BETA: the injector takes 3 cells west of the detector
        def line(zd):
            for extra in range(0, 60, 2):
                cells, nrep, ok = _trigger_line(xl, ys, zd, xk[0] - 2, ZS, extra)
                if ok:
                    return cells, nrep
            raise AssertionError("could not route a line from the detector to the start staircase")
        # rails from the minecart model: the cart follows the music
        c = 3.0 / width                                           # music speed along z, blocks per game tick
        zlen = zlast + 2 - Z0
        def lead_of(g):
            add = (1 + INJ_RT) if beta else 0                         # BETA: receiver repeater + injector
            try:
                return G + add + line(Z0 - 1 - g)[1]
            except AssertionError:
                return G + add + 6
        if cart_gap is None:
            _, g, _, _, _ = CS.best_gap(c, lead_of, Z0, min(zlen, 500), cart_trim, shift=cart_shift)
            cart_gap = g
        rails, e0, e1, _ = CS.plan_rails(c, int(cart_gap), lead_of(int(cart_gap)), Z0, zlen, cart_trim, shift=cart_shift)
        auto = dict(rails=rails, err_min=round(e0, 1), err_max=round(e1, 1))
        zd = Z0 - 1 - int(cart_gap)
        cells, nrep = line(zd)
        for (x, y, z, dx, dz, d) in cells:
            if d:
                grid[(x, y, z)] = Blk("rep", dx=dx, dz=dz, delay=1, lane=-1)
            else:
                grid[(x, y, z)] = Blk("dust", lane=-1)
            _support(grid, (x, y - 1, z))
        cart_info = _cart_track(grid, xr, cart, zd, zlast, auto["rails"])
        cart_info.update(gap=int(cart_gap), trigger_repeaters=nrep, rows=rows)
        cart_info.update(auto=True, model_err_min=auto["err_min"], model_err_max=auto["err_max"], trim=cart_trim, shift=cart_shift)
        start = _injector(grid, xr, ys, zd, -1) if beta else (xr, ys, zd)
        lead_extra = nrep
    # branches with equalizing delays
    info = []
    for j in sorted(lane_at):
        y = LEVEL * j + 1
        f = feeders[j]; fu = used[j]; sh = shift_at[j]
        P = G - (j + 1)                                 # required total delay of the branch
        if beta:
            # BETA: only dust and 1-tick repeaters (a shifted lane must not get anything else); the unshifted lane gets one
            # more 1-tick repeater instead of the receiver, so that the shifted one is exactly 1 game tick later
            r = P + (0 if sh else 1)
            pos = list(boost[j])
            cand = [i for i, c in enumerate(fu) if c[4] and i not in pos and i >= 1]
            need = r - len(pos)
            assert need <= len(cand), "BETA: not enough room for the branch repeaters"
            if need > 0:
                pos += [cand[(n * len(cand)) // need] for n in range(need)]
            pos = sorted(set(pos))
            assert len(pos) == r, "could not place the branch repeaters"
            dly = {i: 1 for i in pos}
        else:
            r = max(len(boost[j]), -(-P // 4)) if P > 0 else 0
            pos = list(boost[j])
            if r > len(pos):                            # add repeaters on free straight cells
                straight = [i for i, c in enumerate(f) if c[4] and i not in pos and i >= 1]
                step = max(1, len(straight) // (r - len(pos) + 1))
                pos += straight[step - 1::step][: r - len(pos)]
            pos = sorted(set(pos))[:r] if r else []
            assert len(pos) == r, "could not place the branch repeaters"
            base, extra = (divmod(P, r) if r else (0, 0))
            dly = {i: base + (1 if n < extra else 0) for n, i in enumerate(pos)}
        for i in pos:
            fx, fz, dx, dz, _ = f[i]
            grid[(fx, y, fz)] = Blk("rep", dx=dx, dz=dz, delay=dly[i], lane=j)
        for i, (fx, fz, dx, dz, _) in enumerate(f):
            if sh and len(fu) <= i < len(f) - 1:
                continue                                # cells of the receiver
            if i not in pos:
                grid[(fx, y, fz)] = Blk("dust", lane=j)
            _support(grid, (fx, y - 1, fz))
        if sh:
            _receiver(grid, y, f[len(fu)][0], f[len(fu)][1], j)
        info.append(dict(lane=lane_at[j] + 1, level=j, y=y, feeder_repeaters=r, extra_delay=P, shifted=bool(sh)))
    xs = [p[0] for p in grid]; ys_ = [p[1] for p in grid]; zs = [p[2] for p in grid]
    bbox = (min(xs), min(ys_), min(zs), max(xs), max(ys_), max(zs))
    lead = 2 * (G + 1 + lead_extra) if beta else G + lead_extra       # BETA: in game ticks
    return Layout(grid, lead, start, info, bbox, width, mode, NL, cart, cart_info, beta)
