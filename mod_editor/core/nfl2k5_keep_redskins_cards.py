"""Keep Washington Redskins, modern form: the Team Select uniform, helmet and small helmet cards of the finished kits.

The cards are shared menu slots of fixed size. Each one is written only over the retail disc's own card (the league
project's Commanders cards are left out of such a build) with a reviewed picture from ``data/nfl2k5_keep_redskins_2026``,
and is read back. Any other picture in a slot stays as it is and is named in the receipt.

The black helmet's large and middle cards ship as no picture: ``black_helmet`` turns the shell and the mask of the user's
own retail card black while building. The club's mark on that card, its feathers and the bar below are not touched.

The burgundy helmet's own cards (style 0, large and small) are not in the list: the retail disc's cards already show that
helmet with the club's mark, better than a new render would.

Not yet seen in the game by the SOFTDRINK tester; checked offline from the written slots.
"""
from __future__ import annotations

import hashlib
import io
from pathlib import Path

from . import nfl2k5_keep_redskins as keep
from . import nfl2k5_menu_helmet_w2026 as slots

sha = lambda data: hashlib.sha256(data).hexdigest()


class RedskinsCardsError(ValueError):
    """The menu card work stopped; the caller's copy keeps the cards it had."""


def require(ok, message):
    if not ok:
        raise RedskinsCardsError(message)


def compile_card(span: bytes, picture: bytes) -> bytes:
    """One menu slot with the reviewed picture in it; its size and layout stay."""
    import numpy as np
    from PIL import Image
    with Image.open(io.BytesIO(picture)) as image:
        rgba = np.asarray(image.convert("RGBA"))
    indices, _palette, base = slots.read_slot(span)
    require(indices.shape == rgba.shape[:2], "the menu card picture has another size than its slot")
    return slots.requantise(span, rgba, base)


def black_helmet(rgba, *, faces_right: bool):
    """The retail burgundy helmet card with a black shell and a black mask. ``rgba``: a square card, any size.

    Measured on the 256 pixel card that faces left (the other side is its mirror picture): the round mark is an ellipse
    about (177, 55.5); the helmet ends above row 160, where the retail bar begins; the gold mask lies left of the mark."""
    import numpy as np
    image = np.asarray(rgba, dtype=np.float64)
    size = image.shape[0]
    require(image.shape == (size, size, 4) and size % 128 == 0, "not a square helmet card")
    image = (image[:, ::-1] if faces_right else image).copy()
    y, x = np.mgrid[:size, :size]
    x, y = (x + .5) * 256 / size, (y + .5) * 256 / size
    red, green, blue = image[..., 0], image[..., 1], image[..., 2]
    high, low = np.maximum(image[..., :3].max(-1), 1), image[..., :3].min(-1)
    helmet = np.arange(size)[:, None] < 160 * size // 256
    mark = ((x - 177) / 44.5) ** 2 + ((y - 55.5) / 41) ** 2 < 1
    # burgundy paint: red stands out, green and blue do not differ (they do in the gold of the ring and the feathers)
    paint = np.clip(((red - green) / high - .04) / .14, 0, 1) * np.clip(1 - ((green - blue) / high - .12) / .3, 0, 1)
    paint = paint * ~mark * helmet
    shell = np.minimum(255, low * 1.05 + (red - low) * .17 + 4)          # the white light on the shell stays
    mask = np.clip(((np.minimum(red, green) - blue) / high - .05) / .2, 0, 1)
    mask = mask * ((x < 126) | ((x < 150) & (y > 104))) * helmet
    metal = np.minimum(255, blue * .35 + high * high / 65025 * 70 + 6)
    weight = np.maximum(paint, mask)[..., None]
    black = np.where(mask > paint, metal, shell)[..., None] * np.array([1, 1, 1.03])
    image[..., :3] = image[..., :3] * (1 - weight) + black * weight
    result = np.floor(image.clip(0, 255) + .5).astype(np.uint8)
    return np.ascontiguousarray(result[:, ::-1] if faces_right else result)


def compile_black_helmet(span: bytes, *, faces_right: bool) -> bytes:
    """The user's own retail helmet card, black, in its slot."""
    indices, palette, base = slots.read_slot(span)
    return slots.requantise(span, black_helmet(palette[indices], faces_right=faces_right), base)


def compile_row(card: dict, span: bytes) -> bytes:
    """What a build writes into the slot of one manifest row."""
    if "file" in card:
        return compile_card(span, keep.picture_bytes(card["file"]))
    require(card.get("made_from_disc") == "black_helmet", f"{card['member']}: the menu card has no picture")
    return compile_black_helmet(span, faces_right=card["member"].startswith("helm_a"))


def plan_archive(archive, cards=None):
    """([(offset, before, after)], rows): what a build writes, without writing it."""
    plan, rows = [], []
    for card in keep.manifest().get("cards", ()) if cards is None else cards:
        at, before = slots.locate(archive, card["aggregate"], card["member"])
        digest = sha(before)
        row = dict(aggregate=card["aggregate"], member=card["member"], before_sha256=digest)
        if digest == card["applied_sha256"]:
            rows.append(dict(row, state="applied", written=0))
        elif digest != card["retail_sha256"]:
            rows.append(dict(row, state="other_picture", written=0))
        else:
            after = compile_row(card, before)
            require(sha(after) == card["applied_sha256"], f"{card['member']}: the menu card differs from its pin")
            plan.append((at, before, after))
            rows.append(dict(row, state="applied", written=1, after_sha256=card["applied_sha256"]))
    return plan, rows


def apply_to_image(target) -> dict:
    """Build-only: ``target`` is the caller's disposable output image."""
    from tools.nfl2k5_playbook_position_recode import OuterImage
    with OuterImage(Path(target), writable=True) as archive:
        plan, rows = plan_archive(archive)
        attempted = []
        try:
            for at, before, after in plan:
                attempted.append((at, before))
                require(archive.write(at, after) == len(after), "short menu card write")
                require(archive.read(at, len(after)) == after, "a menu card's read-back differs")
        except BaseException:
            for at, before in reversed(attempted):
                archive.write(at, before)
            raise
    if not rows:      # no reviewed card pictures in this Studio: the menus keep the retail disc's own Redskins cards
        return dict(state="retail_cards", written=0, slots=[], left_as_they_were=[], runtime_witnessed=False)
    left = [row["member"] for row in rows if row["state"] != "applied"]
    return dict(state="applied" if not left else "partial", written=len(plan), slots=rows,
                left_as_they_were=left, runtime_witnessed=False)
