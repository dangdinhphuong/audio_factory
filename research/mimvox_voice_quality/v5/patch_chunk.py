from pathlib import Path
p = Path("mimvox/engine/src/mimvox_engine/vi_prosody.py"); s = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
s += '''

_PHRASE = re.compile(r"(?<=[,;:])\\s+|\\s+(?=(?:nhưng mà|xong rồi|cho nên|thế nên|tại vì|bởi vì|hoặc là|và nó)(?!\\w))")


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
'''
p.write_bytes(s.encode("utf-8"))
q = Path("mimvox/engine/src/mimvox_engine/tts.py"); v = q.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in v else "\n"
old = "    if vi_prosody.pauses_enabled(lang) and segs:"
assert v.count(old) == 1
new = nl.join(["    most = vi_prosody.chunk_syllables() if planned else 0",
               "    if most and segs:",
               "        sentences = [s for par in spoken_text.split(\"\\n\\n\") for s in _split_sentences(par)]",
               "        segs = [Segment(c, PAUSE_SENTENCE_MS) for c in vi_prosody.chunk_text(sentences, most)]",
               old])
q.write_bytes(v.replace(old, new).encode("utf-8"))
t = Path("mimvox/engine/tests/test_vi_prosody.py"); u = t.read_bytes().decode("utf-8").replace("\r\n", "\n")
u += '''

def test_chunks_keep_sentences_whole_and_within_the_limit():
    sentences = ["một hai ba bốn.", "năm sáu bảy.", "a b c d e f, g h i j nhưng mà k l m n."]
    got = vi_prosody.chunk_text(sentences, 8)
    assert got[0] == "một hai ba bốn. năm sáu bảy."
    assert all(len(c.split()) <= 8 for c in got)
    assert " ".join(got).split() == " ".join(sentences).split()
'''
t.write_bytes(u.encode("utf-8"))
