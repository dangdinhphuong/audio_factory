"""Opt-in Vietnamese phrasing (``MIMVOX_VI_PROSODY=1``) and, separately, pause planning (``MIMVOX_VI_PAUSES=1``).

It only changes punctuation, the joining of lines and the silence between segments: never a word, so tones are
untouched. OmniVoice takes no pitch, energy or emotion input, so none is planned here.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

PROFILE_VERSION = 1
MIN_PAUSES = 4  # fewer measured pauses than this say nothing about a speaker's habit

_FINAL = re.compile(r"(?<!\w)(ạ|nha|nhé|nhá|ơi)(?![\w,.;:!?…])(?=\s+\w)", re.IGNORECASE)
_BEFORE = re.compile(
    r"(?<=\w)\s+(?=(?:nhưng mà|xong rồi|cho nên|thế nên|tại vì|bởi vì|thế nhưng|tuy nhiên)(?!\w))", re.IGNORECASE
)
_END = (".", "!", "?", "…", ",", ";", ":")


def enabled(lang: str) -> bool:
    return lang == "vi" and os.environ.get("MIMVOX_VI_PROSODY", "") == "1"


def pauses_enabled(lang: str) -> bool:
    return lang == "vi" and os.environ.get("MIMVOX_VI_PAUSES", "") == "1"


def prepare_text(text: str) -> str:
    """Punctuate unpunctuated lines and join consecutive lines; only a blank line stays a paragraph break.

    A newline is a paragraph end to the engine (a long pause), so it must not survive inside a paragraph.
    """
    out = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = []
        for line in block.split("\n"):
            line = re.sub(r"\s+", " ", line).strip().lstrip(".,;:!? ")
            if not line:
                continue
            if not re.search(r"[,.;:!?…]", line[:-1]):
                line = _FINAL.sub(r"\1.", line)
                line = _BEFORE.sub(", ", line)
            if not line.endswith(_END):
                line += "."
            lines.append(line)
        if lines:
            out.append(" ".join(lines))
    return "\n\n".join(out)


@dataclass
class VoiceStyleProfile:
    """How a reference speaker paces themself. Built once per clip and cached next to it."""

    version: int
    sig: list[int]
    duration_s: float
    voice_activity_ratio: float
    pause_count: int
    pause_ms: dict[str, int]  # clause, sentence, strong, paragraph; empty when too few pauses were measured

    @classmethod
    def from_audio(cls, x: np.ndarray, sr: int, sig: list[int] | None = None) -> VoiceStyleProfile:
        hop = max(1, sr // 100)
        n = len(x) // hop
        pauses: list[int] = []
        ratio = 0.0
        if n:
            rms = np.sqrt(np.mean(np.square(x[: n * hop].reshape(n, hop)), axis=1))
            db = 20 * np.log10(rms + 1e-9)
            speech = db > np.percentile(db, 95) - 30
            idx = np.flatnonzero(speech)
            if len(idx):
                ratio = float(speech[idx[0] : idx[-1] + 1].mean())
                pauses = [int(g - 1) * 10 for g in np.diff(idx) if 100 <= (g - 1) * 10 <= 2000]
        ms = {}
        if len(pauses) >= MIN_PAUSES:
            q = np.percentile(pauses, [25, 50, 75, 90])
            ms = {k: int(v) for k, v in zip(("clause", "sentence", "strong", "paragraph"), q, strict=True)}
        return cls(PROFILE_VERSION, sig or [], round(len(x) / sr, 3), round(ratio, 3), len(pauses), ms)

    @classmethod
    def load(cls, ref: str | Path) -> VoiceStyleProfile:
        """The profile of the voice whose reference is ``ref``. The longer media pool beside it is preferred."""
        ref = Path(ref)
        pool = ref.with_name("reference_media.wav")
        clip = pool if pool.is_file() else ref
        st = clip.stat()
        sig = [st.st_mtime_ns, st.st_size]
        cache = clip.with_name(clip.stem + ".style.json")
        try:
            got = cls(**json.loads(cache.read_text(encoding="utf-8")))
            if got.version == PROFILE_VERSION and got.sig == sig:
                return got
        except (OSError, ValueError, TypeError):
            pass
        x, sr = sf.read(clip, dtype="float32", always_2d=True)
        got = cls.from_audio(x.mean(axis=1), sr, sig)
        try:
            cache.write_text(json.dumps(asdict(got), indent=1), encoding="utf-8")
        except OSError:
            pass  # a read-only voice folder only costs the re-analysis
        return got


def pause_for(text: str, fallback: int, profile: VoiceStyleProfile) -> int:
    """The speaker's own pause for how this segment ends; ``fallback`` when the profile cannot say."""
    if not profile.pause_ms:
        return fallback
    end = text.rstrip("\"'”’»)] ")[-1:]
    if end in (",", ";", ":"):
        kind = "clause"
    elif end in ("!", "?", "…"):
        kind = "strong"
    elif end == ".":
        kind = "sentence"
    else:
        return fallback  # cut inside a sentence: keep the engine's own short gap
    # An engine pause longer than its sentence pause marks a paragraph end.
    if kind != "clause" and fallback >= 480:
        kind = "paragraph"
    return profile.pause_ms[kind]


