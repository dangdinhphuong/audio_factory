"""Assembly of generated Vietnamese chunks: context-dependent pauses, gentle breaths, click-free joins.

A pause is measured on the assembled audio, so the model's own silence at both sides of a join is counted and
nothing is added on top of it. Only samples that are already very quiet are ever removed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class PostConfig:
    silence_db: float = -34.0  # 10 ms frames under this (dBFS) count as pause
    removable_db: float = -46.0  # only frames under this may be cut away
    guard_ms: int = 30  # kept on both sides of a cut, inside the removable part
    min_pause_ms: int = 150  # shorter gaps belong to the words
    crossfade_ms: int = 10
    max_normal_pause_ms: int = 420
    ranges_ms: dict[str, tuple[int, int]] = field(
        default_factory=lambda: {
            "phrase": (80, 150),
            "comma": (100, 180),
            "sentence": (220, 320),
            "question": (230, 350),
            "exclamation": (200, 320),
            "transition": (280, 400),
            "paragraph": (350, 450),
        }
    )
    breath_attenuation_db: float = 4.0
    breath_fade_ms: int = 25


def frame_db(x: np.ndarray, sr: int) -> np.ndarray:
    hop = sr // 100
    n = len(x) // hop
    return 20 * np.log10(np.sqrt(np.mean(np.square(x[: n * hop].reshape(n, hop), dtype=np.float64), axis=1)) + 1e-12)


def _spans(mask: np.ndarray) -> list[tuple[int, int]]:
    edges = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return [(int(a), int(b)) for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1), strict=True)]


def find_pauses(
    x: np.ndarray, sr: int, cfg: PostConfig, joins: list[float] | tuple = ()
) -> list[tuple[float, float]]:
    """(start, end) seconds of the pauses inside ``x``. A chunk join counts however short its silence is."""
    db = frame_db(x, sr)
    return [
        (a / 100, b / 100)
        for a, b in _spans(db < cfg.silence_db)
        if a > 0
        and b < len(db)
        and ((b - a) * 10 >= cfg.min_pause_ms or any(a / 100 - 0.05 <= t <= b / 100 + 0.05 for t in joins))
    ]


def trim_edges(x: np.ndarray, sr: int, cfg: PostConfig, keep_ms: int = 60) -> np.ndarray:
    """Drop only the very quiet samples before the first and after the last sound of a chunk."""
    loud = np.flatnonzero(frame_db(x, sr) >= cfg.removable_db)
    if not len(loud):
        return x[:0]
    hop, keep = sr // 100, sr * keep_ms // 1000
    return x[max(0, loud[0] * hop - keep) : min(len(x), (loud[-1] + 1) * hop + keep)]


def concatenate(chunks: list[np.ndarray], sr: int, cfg: PostConfig) -> tuple[np.ndarray, list[float]]:
    """Trimmed chunks end to end; also the time of each join. Both sides of a join are quiet by construction."""
    parts = [trim_edges(c, sr, cfg) for c in chunks]
    joins = [float(t) / sr for t in np.cumsum([len(p) for p in parts])[:-1]]
    return np.concatenate(parts), joins


def target_ms(kind: str, existing: int, rank: float, cfg: PostConfig) -> int:
    """Inside its range a pause stays as the model made it. Outside, it lands in the range according to ``rank``
    (0..1 among pauses of the same kind), so they do not all become one length."""
    low, high = cfg.ranges_ms[kind]
    high = min(high, cfg.max_normal_pause_ms) if kind != "paragraph" else high
    if low <= existing <= high:
        return existing
    if existing > high:
        return int(low + (high - low) * (0.5 + 0.5 * rank))
    return int(low + (high - low) * 0.5 * rank)


def _cross(a: np.ndarray, b: np.ndarray, n: int) -> np.ndarray:
    n = min(n, len(a), len(b))
    if not n:
        return np.concatenate([a, b])
    ramp = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))).astype(a.dtype)
    return np.concatenate([a[:-n], a[-n:] * ramp[::-1] + b[:n] * ramp, b[n:]])


def shape_pauses(
    x: np.ndarray,
    sr: int,
    kinds: list[str],
    joins: list[float],
    cfg: PostConfig,
) -> tuple[np.ndarray, list[dict]]:
    """Bring each pause of ``find_pauses(x)`` to the range of its kind. Silence is only added at a chunk join."""
    pauses = find_pauses(x, sr, cfg, joins)
    if len(kinds) != len(pauses):
        raise ValueError("one kind per pause is needed")
    have = [round((b - a) * 1000) for a, b in pauses]
    db = frame_db(x, sr)
    hop, guard, cross = sr // 100, sr * cfg.guard_ms // 1000, sr * cfg.crossfade_ms // 1000
    out, at, log = x[:0], 0, []
    for i, ((a, b), kind) in enumerate(zip(pauses, kinds, strict=True)):
        same = sorted(have[j] for j, k in enumerate(kinds) if k == kind)
        rank = same.index(have[i]) / max(1, len(same) - 1)
        want = target_ms(kind, have[i], rank, cfg)
        is_join = any(a - 0.05 <= t <= b + 0.05 for t in joins)
        delta = sr * (want - have[i]) // 1000
        entry = {"start": a, "end": b, "kind": kind, "join": is_join, "before_ms": have[i], "target_ms": want}
        done = 0
        if delta < 0:
            first, last = round(a * 100), round(b * 100)
            core = max(_spans(db[first:last] < cfg.removable_db), key=lambda s: s[1] - s[0], default=(0, 0))
            lo = (first + core[0]) * hop + guard
            hi = (first + core[1]) * hop - guard
            cut = min(-delta, hi - lo - cross)
            if cut > 0:
                start = lo + (hi - lo - cut - cross) // 2
                out = _cross(np.concatenate([out, x[at : start + cross]]), x[start + cross + cut :][:cross], cross)
                at, done = start + cut + 2 * cross, -cut
        elif delta > 0 and is_join:
            middle = int((a + b) / 2 * sr)
            out = np.concatenate([out, x[at:middle], np.zeros(delta, x.dtype)])
            at, done = middle, delta
        log.append({**entry, "after_ms": have[i] + round(done * 1000 / sr)})
    return np.concatenate([out, x[at:]]), log


def _voiced(frame: np.ndarray, sr: int) -> float:
    """Height of the autocorrelation peak in the pitch range: near 1 for a vowel, low for breath and fricatives."""
    frame = frame - frame.mean()
    size = 2 * len(frame)
    ac = np.fft.irfft(np.abs(np.fft.rfft(frame, size)) ** 2)
    if ac[0] <= 0:
        return 0.0
    return float(ac[sr // 500 : sr // 75].max() / ac[0])


def find_breaths(x: np.ndarray, sr: int, cfg: PostConfig) -> list[dict]:
    """Unvoiced, mid-level sound in the core of a pause (``guard_ms`` in from both edges, so no onset or final is
    touched). Word timestamps are not used: a recogniser stretches words over pauses. ``high`` confidence needs a
    spectrum below the hiss of s and x."""
    db = frame_db(x, sr)
    hop, size, guard = sr // 100, sr * 30 // 1000, cfg.guard_ms // 10
    found = []
    for p, q in find_pauses(x, sr, cfg):
        first, last = round(p * 100) + guard, round(q * 100) - guard
        mask = np.zeros(max(0, last - first), bool)
        for i in range(first, last):
            frame = x[i * hop : i * hop + size].astype(np.float64)
            if db[i] > cfg.removable_db - 4 and len(frame) == size and _voiced(frame, sr) < 0.35:
                mask[i - first] = True
        for a, b in _spans(mask):
            if b - a < 8:
                continue
            part = x[(first + a) * hop : (first + b) * hop].astype(np.float64)
            power = np.abs(np.fft.rfft(part * np.hanning(len(part)))) ** 2 + 1e-12
            centroid = float((np.fft.rfftfreq(len(part), 1 / sr) * power).sum() / power.sum())
            found.append(
                {
                    "start": (first + a) / 100,
                    "end": (first + b) / 100,
                    "level_db": float(20 * np.log10(np.sqrt(np.mean(part**2)) + 1e-12)),
                    "centroid_hz": centroid,
                    "confidence": "high" if centroid < 4500 else "low",
                }
            )
    return found


def attenuate(x: np.ndarray, sr: int, regions: list[dict], cfg: PostConfig) -> np.ndarray:
    """Lower only the high-confidence regions, through a smooth gain envelope."""
    gain = np.ones(len(x))
    low = 10 ** (-cfg.breath_attenuation_db / 20)
    fade = sr * cfg.breath_fade_ms // 1000
    for r in regions:
        if r["confidence"] != "high":
            continue
        a, b = int(r["start"] * sr), min(len(x), int(r["end"] * sr))
        n = min(fade, (b - a) // 2)
        env = np.full(b - a, low)
        ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))
        env[:n] = 1 - (1 - low) * ramp
        env[len(env) - n :] = low + (1 - low) * ramp
        gain[a:b] = np.minimum(gain[a:b], env)
    return (x * gain).astype(x.dtype)
