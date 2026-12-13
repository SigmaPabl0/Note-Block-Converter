"""Genre profiles: default parameter sets. The values are a first approximation and should be tuned by ear."""

# Keys: model, vocals, fast, poly, min_vel, sustain, max_lanes, width, stretch
BASE = dict(model="htdemucs_6s", vocals=False, fast=False, poly=None, min_vel=0.15, sustain=0,
            max_lanes=5, width=100, stretch="auto", no_separate=False, inst={},
            mode="snake", cart_gap=None, cart_trim=0.97, cart_shift=3.0)

PROFILES = {
    "auto": dict(name="Auto (detect from the track)", about="The program listens to the track and suggests one of the profiles below.", params={}),
    "classic": dict(name="Classical / acoustic",
                    about="Slower, few drums, many long notes: catches fast runs and repeats sustained notes.",
                    params=dict(fast=True, poly=4, min_vel=0.10, sustain=1)),
    "chip": dict(name="Chiptune / 8-bit",
                 about="Fast short notes and arpeggios, few voices.",
                 params=dict(fast=True, poly=3, min_vel=0.15, sustain=2)),
    "pop": dict(name="Pop / rock (with vocals)",
                about="Vocals are included as a melody, moderate density.",
                params=dict(vocals=True, poly=3, min_vel=0.15, sustain=2)),
    "rap": dict(name="Rap / hip-hop",
                about="Words cannot be played with notes: vocals are off, the focus is on beat and bass.",
                params=dict(poly=2, min_vel=0.20, sustain=3)),
    "electro": dict(name="Electronic / synthwave",
                    about="Dense synths and beat, fast notes.",
                    params=dict(fast=True, poly=3, min_vel=0.15, sustain=2)),
    "ambient": dict(name="Ambient / slow",
                    about="Long notes and chords: more voices, strong repeats.",
                    params=dict(poly=5, min_vel=0.10, sustain=2)),
    "max": dict(name="Maximum (everything on)",
                about="6 Demucs stems, vocals, fast notes, up to 8 notes per stem, volume threshold 0.02, long notes repeated every game tick, BETA scheme (20 ticks/s), no time stretch, 11 floors (10 lanes in the beta scheme). The biggest build with the highest accuracy.",
                params=dict(model="htdemucs_6s", vocals=True, fast=True, poly=8, min_vel=0.02, sustain=0.5, stretch="1", max_lanes=11, beta=True)),
    "light": dict(name="Light build",
                  about="Fewer notes and lanes: a much smaller build, at the cost of accuracy.",
                  params=dict(poly=2, min_vel=0.30, sustain=0, max_lanes=3)),
}


def merged(profile: str):
    p = dict(BASE)
    p.update(PROFILES.get(profile, {}).get("params", {}))
    return p
