"""Export: .mid (preview at the original pitches) and .nbs (Note Block Studio)."""
from __future__ import annotations
from typing import List
import mido
import pynbs
from .score import Note, QNote, GM_PROGRAM, INSTRUMENTS


def write_midi(notes: List[Note], path: str) -> None:
    """One track per stem. 1 second = 960 ticks (120 BPM, 480 ticks per beat)."""
    mid = mido.MidiFile(ticks_per_beat=480)
    meta = mido.MidiTrack()
    meta.append(mido.MetaMessage("set_tempo", tempo=500000, time=0))
    mid.tracks.append(meta)
    stems = sorted({n.stem for n in notes})
    ch_i = 0
    for stem in stems:
        tr = mido.MidiTrack()
        tr.append(mido.MetaMessage("track_name", name=stem, time=0))
        if stem == "drums":
            ch = 9
        else:
            ch = ch_i if ch_i != 9 else 10
            ch_i += 1
            tr.append(mido.Message("program_change", program=GM_PROGRAM.get(stem, 0), channel=ch, time=0))
        ev = []
        for n in (x for x in notes if x.stem == stem):
            on = max(0, int(round(n.t * 960)))
            dur = 60 if stem == "drums" else max(1, int(round(n.dur * 960)))
            v = max(1, min(127, int(round(n.vel * 127))))
            ev.append((on, 1, mido.Message("note_on", note=n.pitch, velocity=v, channel=ch)))
            ev.append((on + dur, 0, mido.Message("note_off", note=n.pitch, velocity=0, channel=ch)))
        ev.sort(key=lambda e: (e[0], e[1]))
        last = 0
        for t, _, m in ev:
            m.time = t - last
            last = t
            tr.append(m)
        mid.tracks.append(tr)
    mid.save(path)


_RU = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
               "a b v g d e yo zh z i y k l m n o p r s t u f kh ts ch sh shch - y - e yu ya".split()))


def safe_name(s: str) -> str:
    """The .nbs format stores strings in cp1252: Cyrillic is transliterated, everything else becomes '?'."""
    out = []
    for ch in s:
        low = ch.lower()
        if low in _RU:
            t = _RU[low].replace("-", "")
            out.append(t.capitalize() if ch != low else t)
        else:
            try:
                ch.encode("cp1252")
                out.append(ch)
            except UnicodeEncodeError:
                out.append("?")
    return "".join(out)


NBS_KEY0 = 33  # in .nbs, block value 0 is stored as key 33 (the game range is 33..57)


def write_nbs(q: List[QNote], path: str, tps: float, name: str = "converted") -> None:
    """Every stem gets its own layers (by the number of simultaneous notes). All notes lie in the game
    range 33..57, so in Minecraft this file plays exactly what the build will produce."""
    nbs = pynbs.new_file(song_name=safe_name(name), song_author="note block converter", tempo=float(tps))
    layers: dict = {}   # (stem, k) -> layer number

    def layer_of(stem: str, k: int) -> int:
        if (stem, k) not in layers:
            layers[(stem, k)] = len(layers)
        return layers[(stem, k)]

    used = set()  # (tick, layer)
    out = []
    for x in q:
        stem = x.note.stem
        k = 0
        while (x.tick, layer_of(stem, k)) in used:
            k += 1
        lid = layer_of(stem, k)
        used.add((x.tick, lid))
        if x.drum:
            inst_id, value = x.drum[0], x.drum[3]
        else:
            inst_id, value = INSTRUMENTS[x.a.inst].nbs_id, x.a.value
        vel = max(10, min(100, int(round(x.note.vel * 100))))
        out.append(pynbs.Note(tick=x.tick, layer=lid, instrument=inst_id,
                              key=NBS_KEY0 + value, velocity=vel))
    out.sort(key=lambda n: (n.tick, n.layer))
    nbs.notes = out
    nbs.layers = [pynbs.Layer(id=i, name=f"{s} {k + 1}") for i, ((s, k), _) in
                  enumerate(sorted(layers.items(), key=lambda kv: kv[1]))]
    nbs.save(path)
