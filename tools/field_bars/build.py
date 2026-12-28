"""Reproduce inline program and artwork pins with GNU binutils and the USA game."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
from mod_editor.core.nfl2k5_cave_oracle import XbeImage, RETAIL_SHA256
from mod_editor.core import nfl2k5_kick_meter_2026 as km

ENERGY = {'button': (0xf97f0,352),'bars': (0xf9dd0,368),'queue':(0xfa0b0,448)}
KICK = {'flat':(0xbabaf,51),'setup':(0xbaad5,102),'setup2':(0xbabe2,158),'gate':(0xbb2e1,6),
        'wind':(0xbb32b,99),'draw':(0xbb3d6,5)}
GAME = ROOT/'extracted/ESPN NFL 2K5 (USA)'


def assemble():
    result = {}
    with tempfile.TemporaryDirectory() as folder:
        def run(*args):
            subprocess.run(args,cwd=folder,check=True)
        for name, spans in [('bars',ENERGY),('kick',KICK)]:
            run('as','--32','--defsym','XS=0x3f000000','--defsym','SCALE=0x3f800000','--defsym','WIDTH=0x3e940000',
                HERE/(name+'.s'),'-o','code.o')
            run('ld','-m','elf_i386','-e','0',*(f'--section-start=.{s}={va:#x}'
                for s,(va,n) in spans.items()),'code.o','-o','linked')
            for s,(va,n) in spans.items():
                run('objcopy','-O','binary','-j','.'+s,'linked','raw')
                data=(Path(folder)/'raw').read_bytes()
                assert 0<len(data)<=n, (s,len(data),n)
                result[va]=data.ljust(n,b'\x90')
    return result


def generate():
    from mod_editor.core import nfl2k5_field_bars_look as look
    retail = (GAME/'default.xbe').read_bytes()
    assert km.sha(retail)==RETAIL_SHA256
    image = XbeImage(retail)
    wide = assemble()
    lines=['# Begin compiled','_PROGRAM = {']
    for k,v in wide.items():
        pin=km.sha(image.read(k,len(v)))
        lines.append(f'    {k:#x}: ("{pin}", bytes.fromhex(')
        lines.extend(f'        "{v[i:i+48].hex()}"' for i in range(0,len(v),48))
        lines.append('    )),')
    lines+=['}','_SCENES = {']
    with km._outer_image()(GAME) as archive:
        entry = archive.entries[346]
        hud = archive.read(entry.virtual_offset,entry.size)
    for k,span in look._extract(hud).items():
        new=look.compile_scene(k,span)
        lines.append(f'    {k}: "{km.sha(new)}",')
    return '\n'.join(lines+['}','# End compiled'])


if __name__=='__main__':
    sys.dont_write_bytecode = True
    path=ROOT/'mod_editor/core/nfl2k5_field_bars_look.py'
    src=path.read_text()
    path.write_text(src.split('# Begin compiled')[0]+generate()+src.split('# End compiled')[1])
