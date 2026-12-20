from pathlib import Path
def edit(path, a, b):
    p = Path(path); s = p.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in s else "\n"
    a, b = a.replace("\n", nl), b.replace("\n", nl)
    assert s.count(a) == 1, a
    p.write_bytes(s.replace(a, b).encode("utf-8"))
M = "engine/src/mimvox_engine/vi_prosody.py"
edit(M, '"""Opt-in Vietnamese phrasing and pause planning (``MIMVOX_VI_PROSODY=1``).',
        '"""Opt-in Vietnamese phrasing (``MIMVOX_VI_PROSODY=1``) and, separately, pause planning (``MIMVOX_VI_PAUSES=1``).')
edit(M, 'def prepare_text(', 'def pauses_enabled(lang: str) -> bool:\n    return lang == "vi" and os.environ.get("MIMVOX_VI_PAUSES", "") == "1"\n\n\ndef prepare_text(')
edit("engine/src/mimvox_engine/tts.py", "    if planned and segs:\n", "    if vi_prosody.pauses_enabled(lang) and segs:\n")
edit("engine/tests/test_vi_prosody.py", '    assert vi_prosody.enabled("vi") and not vi_prosody.enabled("en")\n',
     '    assert vi_prosody.enabled("vi") and not vi_prosody.enabled("en")\n    assert not vi_prosody.pauses_enabled("vi")\n')
