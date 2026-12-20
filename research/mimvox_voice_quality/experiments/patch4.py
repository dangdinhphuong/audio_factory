import re
from pathlib import Path
p = Path("mimvox/engine/src/mimvox_engine/vi_prosody.py"); s = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
start, end = s.index("def prepare_text("), s.index("@dataclass")
new = '''def prepare_text(text: str) -> str:
    """Punctuate unpunctuated lines and join consecutive lines; only a blank line stays a paragraph break.

    A newline is a paragraph end to the engine (a long pause), so it must not survive inside a paragraph.
    """
    out = []
    for block in re.split(r"\\n\\s*\\n", text.replace("\\r\\n", "\\n")):
        lines = []
        for line in block.split("\\n"):
            line = re.sub(r"\\s+", " ", line).strip().lstrip(".,;:!? ")
            if not line:
                continue
            if not re.search(r"[,.;:!?…]", line[:-1]):
                line = _FINAL.sub(r"\\1.", line)
                line = _BEFORE.sub(", ", line)
            if not line.endswith(_END):
                line += "."
            lines.append(line)
        if lines:
            out.append(" ".join(lines))
    return "\\n\\n".join(out)


'''
s = s[:start] + new + s[end:]
s = s.replace("LINE_GROUP_WORDS = 40\n", "").replace("the grouping of lines", "the joining of lines")
p.write_bytes(s.encode("utf-8"))
t = Path("mimvox/engine/tests/test_vi_prosody.py"); u = t.read_bytes().decode("utf-8").replace("\r\n", "\n")
u += '''

def test_consecutive_lines_stay_one_paragraph():
    got = vi_prosody.prepare_text("\\n".join(["một hai ba bốn năm sáu"] * 12))
    assert "\\n" not in got
    assert all(s.pause == 200 for s in tts.segment_text(got, lambda t: len(t))[:-1])
'''
t.write_bytes(u.encode("utf-8"))
