"""Export of the block map to .litematic (Litematica)."""
from litemapy import Schematic, Region, BlockState
from .layout import Layout, BLOCKS

DATA_VERSION = 4790   # Java 26.1.2; the game 26.2 is newer, Litematica converts it to its own version
FACING_OPPOSITE = {(1, 0): "west", (-1, 0): "east", (0, 1): "north", (0, -1): "south"}


FACING_AWAY = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}


def _dust_state(g, pos):
    from .verify import dust_links
    x, y, z = pos
    links = dust_links(g, pos)
    props = {}
    for name, (dx, dz) in dict(east=(1, 0), west=(-1, 0), south=(0, 1), north=(0, -1)).items():
        val = "none"
        for q in links:
            if (q[0] - x, q[2] - z) == (dx, dz):
                val = "up" if q[1] > y else "side"
        nb = g.get((x + dx, y, z + dz))
        if val == "none" and nb is not None and nb.kind == "rep" and ((nb.dx != 0) == (dx != 0)):
            val = "side"
        props[name] = val
    props["power"] = "0"
    return BlockState("minecraft:redstone_wire", **props)


def _state(g, pos, b):
    if b.kind in ("floor", "support", "cond"):
        bid = BLOCKS[b.mat][0]
        if bid in ("minecraft:bone_block", "minecraft:hay_block"):
            return BlockState(bid, axis="y")
        return BlockState(bid)
    if b.kind == "rep":
        return BlockState("minecraft:repeater", delay=str(b.delay), facing=FACING_OPPOSITE[(b.dx, b.dz)],
                          locked="false", powered="false")
    if b.kind == "dust":
        return _dust_state(g, pos)
    if b.kind == "note":
        return BlockState("minecraft:note_block", instrument=b.inst, note=str(b.value), powered="false")
    if b.kind == "stone":
        return BlockState("minecraft:stone")
    if b.kind == "rail":
        return BlockState("minecraft:rail", shape="north_south")
    if b.kind == "prail":
        return BlockState("minecraft:powered_rail", shape="north_south", powered="true" if b.label == "on" else "false")
    if b.kind == "drail":
        return BlockState("minecraft:detector_rail", shape="north_south", powered="false")
    if b.kind == "arail":
        return BlockState("minecraft:activator_rail", shape="north_south", powered="true")
    if b.kind == "rsb":
        return BlockState("minecraft:redstone_block")
    if b.kind == "button":
        return BlockState("minecraft:stone_button", face="floor", facing="north", powered="false")
    if b.kind in ("rcv", "inj"):
        return BlockState("minecraft:stone")
    if b.kind == "idust":
        return BlockState("minecraft:redstone_wire", north="none", east="none", south="none", west="none", power="0")
    if b.kind == "scaf":
        return BlockState("minecraft:scaffolding", bottom="false", distance="0", waterlogged="false")
    if b.kind == "trap":
        return BlockState("minecraft:spruce_trapdoor", facing="north", half="top", open="false", powered="false", waterlogged="false")
    if b.kind == "obs":
        return BlockState("minecraft:observer", facing=FACING_OPPOSITE[(b.dx, b.dz)], powered="false")
    if b.kind == "torch":
        return BlockState("minecraft:redstone_wall_torch", facing=FACING_AWAY[(b.dx, b.dz)], lit="true")
    raise ValueError(b.kind)


def save_litematic(lay: Layout, path: str, name: str = "note_blocks"):
    xs = [p[0] for p in lay.grid]; ys = [p[1] for p in lay.grid]; zs = [p[2] for p in lay.grid]
    x0, y0, z0 = min(xs), min(ys), min(zs)
    w, h, l = max(xs) - x0 + 1, max(ys) - y0 + 1, max(zs) - z0 + 1
    reg = Region(0, 0, 0, w, h, l)
    cache = {}
    for pos, b in lay.grid.items():
        st = _state(lay.grid, pos, b)
        reg[pos[0] - x0, pos[1] - y0, pos[2] - z0] = st
    schem = Schematic(name=name, author="note block converter",
                      description=("Redstone snake of note blocks" + (", minecart track: " + lay.mode if lay.mode != "snake" else "")),
                      regions={"music": reg}, mc_version=DATA_VERSION)
    schem.save(path)
    return dict(size=(w, h, l), origin=(x0, y0, z0))
