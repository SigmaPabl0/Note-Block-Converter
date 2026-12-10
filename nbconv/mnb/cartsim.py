"""Minecart model and automatic placement of powered rails.

Model (per game tick, a minecart with a rider on a straight track):
  shift = min(0.75 * v, 0.4) blocks;  on a powered rail: v += 0.06 (if v > 0.01, else v = 0.02);  v *= 0.997.
The music moves along the snake at 3 blocks per `width` game ticks (0.3 blocks/tick = 6 blocks/s for width 10).
Rails are placed so that the model minecart follows the music: for every block a short look-ahead
compares "rail here" and "no rail" and keeps the variant with the smaller mean distance to the music.
"""
import math

F, D, B, VMAX = 0.75, 0.997, 0.06, 0.4


def _mean_err(p, v, t, rails, cand, H, c, ts, z0c):
    s = 0.0
    for _ in range(H):
        blk = math.floor(p)
        p += min(F * v, VMAX)
        if blk in rails or blk == cand:
            v = v + B if v > 0.01 else 0.02
        v *= D
        t += 1
        s += abs(p - (z0c + c * (t - ts)))
    return s / H


def plan_rails(c, gap, lead, z0, zlen, trim=1.0, ms=6, H=140, shift=0.0):
    """c = music speed in blocks/tick; gap = blocks from the detector to the first snake line (z0 - 1);
    lead = delay of the music after the detector, redstone ticks. Returns (rails, err_min, err_max, t_detector)
    where rails = set of z of powered rails (between the detector and the end), err = minecart - music, blocks."""
    ct = c * trim
    zd = z0 - 1 - gap
    zs = zd - 1
    p, v, t = zs + 0.5, 0.0, 0
    rails = {zs}
    last = zs
    td = ts = None
    decided = set()
    errs = []
    zc0 = z0 + 0.5 - shift          # the minecart follows the music `shift` blocks behind it
    while p < z0 + zlen and t < 200000:
        blk = math.floor(p)
        if td is None and blk >= zd:
            td = t
            ts = t + 2 * lead
        nb = blk + 1
        if ts is not None and nb not in decided and nb > zd:
            decided.add(nb)
            if nb - last >= ms:
                if _mean_err(p, v, t, rails, nb, H, ct, ts, zc0) < _mean_err(p, v, t, rails, None, H, ct, ts, zc0):
                    rails.add(nb)
                    last = nb
        p += min(F * v, VMAX)
        if blk in rails:
            v = v + B if v > 0.01 else 0.02
        v *= D
        t += 1
        if ts is not None and t >= ts:
            errs.append(p - (zc0 + ct * (t - ts)))
    rails.discard(zs)
    if not errs:
        return rails, 0.0, 0.0, td
    return rails, min(errs), max(errs), td


def best_gap(c, lead_of, z0, zlen, trim=1.0, gaps=range(3, 41), shift=0.0):
    """Tries the detector distances, returns the one with the smallest error. lead_of(g) = music delay for gap g."""
    best = None
    for g in gaps:
        rails, e0, e1, _ = plan_rails(c, g, lead_of(g), z0, zlen, trim, shift=shift)
        m = max(abs(e0), abs(e1))
        if best is None or m < best[0]:
            best = (m, g, rails, e0, e1)
    return best
