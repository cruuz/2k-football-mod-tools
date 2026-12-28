"""Regenerate the USA patch and /73 pins using GNU binutils and the retail extraction."""
from pathlib import Path
import subprocess
import tempfile
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
from mod_editor.core.nfl2k5_cave_oracle import XbeImage, RETAIL_SHA256
from mod_editor.core import nfl2k5_kick_meter_2026 as km

SPANS = {'height':(0xf82ef,8), 'level':(0xf844d,6),
         'arrow':(0xf9a45,699), 'name':(0xf9d4f,120), 'collect':(0xfa39a,5)}
GAME = ROOT/'extracted/ESPN NFL 2K5 (USA)'


def assemble():
    result = {}
    with tempfile.TemporaryDirectory() as folder:
        def run(*args):
            subprocess.run(args,cwd=folder,check=True)
        run('as','--32','--defsym','XS=0x3f000000','--defsym','LEFT=0','--defsym','RIGHT=0x44200000','--defsym','FONTX=0x3ea80000',
            HERE/'label.s','-o','code.o')
        run('ld','-m','elf_i386','-e','0',*(f'--section-start=.{s}={va:#x}'
            for s,(va,n) in SPANS.items()),'code.o','-o','linked')
        for s,(va,n) in SPANS.items():
            run('objcopy','-O','binary','-j','.'+s,'linked','raw')
            data=(Path(folder)/'raw').read_bytes()
            assert 0<len(data)<=n, (s,len(data),n)
            result[va]=data.ljust(n,b'\x90')
    return result


def generate():
    from mod_editor.core import nfl2k5_player_label_look as look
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
    lines.append('}')
    with km._outer_image()(GAME) as arc:
        span = arc.read(arc.entries[346].virtual_offset+look.OFFSET,look.SIZE)
    lines.append(f'RETAIL = "{km.sha(span)}"')
    lines.append(f'APPLIED = "{km.sha(look.compile_scene(span))}"')
    return '\n'.join(lines+['# End compiled'])


if __name__=='__main__':
    path=ROOT/'mod_editor/core/nfl2k5_player_label_look.py'
    src=path.read_text()
    path.write_text(src.split('# Begin compiled')[0]+generate()+src.split('# End compiled')[1])
