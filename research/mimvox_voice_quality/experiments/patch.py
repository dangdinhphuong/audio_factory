from pathlib import Path
p = Path("engine/src/mimvox_engine/tts.py")
s = p.read_bytes().decode("utf-8")
def sub(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)
nl = "\r\n" if "\r\n" in s else "\n"
sub('last = re.findall(r"[A-Za-zÀ-ž.]+$", par[start : m.start()])',
    '# Vietnamese letters (ơ, ư, ẹ, ộ...) too: without them "đẹp." reads as the one-letter abbreviation "p."' + nl +
    '        last = re.findall(r"[A-Za-zÀ-žƠơƯưḀ-ỿ.]+$", par[start : m.start()])')
sub('    segs = segment_text(text, backend.count_tokens, supported=backend.marks)',
    nl.join(['    planned = vi_prosody.enabled(lang)',
             '    spoken_text = vi_prosody.prepare_text(text) if planned else text',
             '    segs = segment_text(spoken_text, backend.count_tokens, supported=backend.marks)',
             '    if planned and segs:',
             '        profile = await aio.run_io(vi_prosody.VoiceStyleProfile.load, ref)',
             '        segs = vi_prosody.apply_pauses(segs, profile)']))
sub('    rvc,' + nl + '    speech,' + nl, '    rvc,' + nl + '    speech,' + nl)
sub('    voices,' + nl, '    vi_prosody,' + nl + '    voices,' + nl)
p.write_bytes(s.encode("utf-8"))
