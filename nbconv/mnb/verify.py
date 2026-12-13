"""Mini redstone simulator: checks the block map with simplified rules (based on the link verified in the game
and the usual dust/repeater mechanics, including dust climbing stairs).
Checked: every note block sounds exactly once, at the right tick, none sounds by accident,
dust is no farther than 14 cells from a source, the whole line receives the signal."""
import heapq
from collections import defaultdict, deque
from typing import Dict, Tuple
from .layout import Layout

H4 = [(1, 0), (-1, 0), (0, 1), (0, -1)]
SOLID = ("cond", "support", "floor", "stone")


def dust_links(g, p):
    """Dust neighbours of a dust cell p: horizontally and via steps up/down."""
    x, y, z = p
    out = []
    for dx, dz in H4:
        q = (x + dx, y, z + dz)
        if q in g and g[q].kind == "dust":
            out.append(q)
        up = (x + dx, y + 1, z + dz)       # up: dust on a step, air above p, the step support is solid
        if up in g and g[up].kind == "dust" and (x, y + 1, z) not in g and (x + dx, y, z + dz) in g \
                and g[(x + dx, y, z + dz)].kind in SOLID:
            out.append(up)
        dn = (x + dx, y - 1, z + dz)       # down: dust lower, a solid block under p, air above the lower one
        if dn in g and g[dn].kind == "dust" and (x, y - 1, z) in g and g[(x, y - 1, z)].kind in SOLID \
                and (x + dx, y, z + dz) not in g:
            out.append(dn)
    return out


def verify(lay: Layout) -> dict:
    g = lay.grid
    pq = []
    best: Dict[Tuple[int, int, int], int] = {}
    def push(pos, t):
        if pos not in best or t < best[pos]:
            best[pos] = t
            heapq.heappush(pq, (t, pos))
    triggers = defaultdict(list)
    issues = []
    ku = 2 if lay.beta else 1            # BETA: times in game ticks, a repeater tick = 2 game ticks
    push(lay.start, 0)
    while pq:
        t, pos = heapq.heappop(pq)
        if best[pos] != t:
            continue
        x, y, z = pos
        b = g[pos]
        if b.kind == "obs":                      # BETA: the observer of the injector: the output is behind it (start of the circuit)
            q = (x + b.dx, y, z + b.dz)
            if q in g and g[q].kind == "dust":
                push(q, t)
        elif b.kind == "rcv":                    # BETA: the receiver of a shifted lane: a fixed delay (3 game ticks)
            q = (x + b.dx, y, z + b.dz)
            if q in g and g[q].kind == "dust":
                push(q, t + b.delay)
        elif b.kind in ("cond", "stone"):
            for dx, dz in H4:
                q = (x + dx, y, z + dz); nb = g.get(q)
                if nb is None: continue
                if nb.kind == "dust":
                    push(q, t)
                elif nb.kind == "rep" and (q[0] - nb.dx, q[2] - nb.dz) == (x, z):
                    push(q, t)
                elif nb.kind == "note":
                    triggers[q].append((pos, t))
            for dy in (1, -1):
                q = (x, y + dy, z); nb = g.get(q)
                if nb and nb.kind == "note":
                    triggers[q].append((pos, t))
        elif b.kind == "dust":
            for q in dust_links(g, pos):
                push(q, t)
            for dx, dz in H4:
                q = (x + dx, y, z + dz); nb = g.get(q)
                if nb is None: continue
                if nb.kind == "rep" and (q[0] - nb.dx, q[2] - nb.dz) == (x, z):
                    push(q, t)
                elif nb.kind == "rcv":
                    push(q, t)
                elif nb.kind == "note":
                    issues.append(f"dust {pos} next to note block {q}")
        elif b.kind == "rep":
            q = (x + b.dx, y, z + b.dz); nb = g.get(q); to = t + b.delay * ku
            if nb is None: continue
            if nb.kind in ("cond", "dust", "rcv"):
                push(q, to)
            elif nb.kind == "rep" and (nb.dx, nb.dz) == (b.dx, b.dz):
                push(q, to)
            elif nb.kind == "note":
                triggers[q].append((pos, to))
    notes = {p: b for p, b in g.items() if b.kind == "note"}
    bad_time = bad_cnt = 0
    for p, b in notes.items():
        tr = triggers.get(p, [])
        if len(tr) != 1:
            bad_cnt += 1
            if len(issues) < 20: issues.append(f"note block {p}: triggered {len(tr)} times (should be 1)")
        elif tr[0][1] != b.tick + lay.lead:
            bad_time += 1
            if len(issues) < 20: issues.append(f"note block {p}: sounds at {tr[0][1]}, should be {b.tick + lay.lead}")
    # length of dust runs
    dist = {}
    for p, b in g.items():
        if b.kind == "dust":
            x, y, z = p
            for dx, dz in H4:
                nb = g.get((x + dx, y, z + dz))
                if nb and ((nb.kind in ("cond", "stone")) or (nb.kind == "rep" and (x + dx + nb.dx, z + dz + nb.dz) == (x + 2 * dx, z + 2 * dz) and False)):
                    dist[p] = 0
            # dust before a repeater: the source is the repeater at the output
        if b.kind in ("rep", "obs", "rcv"):
            f = (p[0] + b.dx, p[1], p[2] + b.dz)
            if b.kind == "rcv":
                f = (p[0] + b.dx, p[1], p[2])
            if f in g and g[f].kind == "dust":
                dist[f] = 0
    dq = deque(dist)
    while dq:
        c = dq.popleft()
        for n in dust_links(g, c):
            if n not in dist:
                dist[n] = dist[c] + 1; dq.append(n)
    far = max(dist.values()) if dist else 0
    no_src = [p for p, b in g.items() if b.kind == "dust" and p not in dist]
    unreached = [p for p, b in g.items() if b.kind in ("cond", "dust", "rep") and p not in best]
    ok = (bad_cnt == 0 and bad_time == 0 and not issues and far <= 14 and not unreached and not no_src)
    return dict(notes=len(notes), bad_count=bad_cnt, bad_time=bad_time, issues=issues,
                max_dust_run=far, unreached=len(unreached), unpowered_dust=len(no_src), ok=ok)