def apply_pauses(segs: list, profile: VoiceStyleProfile) -> list:
    """The same ``Segment`` tuples with the speaker's pauses."""
    return [s._replace(pause=pause_for(s.text, s.pause, profile)) for s in segs]


def tight_enabled(lang: str) -> bool:
    return lang == "vi" and os.environ.get("MIMVOX_VI_TIGHT", "") == "1"


LEAD_MS, TAIL_MS = 40, 100  # silence always kept before and after speech, so no sound is clipped
MIN_GAP_MS = 150  # shorter gaps are stop consonants, not pauses


def _speech_runs(x: np.ndarray, sr: int) -> list[tuple[int, int]]:
    """Sample spans of sound, split at gaps of at least MIN_GAP_MS. The threshold is relative to the clip's own
    level, low enough that breaths, fricatives and decaying finals count as sound."""
    hop = max(1, sr // 100)
    n = len(x) // hop
    if not n:
        return []
    rms = np.sqrt(np.mean(np.square(x[: n * hop].reshape(n, hop)), axis=1))
    db = 20 * np.log10(rms + 1e-9)
    # 35 dB under the loud frames, raised above the noise floor of a recording (never closer than 25 dB to speech)
    loud, floor = np.percentile(db, 95), np.percentile(db, 2)
    idx = np.flatnonzero(db > max(loud - 35, min(floor + 10, loud - 25), -70))
    if not len(idx):
        return []
    cuts = np.flatnonzero((np.diff(idx) - 1) * 10 >= MIN_GAP_MS)
    starts = [idx[0], *idx[cuts + 1]]
    ends = [*idx[cuts], idx[-1]]
    return [(int(a) * hop, (int(b) + 1) * hop) for a, b in zip(starts, ends, strict=True)]


def silences_ms(x: np.ndarray, sr: int) -> list[int]:
    """The pauses inside a clip."""
    runs = _speech_runs(x, sr)
    return [round((b[0] - a[1]) * 1000 / sr) for a, b in zip(runs, runs[1:])]


def pace_targets(existing: list[int], reference: list[int]) -> list[int]:
    """One target per pause, by rank: the k-th shortest gets the reference's value at the same quantile, so the
    result keeps the reference's variety instead of one fixed length. A pause is only ever shortened here."""
    if not existing or not reference:
        return list(existing)
    order = np.argsort(existing, kind="stable")
    wanted = np.quantile(reference, (np.arange(len(existing)) + 0.5) / len(existing))
    out = list(existing)
    for rank, i in enumerate(order):
        out[i] = min(existing[i], int(wanted[rank]))
    return out


def reshape_pauses(x: np.ndarray, sr: int, targets: list[int], fade_in_ms: int = 60, fade_out_ms: int = 120):
    """``x`` with its k-th pause cut to ``targets[k]`` ms (never below the kept margins), edges trimmed to the
    margins. Only the middle of a silence is removed; a pause already at its target is copied unchanged."""
    runs = _speech_runs(x, sr)
    if not runs:
        return x
    lead, tail = sr * LEAD_MS // 1000, sr * TAIL_MS // 1000

    def fade(part: np.ndarray, ms: int, out: bool) -> None:
        n = min(len(part), sr * ms // 1000)
        if n:
            ramp = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))).astype(part.dtype)
            if out:
                part[len(part) - n :] *= ramp[::-1]
            else:
                part[:n] *= ramp

    pieces: list[np.ndarray] = []
    at = max(0, runs[0][0] - lead)
    cut_before = True  # the start of the clip is a cut too
    for k, (a, b) in enumerate(zip(runs, runs[1:])):
        gap = b[0] - a[1]
        want = max(lead + tail, sr * targets[k] // 1000) if k < len(targets) else gap
        if want >= gap:
            continue
        part = np.array(x[at : a[1] + tail])
        if cut_before:
            fade(part, fade_in_ms, out=False)
        fade(part, fade_out_ms, out=True)
        pieces += [part, np.zeros(want - tail - lead, x.dtype)]
        at, cut_before = b[0] - lead, True
    part = np.array(x[at : min(len(x), runs[-1][1] + tail)])
    if cut_before:
        fade(part, fade_in_ms, out=False)
    fade(part, fade_out_ms, out=True)
    return np.concatenate([*pieces, part])


def join_pause_ms(target_ms: int) -> int:
    """Silence to insert between two reshaped chunks: max(0, target - what the margins already give)."""
    return max(0, target_ms - LEAD_MS - TAIL_MS)


def reference_pauses(ref: str | Path) -> list[int]:
    """The pauses of this voice's longest recording, the source of every live pause target."""
    ref = Path(ref)
    pool = ref.with_name("reference_media.wav")
    x, sr = sf.read(pool if pool.is_file() else ref, dtype="float32", always_2d=True)
    return silences_ms(x.mean(axis=1), sr)


def shape_chunk(x: np.ndarray, sr: int, reference: list[int]) -> tuple[np.ndarray, int]:
    """One generated chunk and the silence to append to it. Inner pauses are capped at the speaker's 90th
    percentile; the join gets only what the kept margins lack to reach the speaker's median."""
    if not reference:
        return x, -1
    cap = int(np.percentile(reference, 90))
    x = reshape_pauses(x, sr, [min(p, cap) for p in silences_ms(x, sr)])
    return x, join_pause_ms(int(np.median(reference)))


def add_room_tone(
    x: np.ndarray, sr: int, reference: np.ndarray, seed: int = 0, gain_db: float = 0.0
) -> np.ndarray:
    """``x`` over a steady noise bed with the level and spectrum of the quietest moments of ``reference`` (same
    sample rate), so a pause sounds like the room and not like the signal being switched off."""
    size = 1024
    frames = np.lib.stride_tricks.sliding_window_view(reference, size)[:: size // 2]
    rms = np.sqrt(np.mean(np.square(frames), axis=1))
    frames, rms = frames[rms > 1e-6], rms[rms > 1e-6]  # digital silence says nothing about the room
    if not len(rms):
        return x
    quiet = frames[rms <= np.percentile(rms, 5)]
    window = np.hanning(size)
    magnitude = np.sqrt(np.mean(np.square(np.abs(np.fft.rfft(quiet * window, axis=1))), axis=0))
    rng = np.random.default_rng(seed)  # seeded: the same file every run
    hop = size // 2
    bed = np.zeros(len(x) + size)
    for at in range(0, len(x), hop):
        phase = np.exp(2j * np.pi * rng.random(len(magnitude)))
        # sine window on both sides of the overlap keeps the noise power constant
        bed[at : at + size] += np.fft.irfft(magnitude * phase, size) * np.sin(np.pi * np.arange(size) / size)
    bed = bed[: len(x)]
    want = np.sqrt(np.mean(np.square(quiet)))
    bed *= want / (np.sqrt(np.mean(np.square(bed))) + 1e-12)
    # match the reference's loudness relation: its room relative to its speech, applied to x's speech
    bed *= np.percentile(np.abs(x), 99) / (np.percentile(np.abs(reference), 99) + 1e-12)
    return (x + bed * 10 ** (gain_db / 20)).astype(x.dtype)


_PHRASE = re.compile(r"(?<=[,;:])\s+|\s+(?=(?:nhưng mà|xong rồi|cho nên|thế nên|tại vì|bởi vì|hoặc là|và nó)(?!\w))")


def chunk_syllables() -> int:
    """Largest chunk in syllables (``MIMVOX_VI_CHUNK_SYLLABLES``); 0 keeps the engine's own segmentation."""
    value = os.environ.get("MIMVOX_VI_CHUNK_SYLLABLES", "")
    return int(value) if value.isdigit() else 0


def chunk_text(sentences: list[str], most: int) -> list[str]:
    """Whole sentences packed to at most ``most`` syllables (written words). Only a sentence that is itself too long
    is cut, at a comma or a connective, never inside a phrase."""
    units: list[str] = []
    for sentence in sentences:
        if len(sentence.split()) <= most:
            units.append(sentence)
            continue
        part = ""
        for phrase in _PHRASE.split(sentence):
            if part and len(part.split()) + len(phrase.split()) > most:
                units.append(part)
                part = phrase
            else:
                part = f"{part} {phrase}".strip()
        units.append(part)
    chunks: list[str] = []
    for unit in units:
        if chunks and len(chunks[-1].split()) + len(unit.split()) <= most:
            chunks[-1] += " " + unit
        else:
            chunks.append(unit)
    return chunks
