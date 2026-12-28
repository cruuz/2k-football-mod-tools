#!/usr/bin/env python3
"""b81: the smooth helmet cards of Team Select (no colour steps), put into an extracted SOFTDRINK source folder.

  smooth_cards.py --pins ART              the approved pictures ART/<kit>.png (256) and <kit>_128.png become the pinned ones (author's step)
  smooth_cards.py --sources DIR --art ART the project's card pictures are replaced, a few seconds
  smooth_cards.py --disc DISC             the cards on a finished disc are the pinned ones

The list is data/nfl2k5_b81_art_cards.json, rows with ``smooth``. A picture is replaced only when it is the one the new card
was measured against, or an earlier card of this list (RGBA SHA-256); with any other picture in its place nothing at all is written. The files of a source
folder can be hard links into older folders, so a new file takes the old one's name and the old folder keeps its picture.
"""
import argparse, hashlib, json, os, sys
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PINS = ROOT / 'data/nfl2k5_b81_art_cards.json'
PROJECTS = ('SOFTDRINK-league-project.json', 'assets/documents/league-project.json', 'assets/documents/frozen-project.json')


def pixels(array):
    return hashlib.sha256(np.ascontiguousarray(np.asarray(array, dtype=np.uint8)).tobytes()).hexdigest()


def picture(path):
    with Image.open(path) as image:
        return pixels(image.convert('RGBA'))


def file_of(name):                                  # helm_h00_6_256 -> 00H6.png, helm_h00_6_128 -> 00H6_128.png
    _, code, style, size = name.split('_')
    return f"{code[1:]}{code[0].upper()}{style}{'' if size == '256' else '_128'}.png"


def smooth_rows(doc=None):
    doc = doc or json.loads(PINS.read_text(encoding='utf-8'))
    return {name: row for name, row in sorted(doc['cards'].items()) if row.get('smooth')}


def set_pins(art):
    doc = json.loads(PINS.read_text(encoding='utf-8'))
    for name, row in doc['cards'].items():
        file = Path(art) / file_of(name)
        if not (name.startswith('helm_') and file.is_file()):
            continue
        with Image.open(file) as image:
            new = np.asarray(image.convert('RGBA'), dtype=np.uint8)
        size = int(name.rsplit('_', 1)[1])
        if new.shape != (size, size, 4) or len(np.unique(new.reshape(-1, 4), axis=0)) > 256:
            raise SystemExit(f'{file}: this card is {size}x{size} with at most 256 colours')
        if not row.get('smooth'):                   # a second run keeps the picture the first one replaced
            row.update(source_rgba_sha256=row['new_rgba_sha256'], smooth=True)
        elif row['new_rgba_sha256'] != pixels(new):  # drawn again after a helmet changed: a folder with the earlier card is fine too
            row['earlier'] = sorted(set(row.get('earlier', [])) | {row['new_rgba_sha256']})
        row.update(new_rgba_sha256=pixels(new))
    PINS.write_text(json.dumps(doc, indent=1, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    return len(smooth_rows(doc))


def install(sources, art, dry_run=False):
    """(pictures replaced, problems); with a problem nothing is written."""
    sources, art, rows = Path(sources), Path(art), smooth_rows()
    project = json.loads((sources / PROJECTS[0]).read_text(encoding='utf-8'))
    edits = {f"helm_{'h' if e['side'] == 'home' else 'a'}{e['asset_code']}_{int(e['style'])}_{int(e['resolution'])}": e['png'] for e in project['edits']
             if e.get('kind') == 'team_select' and e['family'] == 'helm'}
    plan, problems, used = [], [], {}
    for e in project['edits']:
        used[str(e.get('png'))] = used.get(str(e.get('png')), 0) + 1
    for name, row in rows.items():
        new = art / file_of(name)
        if name not in edits:
            problems.append(f'{name}: the project has no such card'); continue
        old = Path(edits[name].replace('@pack', str(sources))); have = picture(old)
        if have == row['new_rgba_sha256']:
            continue
        if have not in (row['source_rgba_sha256'], *row.get('earlier', [])):
            problems.append(f'{name}: another picture is in its place ({old.name})')
        elif not new.is_file() or picture(new) != row['new_rgba_sha256']:
            problems.append(f'{name}: {new} is not the approved picture')
        elif used[edits[name]] != 1:
            problems.append(f'{name}: {old.name} also serves another edit')
        else:
            plan.append((new, old))
    if problems or dry_run:
        return len(plan), problems
    for new, old in plan:
        temp = old.with_name(old.name + '.new')
        temp.write_bytes(new.read_bytes()); os.replace(temp, old)
    return len(plan), []


def disc_misses(disc):
    """The cards on a finished disc that are neither the pinned ones nor their sharp versions of the new menus."""
    sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
    from mod_editor.core import nfl2k5_menu_helmet_w2026 as slots
    from nfl2k5_playbook_position_recode import OuterImage
    out = []
    with OuterImage(Path(disc), writable=False) as archive:
        for name, row in smooth_rows().items():
            _, span = slots.locate(archive, 'logos' if name.endswith('_256') else 'logos128', name.rsplit('_', 1)[0])
            indices, palette, _ = slots.read_slot(span)
            if pixels(palette[indices]) != row['new_rgba_sha256']:
                out.append(name)
        if out:      # b82: the menus put the same helmets with sharp marks over these cards; only a slot that holds exactly such a picture counts
            from mod_editor.core import nfl2k5_sharp_helmets as sharp
            size = {'logos': '_256', 'logos128': '_128'}
            sharper = {member.split('/')[1] + size[member.split('/')[0]] for *_, member, state in sharp._slots(archive) if state == 'applied'}
            out = [name for name in out if name not in sharper]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pins'); ap.add_argument('--sources'); ap.add_argument('--art'); ap.add_argument('--disc'); ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(argv)
    if a.pins:
        print(set_pins(a.pins), 'smooth cards pinned')
    if a.sources:
        if not a.art:
            ap.error('--sources needs --art')
        count, problems = install(a.sources, a.art, a.dry_run)
        print('\n'.join(problems) if problems else f"{count} pictures {'would be ' if a.dry_run else ''}replaced, {len(smooth_rows()) - count} already in place")
        if problems:
            return 1
    if a.disc:
        wrong = disc_misses(a.disc); print(f'{len(smooth_rows()) - len(wrong)} of {len(smooth_rows())} smooth cards on the disc', *wrong, sep='\n  ')
        return bool(wrong)
    return 0


if __name__ == '__main__':
    sys.exit(main())
