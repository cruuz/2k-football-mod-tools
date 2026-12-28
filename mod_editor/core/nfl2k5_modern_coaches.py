"""Modern head coaches: the 2026 head coach of every club on the sideline and in the Coach Matchup / VIP pictures.

Every club's head coach is one model, ``cNN.iff`` (NN = the club's 2K5 asset code, the coach record's ``+0x18`` body
id: ``c00.iff`` Arizona ... ``c30.iff`` Cleveland, ``c37.iff`` Houston), chunk 0, scene ``coach``: three shapes
(``coachBodyGrp1``, ``coachLodGrp1``, ``coachHeadGrp1``) and nine embedded P8 textures. Five of them carry the look
this option changes, each refit in place at its retail size and format (full mip chain, one 256-entry palette):

* ``shirtShader1`` (128x128): the polo / quarter-zip in the 2026 top colour, thin trims in the accent; the cap the
  capped coaches wear (``hatShader1``) samples the patch u 0.83-0.99, v 0.00-0.17 of this texture, painted in the
  cap colour. Fabric folds keep the retail shading.
* ``jacketShader1`` (128x128): the full-zip sideline jacket in the same colours.
* ``shirtLogoShader1`` / ``jacketLogoShader1`` (one 64x64 texture): the chest mark becomes the club's 2026 logo
  (the 2004 maker mark is gone). The other chest logo and the cap logo (``teamLogoShader1``, ``hatLogoShader1``)
  have no embedded texture: the game binds them at run time and this option does not touch them.
* ``accessoriesShader1`` (128x64): the headset half (x < 64) becomes an unbranded matte black headset (the 2004
  earcup and band marks are gone). Only that half ships (``headset.png``, 64x64). The shoe and clipboard half
  (x >= 64) is derived at build time from the user's own disc texture (``derive_accessories``: the same 4x bicubic
  master round trip the art was authored through, in integer arithmetic), so no retail pixels ship and the disc
  bytes are those of the earlier full-atlas PNG.
* ``headShader1`` (256x128): the 2026 coach's face, painted from his official headshot onto the coach head layout
  (landmark warp, his skin tone over the whole head, his hair colour or a shaved head).

On the sideline the game draws the head coach's shirt, jacket and cap from the club's ``coachshirt`` texture, not from
the textures in his own archive (seen in the running game, 12/23: another picture written over it in memory changed
Shanahan's and McCarthy's shirts and caps, and no one else's; the assistants have their own ``coach_asst_1..3``). It is
a standalone 256x256 P8 TXTR chunk (six mips) in each of the club's eight team packages (``{code}{h,a}{d,r}{n,s}.iff``):
the shirt with the cap patch in the d packages, the jacket in the r packages. Each takes the head coach's own art and is
refit in place.

The wardrobe (b81 cw1): the 2026 coaches wear hoodies, crews, quarter-zips and long sleeves, so ``armsShader1`` takes
sleeve art too; the trousers and the hands keep the disc's own textures and only take a new palette (``disc_tints``: the
2004 khaki becomes the dark trousers they wear, the hands his face's tone). A coach whose 2026 cap or glasses his club's
2004 model lacks is built from another retail model of the user's own disc (``donor``), refit into his club's span.
The builds are vertex edits (``geometry.json``): lean, regular, athletic, big and heavy men on the same skeleton.

The geometry, the skin, the animations, the other textures, the wrapper and every byte outside chunk 0's span
are retail; each scene is refit into its retail stored span with the 32-byte wrapper identical and the in-place
decode inside the retail scratch allowance (the stream is filled to within six bytes of the stored body).

The pictures come from the SOFTDRINK league project, including Dallas 7031 and Washington 7034. This pass
reserves those two ids in the coach records. On a plain Studio build their slots show the disc's own ``nophoto``
texture. Retail slots and the rejected co3 renders are replaced with that fallback; league pictures are preserved.
No portrait PNG or reference photograph ships with the Studio. The painted model faces are independent.

The bodies (b77 co2): the game builds the coach archive name from the coach record's ``+0x18`` (``swprintf``
``L"c%02d.iff"`` over its low 16 bits, home and away, for the sideline coach and every cutscene coach). Where another
retail body fits the 2026 coach better, this option points the club's record at it: the 32 club models are permuted
(``body_code`` per club; a 16-bit write at ``+0x18`` of the coach record, nothing else in the record changes) and each
model's textures are authored for its new occupant. Kansas City's Andy Reid keeps the number of the
2004 Reid model (``c21``); since b81 cw1 the model written there is one with real glasses (``donor`` in the pins).

Skin (b778 cm2): every coach stands on a 2004 model of his own skin (``DARK_SKIN_MODELS``, checked against the pins'
``bodies[club]["skin"]``): no face is darkened or lightened onto another man's head, arms and hands. Tampa Bay's Todd
Bowles has the number of the 2004 Dennis Green model (c00) and, since b81 cw1, the capped model of another Black
coach; Cleveland's Todd Monken (c26), Cincinnati's Zac Taylor (c36) and
Indianapolis's Shane Steichen (c33) moved off the Black coaches' models c00, c06 and c11 (c33 and c36 are named by no
coach record; c06 and c11 are worn by no club now and go back to retail on a disc built with an earlier version,
``retired`` in the pins). Pittsburgh's Mike McCarthy wears the capped c27 with his heavy build carried over
(geometry). A club record that holds an earlier version's model number (``superseded_body_codes``) is rewritten.

Coach models (b77 cm1): where the 2004 model cannot reach the 2026 coach by texture alone, ``<club>/geometry.json``
moves the scene's own vertices (``apply_geometry``: integer positions and normals of the vertices that move, refused on
any mesh but the one each shape was authored on). Washington's Dan Quinn has a bald head (the 2004 hair volume off the
scalp; the headset band and the low-detail head follow); ten coaches (CIN, CAR, GB, TEN, LAR, SF, MIN, JAX, BAL, CLE)
wear the body of a leaner retail coach. The vertex count, triangles, skin weights, skeleton and animations
are retail. Their heads, and those of DAL, NYJ, TB, MIA, DET, CLE, NE, ATL and NYG, are painted on the head mesh in
3D (one skin tone, painted hair and facial hair).

Moved coaches (b780 c3-looks): the Studio's coaching staff (b780 c2-staff) moves a head coach to another club by moving
his coach record content there. The staff this option dresses is read from the roster after every roster writer: the
2026 coach each club's record holds, by name and picture (``roster_staff``: {club: the club whose 2026 head coach now
leads it}; ``staff=`` overrides it). The look follows the man, the colours follow the
club: the coach record the club points at gets the model the coach wears (``+0x18``), and that model is dressed in his
own head, headset, glasses and geometry with the shirt, jacket and chest logo of the club he now leads (``APPAREL``).
Every coach model maps the same UV layout for those three textures (measured on all 36 retail models), so a club's
apparel art fits any coach. The cap the capped models wear samples the shirt texture, so it takes the new club's cap
colour; the cap and chest logos the game binds at run time are the new club's own; the shared clothes stay the club's.
Dallas's and Washington's reserved pictures (7031, 7034) follow their coaches to the clubs they lead. A moved look is
the coach's own compiled scene (pinned per club as ``scene_sha256``: the decoded scene without the three apparel
textures) with the new club's apparel (pinned per club and palette size as ``apparel_sha256``), so it is recognised by
its content on any disc and rebuilt from the retail, the 2026 or another moved look without the retail image. A coach
who leads no club keeps his model in his own club's look; a club led by a coach who is not one of the 32 (``None``)
keeps the model its record names.

EXPERIMENTAL and UNWITNESSED: proved offline (decoded textures, byte receipts, renders from the data); the look in
the game is for the owner's eyes.
"""
from __future__ import annotations

from collections.abc import Mapping
import contextlib
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
from typing import Any

OWNER = "nfl2k5_modern_coaches"
LABEL = "EXPERIMENTAL / UNWITNESSED"
REQUESTS = CAVES = RUNTIME_GLOBALS = ()
DEFAULT_ENABLED = False
BUILD_KEY = "modern_coaches"
BUILD_CAPTION = "2026 head coaches (sideline look and faces)"
HELP_TEXT = (
    "Dresses every club's head coach on the sideline in his 2026 look: the club's 2026 colours on his polo, jacket "
    "and cap, the 2026 logo on his chest, a modern black headset, and his own face from his official headshot, "
    "blended onto the game's coach head. Each coach stands on the game's coach body closest to his build (lean "
    "coaches on a lean body) and of his own skin. Pittsburgh's Mike McCarthy has his heavy build and wears a cap, "
    "Washington's Dan Quinn has a bald head, and only the coaches who wear glasses on the sideline have them. A "
    "head coach you move to another club in the Studio keeps his "
    "own face and body there and wears his new club's colours; his picture goes with him. Dallas and Washington "
    "pictures come from the SOFTDRINK league data; without it they show the game's no-photo image. The animations "
    "are the game's own. Experimental: not yet seen in the game by the SOFTDRINK tester."
)

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_modern_coaches"
PINS_PATH = DATA_DIR / "pins.json"
#: Keep Washington Redskins: Washington's hooded shirt with the old name (``redskins_clothes``)
REDSKINS_DIR = ROOT / "data" / "nfl2k5_keep_redskins_2026" / "coach"
_REDSKINS = False
PINS_SCHEMA = "nfl2k5_modern_coaches_pins/v1"
# texture file -> the material whose embedded texture it replaces
TEXTURES = (("shirt", "shirtShader1"), ("jacket", "jacketShader1"), ("logo", "shirtLogoShader1"),
            ("arms", "armsShader1"), ("headset", "accessoriesShader1"), ("head", "headShader1"))
# b81 cw1: two retail textures stay the disc's own and only take a new palette (``disc_tints`` of a pin row): the
# trousers (2004 khaki to the dark trousers coaches wear now) and the hands (scaled to the coach's own face tone)
DISC_TINTS = {"trousers": "pantsShader1", "hands": None}      # None: the texture every ``hand...`` material maps
# b77-co3: the accessories atlas (128x64): the authored headset half ships (headset.png, 64x64); the shoe and clipboard
# half is derived from the disc's own texture at build time (derive_accessories)
HEADSET_WIDTH = 64
ACCESSORIES_SIZE = (128, 64)
# the club's coachshirt texture in its eight team packages: what the head coach wears on the sideline (see above). Its
# palette sizes tried in turn by record_pins; the chosen one is pinned per package (``sideline_palette_max``)
SIDELINE_LADDER = (64, 56, 48, 40, 38, 36, 32)
SIDELINE = (("d", "sideline_dry"), ("r", "sideline_rain"))
PACKAGES = tuple(f"{side}{weather}{light}" for side in "ha" for weather in "dr" for light in "ns")
ART_NAMES = tuple(name for name, _m in TEXTURES) + tuple(name for _w, name in SIDELINE)
# b77-co2: a head derived at build time from the model's own retail head texture (Reid on c21): an authored weight mask
# (R = weight 0..255, G = class * 80) and an authored RGBA overlay ship instead of head.png
HEAD_RECIPE_FILES = ("head_mask", "head_overlay")
# the coach record field that names the coach model (``c%02d.iff`` of its low 16 bits)
BODY_FIELD = 0x18
FILL_SLACKS = (0, 1, 2, 4, 6)
# Six 2004 coach models wear glasses on the body mesh (z_eyeShadowShader1 primitives on coachBodyGrp1: GB, KC, LAR,
# LAC, SEA, WAS); the head mesh's own z_eyeShadowShader1 strip samples only u 0.01-0.04 of the same 64x64 texture.
# The 2026 coaches of GB (LaFleur), LAR (McVay), SEA (Macdonald) and WAS (Quinn) do not wear glasses: their texture
# keeps its first GLASSES_KEEP_COLUMNS columns (the head strip) and is clear everywhere else, derived at build time
# from the disc's own texture (no retail pixels ship). Reid (KC) and Harbaugh (LAC) keep theirs.
GLASSES_MATERIAL = "z_eyeShadowShader1"
GLASSES_KEEP_COLUMNS = 4
# palette sizes tried in turn by record_pins when a coach's new art does not fit its retail span at 256 colours; the
# chosen size is pinned per club (``palette_max``) so a build compiles it directly
PALETTE_LADDER = (256, 192, 128, 96, 64)
PORTRAIT_HEADER = 0x20
# b77 cm1: a club whose look the 2004 model cannot reach by texture alone ships authored vertex edits for its coach
# scene (``<club>/geometry.json``): new fixed-point positions and shading normals for the vertices that move, on the
# scene's own shapes (same vertex count, same triangles, same skin and animations; nothing is added or removed)
GEOMETRY_SCHEMA = "nfl2k5_coach_geometry/v1"
GEOMETRY_FILE = "geometry.json"
GEOMETRY_SHAPES = ("coachBodyGrp1", "coachLodGrp1", "coachHeadGrp1")
# b778 cm2: the retail coach models whose head, arms and hands are a Black man's (the 2004 head coaches Dennis Green
# c00, Lovie Smith c05, Marvin Lewis c06, Tony Dungy c11 and Herman Edwards c19, and the created-team coaches c50 and
# c51; measured on the retail textures: arms luma 78-121 against 135-172 on every other model). A coach is only ever
# dressed on a model of his own skin (pins ``bodies[club]["skin"]``): 10/21, after Todd Bowles stood on the 2004
# Jon Gruden model with a darkened face.
DARK_SKIN_MODELS = frozenset({"00", "05", "06", "11", "19", "50", "51"})
SKINS = ("dark", "light")
# b780 c3-looks: the textures a moved coach takes from the club he now leads (every other texture, the geometry and the
# glasses are his own); TEXTURES names their materials. The chest logo texture also dresses jacketLogoShader1.
APPAREL = ("shirt", "jacket", "logo", "arms")
# roster abbreviations a staff document may use for a 2026 club (the 2004 ones stay in the roster records)
CLUB_ALIASES = {"WSH": "WAS", "ARZ": "ARI", "SD": "LAC", "STL": "LAR", "OAK": "LV"}


class ModernCoachesError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ModernCoachesError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(bytes(data)).hexdigest()


def _tools():
    tools = ROOT / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import nfl_txtr as tx  # noqa: E402
    import nfl_vc_lz_fill as fill  # noqa: E402
    return tx, fill


def _mm():
    from . import nfl2k5_modern_metlife as mm
    return mm


def _outer_image():
    from . import nfl2k5_roster_records as rr
    return rr._outer_image()


def name_id(name: str) -> int:
    return _mm().name_id(name)


# --- pins and art -----------------------------------------------------------------------------------------------

_PINS: dict | None = None


def _check_pins(document: dict) -> dict:
    require(isinstance(document, dict) and document.get("schema") == PINS_SCHEMA, "unsupported modern coach pins")
    teams = document.get("teams")
    require(isinstance(teams, list) and len(teams) == 32, "the modern coach pins must name all 32 clubs")
    for row in teams:
        require(set(row) >= {"team", "code", "archive", "retail_sha256", "applied_sha256", "span_offset", "span_size",
                             "art"}, f"modern coach pin row incomplete: {row.get('team')}")
        require(set(row["art"]) == set(art_names(row)), f"{row['team']}: the art set is incomplete")
        require(str(row.get("team_code", "")).isdigit() and str(row.get("body_code", "")).isdigit()
                and row["archive"] == f"c{row['body_code']}.iff", f"{row['team']}: the coach body is not named")
        require(len(row.get("sideline", ())) == len(PACKAGES), f"{row['team']}: the sideline packages are incomplete")
        require("geometry" not in row or (isinstance(row["geometry"], str) and len(row["geometry"]) == 64),
                f"{row['team']}: the geometry pin is malformed")
        require("donor" not in row or (_is_digest(row.get("donor_sha256")) and row["donor"] != row["archive"]),
                f"{row['team']}: the coach's donor model is malformed")
        # b780 c3-looks: the coach's own scene without the apparel, and the club's apparel at every palette size
        require(_is_digest(row.get("scene_sha256")), f"{row['team']}: the coach scene pin is missing")
        apparel = row.get("apparel_sha256")
        require(isinstance(apparel, dict) and set(apparel) == {str(size) for size in PALETTE_LADDER}
                and all(_is_digest(v) for v in apparel.values()), f"{row['team']}: the apparel pins are incomplete")
    bodies = [row["body_code"] for row in teams]
    require(len(set(bodies)) == len(bodies), "two clubs name the same coach body")
    for row in teams:
        require(all(str(code).isdigit() and code != row["body_code"] for code in row.get("superseded_body_codes", ())),
                f"{row['team']}: malformed earlier coach bodies")
    if "bodies" in document:          # record_pins checks the rows before the recorder adds the bodies
        require(not skin_mismatches(document), "a coach is dressed on a model of another skin: "
                + ", ".join(skin_mismatches(document)))
    for row in document.get("retired", ()):
        require(set(row) >= {"archive", "span_offset", "span_size", "retail_sha256", "superseded_sha256"}
                and row["archive"] not in {r["archive"] for r in teams}, "modern coach retired model pin incomplete")
    for row in document.get("portraits", ()):
        require(set(row) >= {"team", "portrait_id", "retail_photo_id", "outer_index", "chunk_offset", "span_size",
                             "retail_sha256", "applied_sha256", "rejected_sha256"}, "modern coach portrait pin incomplete")
    return document


def _is_digest(value) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def skin_mismatches(document: dict) -> list[str]:
    """The clubs whose coach skin (pins ``bodies``) is not the skin of the model he wears (``DARK_SKIN_MODELS``)."""
    bodies = document.get("bodies") or {}
    out = []
    for row in document.get("teams", ()):
        skin = (bodies.get(row["team"]) or {}).get("skin")
        if skin not in SKINS or (skin == "dark") != (scene_archive(row)[1:3] in DARK_SKIN_MODELS):
            out.append(f"{row['team']} ({skin} on c{row['body_code']})")
    return out


def pins() -> dict:
    global _PINS
    if _PINS is None:
        require(PINS_PATH.is_file(), "the modern coach pins are missing from this build")
        document = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        require(isinstance(document, dict) and "bodies" in document, "the modern coach pins name no coach bodies")
        _PINS = _check_pins(document)
    return _PINS


def art_names(row: dict) -> tuple[str, ...]:
    """The PNG names a pin row ships: the standard set, or the head recipe files in place of head.png."""
    if row.get("head_recipe"):
        return tuple(n for n in ART_NAMES if n != "head") + HEAD_RECIPE_FILES
    return ART_NAMES


# --- the coaching staff (b780 c3-looks) ---------------------------------------------------------------------------

def _club(name, clubs) -> str:
    text = str(name or "").strip().upper()
    text = CLUB_ALIASES.get(text, text)
    require(text in clubs, f"{name!r} is not one of the 32 clubs")
    return text


def coach_name(team: str, document: dict | None = None) -> str:
    """The 2026 head coach of ``team`` as the pins name him (``bodies[team]["coach"]``)."""
    document = pins() if document is None else document
    return str(((document.get("bodies") or {}).get(team) or {}).get("coach") or f"The {team} head coach")


def assignment(staff=None, *, document: dict | None = None) -> dict[str, str | None]:
    """{club: the club whose 2026 head coach leads it, or None (a coach who is not one of the 32)} for all 32 clubs.
    ``staff`` maps clubs to coaches ({"LV": "KC"}: Andy Reid leads the Raiders); a club it leaves out keeps its own
    coach. Every coach leads at most one club."""
    document = pins() if document is None else document
    clubs = [r["team"] for r in document["teams"]]
    out: dict[str, str | None] = {club: club for club in clubs}
    if staff:
        require(isinstance(staff, Mapping), "the coaching staff must map each club to its head coach")
        for host, coach in staff.items():
            out[_club(host, clubs)] = None if coach is None else _club(coach, clubs)
    leads: dict[str, str] = {}
    for host in clubs:
        coach = out[host]
        if coach is None:
            continue
        if coach in leads:
            raise ModernCoachesError(f"{coach_name(coach, document)} ({coach}) is the head coach of two clubs, "
                                     f"{leads[coach]} and {host}. Give one of them another head coach.")
        leads[coach] = host
    return out


def roster_staff(roster) -> dict | None:
    """{club: the 2026 head coach it employs now (his 2026 club), or None for a coach who is not one of the 32}, read
    from the coach records the 32 clubs point at, matched by name and picture by the coaching staff module
    (``nfl2k5_coach_staff.coach_records``, b780 c2-staff, which moves a coach by moving his record content). None when
    that module is not part of this Studio or the roster names none of the 2026 coaches (a retail roster): then each
    club keeps its own 2026 coach as before."""
    try:
        from . import nfl2k5_coach_staff as coach_staff
    except ImportError:
        return None
    try:
        records = coach_staff.coach_records(roster.body, roster.teams)
    except (ValueError, KeyError, IndexError, struct.error):
        return None
    staff = {str(hc.club.team): (None if hc.directory_id is None else str(hc.directory_id)) for hc in records.values()}
    return staff if any(staff.values()) else None


def derive_head(retail_rgba, mask_rgb, classes: dict, overlay_rgba=None):
    """A head texture derived from the model's own retail head (integer arithmetic only, so every platform builds the
    same bytes): in each masked pixel the colour moves toward ``base + (luma - ref) * gain16 // 16 + tint`` of its class
    (the 2004 strands and shading are kept, only the colour changes), weighted by the mask; then the authored overlay
    is composited by its alpha."""
    import numpy as np
    src = np.asarray(retail_rgba, np.int64)
    rgb = src[..., :3]
    luma = (rgb[..., 0] * 299 + rgb[..., 1] * 587 + rgb[..., 2] * 114 + 500) // 1000
    m = np.asarray(mask_rgb, np.int64)
    weight = m[..., 0]
    cls = (m[..., 1] + 40) // 80
    target = rgb.copy()
    for key, (base, ref, gain16, tint) in sorted(classes.items(), key=lambda kv: int(kv[0])):
        sel = cls == int(key)
        grey = int(base) + ((luma - int(ref)) * int(gain16)) // 16
        for k in range(3):
            target[..., k] = np.where(sel, np.clip(grey + int(tint[k]), 0, 255), target[..., k])
    out = (rgb * (255 - weight[..., None]) + target * weight[..., None] + 127) // 255
    if overlay_rgba is not None:
        ov = np.asarray(overlay_rgba, np.int64)
        alpha = ov[..., 3:4]
        out = (out * (255 - alpha) + ov[..., :3] * alpha + 127) // 255
    return np.uint8(np.concatenate([out, src[..., 3:4]], axis=-1))


# --- the accessories atlas: authored headset, shoe and clipboard from the user's disc -----------------------------
#
# The art was authored at 4x (co1_coach_art.py): the retail atlas upscaled with a bicubic filter (Pillow's: a = -0.5,
# support 2, coefficients normalised and rounded to 22-bit fixed point, horizontal pass then vertical pass, each
# rounded and clamped to 8 bits), the headset half painted over, then every 4x4 block averaged (round half to even).
# derive_accessories reproduces the shoe and clipboard half of that round trip from the disc's own texture with
# Python floats for the coefficients (one IEEE operation at a time, in Pillow's order) and integers for the pixels,
# so every platform builds the same bytes without Pillow's resampler.

_FIXED_BITS = 22
_UPSCALE = 4


def _bicubic(x: float) -> float:
    a = -0.5
    if x < 0.0:
        x = -x
    if x < 1.0:
        return ((a + 2.0) * x - (a + 3.0)) * x * x + 1
    if x < 2.0:
        return (((x - 5) * x + 8) * x - 4) * a
    return 0.0


def _bicubic_coefficients(in_size: int, out_size: int) -> list[tuple[int, list[int]]]:
    """Per output index: (first input index, fixed-point weights), as Pillow's precompute_coeffs and
    normalize_coeffs_8bpc compute them for an upscale (filter scale 1)."""
    scale = float(in_size) / out_size
    filterscale = max(scale, 1.0)
    support = 2.0 * filterscale
    rows = []
    for xx in range(out_size):
        center = (xx + 0.5) * scale
        ss = 1.0 / filterscale
        xmin = max(int(center - support + 0.5), 0)
        xmax = min(int(center + support + 0.5), in_size) - xmin
        weights = [_bicubic((x + xmin - center + 0.5) * ss) for x in range(xmax)]
        total = 0.0
        for w in weights:                       # sequential, as the C loop (not Python's compensated sum())
            total += w
        if total != 0.0:
            weights = [w / total for w in weights]
        rows.append((xmin, [int(-0.5 + w * (1 << _FIXED_BITS)) if w < 0 else int(0.5 + w * (1 << _FIXED_BITS))
                            for w in weights]))
    return rows


def _resample_rows(pixels, coefficients):
    """One 8-bit resampling pass along axis 1 of an (H, W, C) int64 array."""
    import numpy as np
    out = np.empty((pixels.shape[0], len(coefficients), pixels.shape[2]), np.int64)
    for xx, (xmin, weights) in enumerate(coefficients):
        acc = np.full((pixels.shape[0], pixels.shape[2]), 1 << (_FIXED_BITS - 1), np.int64)
        for j, w in enumerate(weights):
            acc += pixels[:, xmin + j, :] * w
        out[:, xx, :] = np.clip(acc >> _FIXED_BITS, 0, 255)
    return out


def bicubic_upscale(rgba, factor: int = _UPSCALE):
    """An opaque RGBA texture upscaled ``factor`` times with Pillow's bicubic filter, in integers."""
    import numpy as np
    src = np.asarray(rgba, np.int64)
    height, width = src.shape[:2]
    wide = _resample_rows(src, _bicubic_coefficients(width, width * factor))
    tall = _resample_rows(wide.transpose(1, 0, 2), _bicubic_coefficients(height, height * factor))
    return tall.transpose(1, 0, 2)


def block_mean(master, factor: int = _UPSCALE):
    """Every ``factor`` x ``factor`` block averaged, rounded half to even (the art's area downscale of opaque art)."""
    import numpy as np
    m = np.asarray(master, np.int64)
    h, w = m.shape[0] // factor, m.shape[1] // factor
    total = m.reshape(h, factor, w, factor, m.shape[2]).sum(axis=(1, 3))
    n = factor * factor
    q, r = np.divmod(total, n)
    return np.uint8(q + ((2 * r > n) | ((2 * r == n) & (q % 2 == 1))))


def derive_accessories(retail_rgba, headset_rgba):
    """The 128x64 accessories atlas: the authored headset (x < 64) beside the shoe and clipboard (x >= 64) derived from
    the model's own retail atlas through the 4x round trip the art was authored with."""
    import numpy as np
    retail = np.asarray(retail_rgba, np.uint8)
    headset = np.asarray(headset_rgba, np.uint8)
    width, height = ACCESSORIES_SIZE
    require(retail.shape == (height, width, 4), "the coach accessories texture is not the retail 128x64 atlas")
    require(headset.shape == (height, HEADSET_WIDTH, 4), "the authored headset is not 64x64")
    require(int(retail[..., 3].min()) == 255, "the coach accessories texture is not the opaque retail atlas")
    derived = block_mean(bicubic_upscale(retail))
    return np.concatenate([headset, derived[:, HEADSET_WIDTH:]], axis=1)


def art_path(team: str, name: str) -> Path:
    if _REDSKINS and team == "WAS" and (REDSKINS_DIR / f"{name}.png").is_file():
        return REDSKINS_DIR / f"{name}.png"
    return DATA_DIR / team / f"{name}.png"


@contextlib.contextmanager
def redskins_clothes():
    """Keep Washington Redskins: while this is open, Washington's coach wears the old name."""
    global _REDSKINS
    _REDSKINS = True
    try:
        yield
    finally:
        _REDSKINS = False


def redskins_document() -> dict:
    """The pins with Washington's row for the coach in the old name."""
    from . import nfl2k5_keep_redskins as keep
    row = keep.manifest()["coach"]
    return _check_pins(dict(pins(), teams=[row if r["team"] == "WAS" else r for r in pins()["teams"]]))


def geometry_path(team: str) -> Path:
    return DATA_DIR / team / GEOMETRY_FILE


# --- authored geometry: new positions and normals for the vertices that move --------------------------------------
#
# ``<club>/geometry.json`` (b77 cm1): {"schema", "archive", "shapes": [{"name", "vertex_count", "lanes_sha256",
# "positions": [[vertex, x, y, z], ...], "normals": [[vertex, word], ...]}]}. ``x y z`` are the shape's NORMSHORT3
# lane values (its retail scale and offset at record +0x10 / +0x20 are kept) and ``word`` its NORMPACKED3 normal.
# ``lanes_sha256`` is the digest of the shape's retail position and normal lanes (every vertex, in order: six position
# bytes then four normal bytes), so an edit only ever lands on the mesh it was authored for. The values are integers:
# every platform writes the same bytes, and only the listed vertices change.

def _geometry_lanes(rec: dict, decoded, name: str):
    from . import nfl2k5_models as models
    shapes = [s for s in rec["shapes"] if str(s["name"]) == name and int(s["vertex_count"]) > 0]
    require(len(shapes) == 1, f"the coach scene has no single shape {name}")
    shape = shapes[0]
    lanes = models._shape_lanes(rec, shape, bytes(decoded))
    require(lanes.position_format == "NORMSHORT3" and lanes.normal is not None,
            f"{name}: not the retail NORMSHORT3 / NORMPACKED3 lane layout")
    position_base = models._stream_base({}, shape, lanes.position_stream)
    normal_base = models._stream_base({}, shape, lanes.normal[0])

    def position_at(vertex: int) -> int:
        return position_base + vertex * lanes.position_stride + lanes.position_offset

    def normal_at(vertex: int) -> int:
        return normal_base + vertex * lanes.normal[2] + lanes.normal[1]
    return lanes, position_at, normal_at


def geometry_lanes_digest(rec: dict, decoded, name: str) -> str:
    """SHA-256 of one shape's position and normal lanes (every vertex in order: 6 position bytes, 4 normal bytes)."""
    lanes, position_at, normal_at = _geometry_lanes(rec, decoded, name)
    h = hashlib.sha256()
    for vertex in range(lanes.vertex_count):
        h.update(bytes(decoded[position_at(vertex):position_at(vertex) + 6]))
        h.update(bytes(decoded[normal_at(vertex):normal_at(vertex) + 4]))
    return h.hexdigest()


def load_geometry(row: dict) -> dict:
    path = geometry_path(row["team"])
    require(path.is_file(), f"{row['team']}: the coach geometry is missing from this build")
    payload = path.read_bytes()
    require(sha(payload) == row["geometry"], f"{row['team']}: the coach geometry differs from its pin")
    document = json.loads(payload.decode("utf-8"))
    require(document.get("schema") == GEOMETRY_SCHEMA and document.get("archive") == scene_archive(row),
            f"{row['team']}: the coach geometry is not for {scene_archive(row)}")
    return document


def apply_geometry(edited: bytearray, rec: dict, document: dict) -> dict:
    """Write the authored positions and normals of ``document`` into the decoded coach scene ``edited`` (in place).
    Refuses a shape whose vertex count or retail lanes differ from the ones the edit was authored on."""
    require(document.get("schema") == GEOMETRY_SCHEMA, "unsupported coach geometry")
    detail = {}
    for item in document["shapes"]:
        name = str(item["name"])
        require(name in GEOMETRY_SHAPES, f"the coach geometry names an unknown shape {name}")
        lanes, position_at, normal_at = _geometry_lanes(rec, edited, name)
        require(lanes.vertex_count == int(item["vertex_count"]), f"{name}: the vertex count differs from the edit's")
        require(geometry_lanes_digest(rec, edited, name) == item["lanes_sha256"],
                f"{name}: the mesh is not the one the coach geometry was authored on")
        seen = set()
        for vertex, x, y, z in item["positions"]:
            require(0 <= vertex < lanes.vertex_count and vertex not in seen
                    and all(-32768 <= int(v) <= 32767 for v in (x, y, z)), f"{name}: bad position row {vertex}")
            seen.add(vertex)
            struct.pack_into("<3h", edited, position_at(vertex), int(x), int(y), int(z))
        seen = set()
        for vertex, word in item["normals"]:
            require(0 <= vertex < lanes.vertex_count and vertex not in seen and 0 <= int(word) <= 0xFFFFFFFF,
                    f"{name}: bad normal row {vertex}")
            seen.add(vertex)
            struct.pack_into("<I", edited, normal_at(vertex), int(word))
        detail[name] = dict(positions=len(item["positions"]), normals=len(item["normals"]),
                            vertex_count=lanes.vertex_count)
    return detail


def available() -> bool:
    """The pins load and every shipped texture matches its pin."""
    try:
        document = pins()
        for row in document["teams"]:
            for name, digest in row["art"].items():
                path = art_path(row["team"], name)
                if not path.is_file() or sha(path.read_bytes()) != digest:
                    return False
            if row.get("geometry"):
                path = geometry_path(row["team"])
                if not path.is_file() or sha(path.read_bytes()) != row["geometry"]:
                    return False
        return True
    except (OSError, ValueError):
        return False


def _rgba(path: Path, width: int, height: int):
    import numpy as np
    from PIL import Image
    require(path.is_file(), f"modern coach art is missing: {path.name}")
    with Image.open(io.BytesIO(path.read_bytes())) as image:
        require(image.size == (width, height), f"{path.name} is {image.size}, the texture needs {width}x{height}")
        return np.asarray(image.convert("RGBA"), dtype=np.uint8).copy()


# --- the coach scene ---------------------------------------------------------------------------------------------

def _refit(template_span: bytes, decoded: bytes) -> tuple[bytes, dict]:
    """Recompress ``decoded`` into the retail stored span of ``template_span``, wrapper identical, filled to within a
    few bytes of the stored body so the in-place decode stays inside the retail scratch word (nfl_vc_lz_fill's own
    16-byte slack leaves the coach scenes 8 to 10 bytes over it)."""
    tx, fill = _tools()
    fields = tx.HEADER.unpack_from(template_span)
    _kind, stored, system, video, magic, scratch, _r0, _r1 = fields
    require(magic == tx.COMPRESSED_SENTINEL and len(decoded) == system + video, "the coach scene is not the retail layout")
    chunk = tx.parse_chunks(template_span, allow_trailing=True)[0]
    tag, bits = struct.unpack_from("<I", template_span, tx.HEADER.size + 4)[0], template_span[tx.HEADER.size + 8]
    candidates = []
    try:
        candidates.append(("greedy", tx.compress_vc_lz(decoded, stream_tag=tag, offset_bits=bits, max_encoded_size=stored,
                                                       verify_roundtrip=True)[0]))
    except tx.TxtrError:
        pass
    last = "no encoder fits the stored body"
    for encoder in ("greedy", "optimal"):
        if encoder == "optimal":
            compressed = fill.compress_optimal(decoded, stream_tag=tag, offset_bits=bits)
            if len(compressed) > stored:
                break
            candidates.append(("optimal", compressed))
        for name, compressed in candidates:
            if name != encoder:
                continue
            for slack in FILL_SLACKS:
                filled, expanded = fill.fill_stream(compressed, decoded, stored, slack=slack)
                padding = stored - len(filled)
                need = tx.minimum_vc_lz_overlap_scratch(filled, stored, len(decoded))
                if padding > scratch or need > scratch:
                    last = f"padding {padding}, needs {need}, retail scratch {scratch}"
                    continue
                rebuilt = template_span[:tx.HEADER.size] + filled + bytes(padding)
                back, binfo = tx.decode_chunk(rebuilt, chunk)
                require(back == decoded and len(rebuilt) == len(template_span) and binfo.consumed_bytes == len(filled),
                        "the refit coach scene failed its independent decode")
                return rebuilt, dict(encoder=encoder, slack=slack, stream_bytes=len(filled), stored_size=stored,
                                     padding_bytes=padding, scratch_needed=need, scratch_retail=scratch,
                                     matches_expanded=expanded)
    raise ModernCoachesError(f"the coach scene does not fit its retail span ({last})")


# --- a model from another coach archive (b81 cw1: the caps) ----------------------------------------------------------
#
# Only eight of the 2004 coach models wear a cap (extra vertices of the body mesh; a cap cannot be added to the others
# by moving vertices). ``donor`` in a pin row names the retail archive whose scene this club's archive holds instead of
# its own: the donor's decoded scene, read from the user's own disc, is dressed like any other and refit into the
# host archive's stored span. The wrapper keeps the donor's decoded sizes and flags with the host's stored size, so
# chunk 1 and the archive's length stay where they are.

def scene_archive(row: dict) -> str:
    """The retail archive whose scene ``row``'s coach is built from: his own, or the donor's."""
    return str(row.get("donor") or row["archive"])


def donor_archive(archive, entries: dict, row: dict) -> bytes | None:
    """The bytes of the archive a row's ``donor`` names on an open retail image (None for a coach on his own model)."""
    if not row.get("donor"):
        return None
    entry = entries[name_id(row["donor"])]
    return archive.read(entry.virtual_offset, entry.size)


def _span_template(raw: bytes, row: dict, donor: bytes | None) -> bytes:
    """The span the coach's scene is refit into: the retail one, or for a donor its wrapper over the host's size."""
    tx, _fill = _tools()
    host = raw[row["span_offset"]:row["span_offset"] + row["span_size"]]
    if not row.get("donor"):
        return host
    require(donor is not None, f"{row['team']}: the {row['donor']} scene is missing")
    chunk = tx.parse_chunks(donor)[0]
    require(sha(donor[chunk.offset:chunk.offset + 0x20 + chunk.stored_size]) == row["donor_sha256"],
            f"{row['donor']}: not the retail coach model")
    fields = list(tx.HEADER.unpack_from(donor, chunk.offset))
    fields[1] = row["span_size"] - tx.HEADER.size
    body = donor[chunk.offset + tx.HEADER.size:chunk.offset + tx.HEADER.size + chunk.stored_size]
    return tx.HEADER.pack(*fields) + body[:fields[1]].ljust(fields[1], b"\0")


def _texture_rows(rec: dict) -> dict:
    """{material name: embedded texture row} of a parsed coach scene (the first texture that maps each material)."""
    rows: dict = {}
    for tex in rec["embedded_textures"]:
        for material in tex.get("mapped_material_names") or ():
            rows.setdefault(material, tex)
    return rows


def tint_palette(palette, spec: dict):
    """One retail palette ((n, 4) RGBA rows) recoloured in integer arithmetic (the same bytes on every platform).
    ``{"gain": [r, g, b]}`` scales each channel by n/256; ``{"cloth": [r, g, b], "luma": Y}`` keeps only the light and
    shade: the cloth colour times the entry's luma over ``Y`` (the texture's own middle tone). Alpha is unchanged."""
    out = []
    for r, g, b, a in ([int(v) for v in entry] for entry in palette):
        if "gain" in spec:
            rgb = [(v * int(k) + 128) >> 8 for v, k in zip((r, g, b), spec["gain"])]
        else:
            luma, middle = 77 * r + 150 * g + 29 * b, 256 * int(spec["luma"])
            rgb = [(int(k) * luma + middle // 2) // middle for k in spec["cloth"]]
        out.append([min(255, max(0, v)) for v in rgb] + [a])
    return out


def apply_disc_tints(edited: bytearray, rec: dict, tints: dict) -> dict:
    """Recolour the disc's own trousers and hands through their palettes; every index and mip keeps its bytes."""
    import numpy as np
    system = int(rec["system_bytes"])
    detail = {}
    for name in sorted(tints):
        require(name in DISC_TINTS, f"unknown coach tint {name}")
        material = DISC_TINTS[name]
        found = [t for t in rec["embedded_textures"] if any(
            m == material if material else m.startswith("hand") for m in t.get("mapped_material_names") or ())]
        require(len(found) == 1 and found[0].get("format_name") == "P8", f"the coach scene has no single {name} texture")
        at = system + int(found[0]["palette_offset"])
        palette = np.frombuffer(bytes(edited[at:at + 1024]), dtype=np.uint8).reshape(256, 4)[:, [2, 1, 0, 3]]
        _mm().write_palette(edited, system, found[0], tint_palette(palette, tints[name]))
        detail[name] = dict(texture_index=int(found[0]["index"]), palette_only=True)
    return detail


def compose_scene(raw: bytes, row: dict) -> tuple[dict, bytearray, dict]:
    """(parsed scene, decoded scene, texture detail) of the coach archive ``raw`` (retail bytes; the donor's for a row
    that names one) dressed in the 2026 art of ``row``, before it is compressed: what ``compile_archive`` refits."""
    import numpy as np  # noqa: F401
    tx, _fill = _tools()
    mm = _mm()
    chunks = tx.parse_chunks(raw)
    chunk = chunks[0]
    require(chunk.kind == "SCNE" and (row.get("donor") or (chunk.offset == row["span_offset"]
            and 0x20 + chunk.stored_size == row["span_size"])), f"{scene_archive(row)}: not the retail coach layout")
    rec, decoded = mm._scene(raw, chunk)
    require(rec.get("name") == "coach", f"{row['archive']}: chunk 0 is not the coach scene")
    system = int(rec["system_bytes"])
    edited = bytearray(decoded)
    rows = _texture_rows(rec)
    detail = {}
    for name, material in TEXTURES:
        tex = rows.get(material)
        require(tex is not None and tex.get("format_name") == "P8", f"{row['archive']}: no P8 texture for {material}")
        if name == "head" and row.get("head_recipe"):
            width, height = int(tex["width"]), int(tex["height"])
            retail_head, _palette = mm.read_p8(decoded, system, tex)       # the model's own retail head (this disc)
            recipe = row["head_recipe"]
            rgba = derive_head(retail_head, _rgba(art_path(row["team"], "head_mask"), width, height)[..., :3],
                               recipe["classes"], _rgba(art_path(row["team"], "head_overlay"), width, height))
            colours = mm.write_p8(edited, system, tex, rgba, maximum=int(row.get("palette_max", 256)))
            detail[name] = dict(palette_max=int(row.get("palette_max", 256)), material=material,
                                texture_index=int(tex["index"]), size=[width, height], mip_levels=int(tex["mip_levels"]),
                                palette_entries=int(colours), derived=recipe["kind"])
            continue
        if name == "headset":
            retail_atlas, _palette = mm.read_p8(decoded, system, tex)    # the model's own retail atlas (this disc)
            rgba = derive_accessories(retail_atlas, _rgba(art_path(row["team"], name), HEADSET_WIDTH,
                                                          int(tex["height"])))
        else:
            rgba = _rgba(art_path(row["team"], name), int(tex["width"]), int(tex["height"]))
        colours = mm.write_p8(edited, system, tex, rgba, maximum=int(row.get("palette_max", 256)))
        detail[name] = dict(palette_max=int(row.get("palette_max", 256)), material=material, texture_index=int(tex["index"]), size=[int(tex["width"]), int(tex["height"])],
                            mip_levels=int(tex["mip_levels"]), palette_entries=int(colours))
        if name == "headset":
            detail[name]["derived"] = "shoe_and_clipboard_from_disc"   # x >= 64 from the user's own atlas
    if row.get("hide_glasses"):
        import numpy as np
        tex = rows.get(GLASSES_MATERIAL)
        require(tex is not None and tex.get("format_name") == "P8", f"{row['archive']}: no glasses texture")
        rgba, _palette = mm.read_p8(decoded, system, tex)
        clear = np.array(rgba, dtype=np.uint8)
        clear[:, GLASSES_KEEP_COLUMNS:, :] = 0
        mm.write_p8(edited, system, tex, clear, maximum=int(row.get("palette_max", 256)))
        detail["glasses"] = dict(material=GLASSES_MATERIAL, hidden=True, kept_columns=GLASSES_KEEP_COLUMNS)
    elif row.get("glasses"):
        tex = rows.get(GLASSES_MATERIAL)
        require(tex is not None and tex.get("format_name") == "P8", f"{row['archive']}: no glasses texture")
        clear = tint_glasses(mm.read_p8(decoded, system, tex)[0], row["glasses"])
        mm.write_p8(edited, system, tex, clear, maximum=int(row.get("palette_max", 256)))
        detail["glasses"] = dict(material=GLASSES_MATERIAL, hidden=False, **row["glasses"])
    if row.get("disc_tints"):
        detail["disc_tints"] = apply_disc_tints(edited, rec, row["disc_tints"])
    if row.get("geometry"):
        detail["geometry"] = apply_geometry(edited, rec, load_geometry(row))
    return rec, edited, detail


def tint_glasses(rgba, look: dict):
    """The disc's own glasses with clear lenses (2004 drew them as grey glass) and his frame colour; integers only."""
    import numpy as np
    out = np.array(rgba, dtype=np.uint8)
    alpha = out[..., 3].copy()
    out[(alpha >= 140) & (alpha <= 150), 3] = int(look["lens_alpha"])
    if look.get("frame"):
        rim = (alpha > 150) & (np.arange(out.shape[0])[:, None] * 4 < out.shape[0] * 3)
        luma = out[..., :3].astype(np.int64).sum(-1)
        mean = max(int(luma[rim].sum()) // max(int(rim.sum()), 1), 1)
        for ch in range(3):
            out[..., ch][rim] = np.clip(luma[rim] * int(look["frame"][ch]) // mean, 0, 255)
    return out


def compile_archive(raw: bytes, row: dict, donor: bytes | None = None) -> tuple[bytes, dict]:
    """The coach archive ``raw`` (retail bytes) with the 2026 look of ``row`` refit into chunk 0. ``donor``: the retail
    bytes of the archive ``row["donor"]`` names, when it names one."""
    lo, hi = row["span_offset"], row["span_offset"] + row["span_size"]
    require(donor is not None or not row.get("donor"), f"{row['team']}: the {row.get('donor')} scene is missing")
    _rec, edited, detail = compose_scene(donor if row.get("donor") else raw, row)
    rebuilt, fit = _refit(_span_template(raw, row, donor), bytes(edited))
    out = raw[:lo] + rebuilt + raw[hi:]
    require(len(out) == len(raw), "the coach archive changed size")
    return out, dict(textures=detail, fit=fit)


# --- moved coaches: his own scene, the new club's apparel (b780 c3-looks) -----------------------------------------

def apparel_regions(rec: dict) -> list[tuple[int, int]]:
    """The decoded-scene byte ranges of the apparel textures (``APPAREL``): each P8 allocation, every mip's indices
    then the 256-entry palette, as ``write_p8`` fills it."""
    system = int(rec["system_bytes"])
    rows = _texture_rows(rec)
    materials = dict(TEXTURES)
    out = []
    for name in APPAREL:
        tex = rows.get(materials[name])
        require(tex is not None and tex.get("format_name") == "P8", f"the coach scene has no P8 {name} texture")
        start, end = system + int(tex["pixel_offset"]), system + int(tex["palette_offset"]) + 1024
        require(start < end, f"the coach scene's {name} texture is malformed")
        out.append((start, end))
    return out


def scene_digest(decoded, regions) -> str:
    """SHA-256 of a decoded coach scene with its apparel ranges zeroed: the coach's own look on his model."""
    buf = bytearray(decoded)
    for start, end in regions:
        buf[start:end] = bytes(end - start)
    return sha(buf)


def apparel_digest(decoded, regions) -> str:
    """SHA-256 of a decoded coach scene's apparel ranges, in ``APPAREL`` order."""
    return sha(b"".join(bytes(decoded[start:end]) for start, end in regions))


def write_apparel(edited: bytearray, rec: dict, host_row: dict, palette: int) -> None:
    """Quantize the shirt, jacket and chest logo art of ``host_row``'s club into a decoded coach scene in place."""
    mm = _mm()
    system = int(rec["system_bytes"])
    rows = _texture_rows(rec)
    materials = dict(TEXTURES)
    for name in APPAREL:
        tex = rows[materials[name]]
        rgba = _rgba(art_path(host_row["team"], name), int(tex["width"]), int(tex["height"]))
        mm.write_p8(edited, system, tex, rgba, maximum=int(palette))


def decode_span(span: bytes) -> tuple[dict, bytes] | None:
    """(parsed scene, decoded scene) of a stored coach scene span, or None when it does not decode as one."""
    tx, _fill = _tools()
    try:
        chunk = tx.parse_chunks(span, allow_trailing=True)[0]
        if chunk.kind != "SCNE" or chunk.offset != 0:
            return None
        rec, decoded = _mm()._scene(span, chunk)
        if rec.get("name") != "coach":
            return None
        return rec, decoded
    except (ValueError, KeyError, IndexError, TypeError, struct.error):
        return None


def dressed_by(span: bytes, row: dict, document: dict) -> str | None:
    """The club whose shirt, jacket and chest logo dress ``row``'s coach in ``span`` (his own compiled look under
    that club's apparel at a palette size of the ladder), or None when the span is not his compiled look."""
    found = decode_span(span)
    if found is None:
        return None
    rec, decoded = found
    try:
        regions = apparel_regions(rec)
    except ModernCoachesError:
        return None
    if scene_digest(decoded, regions) != row["scene_sha256"]:
        return None
    digest = apparel_digest(decoded, regions)
    for club in document["teams"]:
        if digest in club["apparel_sha256"].values():
            return club["team"]
    return None


def compile_moved(template_span: bytes, base, rec: dict, row: dict, host_row: dict) -> tuple[bytes, dict]:
    """``row``'s coach scene dressed in the shirt, jacket and chest logo of ``host_row``'s club: ``base`` is a decoded
    scene of his own compiled look (any club's apparel; checked against ``scene_sha256``) and ``template_span`` the
    stored span it is refit into (retail, 2026 or moved: the wrapper and stream parameters are the same). The apparel
    takes the first palette size of the ladder, from the coach's own, at which the scene fits its retail span; his
    own textures keep theirs, so his look is the same bytes at every club."""
    regions = apparel_regions(rec)
    if scene_digest(base, regions) != row["scene_sha256"]:
        raise ModernCoachesError(f"{row['archive']}: not the compiled look of {coach_name(row['team'])}")
    last: Exception | None = None
    for palette in [size for size in PALETTE_LADDER if size <= int(row["palette_max"])]:
        edited = bytearray(base)
        write_apparel(edited, rec, host_row, palette)
        require(apparel_digest(edited, regions) == host_row["apparel_sha256"][str(palette)],
                f"{host_row['team']}: the apparel art differs from its pin at {palette} colours")
        try:
            rebuilt, fit = _refit(template_span, bytes(edited))
        except ModernCoachesError as exc:
            last = exc
            continue
        return rebuilt, dict(apparel_palette=palette, coach_palette=int(row["palette_max"]), fit=fit)
    raise ModernCoachesError(f"{coach_name(row['team'])} does not fit his model in {host_row['team']}'s colours "
                             f"at any palette size ({last})")


# --- the clothes on the sideline -------------------------------------------------------------------------------------

def compile_sideline(span: bytes, rgba, palette_max: int = 64) -> tuple[bytes, dict]:
    """A team package's coachshirt TXTR chunk span repainted with ``rgba`` (all six mips) in at most ``palette_max``
    colours. The retail spans are small, so the shipped art is already smoothed to fit (tools/b77/cw1_record_pins.py)."""
    tx, _fill = _tools()
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    decoded, _info = tx.decode_chunk(span, chunk)
    texture = tx.parse_texture(decoded, chunk)
    require(chunk.kind == "TXTR" and texture.name == "coachshirt" and texture.format_name == "P8"
            and (texture.width, texture.height) == (256, 256), "not the retail coachshirt texture")
    edited = bytearray(decoded)
    colours = _mm().write_p8(edited, chunk.system_bytes, dict(
        width=256, height=256, mip_levels=texture.mip_levels, pixel_offset=texture.pixel_offset,
        palette_offset=texture.palette_offset), rgba, maximum=palette_max)
    rebuilt, fit = _refit(span, bytes(edited))
    return rebuilt, dict(method="pixels", palette_entries_used=int(colours), fit=fit)


def _package_span(archive, entries, package: str, chunk_index: int):
    """(virtual offset, span) of chunk ``chunk_index`` of a team package, through its own chunk table."""
    tx, _fill = _tools()
    entry = entries.get(name_id(package))
    require(entry is not None, f"{package} is not on this disc")
    raw = archive.read(entry.virtual_offset, entry.size)
    chunks = tx.parse_chunks(raw)
    require(len(chunks) > chunk_index, f"{package} has no chunk {chunk_index}")
    chunk = chunks[chunk_index]
    return entry.virtual_offset + chunk.offset, raw[chunk.offset:chunk.offset + 0x20 + chunk.stored_size]


# --- the two portraits -------------------------------------------------------------------------------------------

def portrait_span(retail_span: bytes, rgba) -> bytes:
    """A raw (uncompressed) 128x128 P8 portrait span with new pixels: wrapper and system bytes retail."""
    tx, _fill = _tools()
    import nfl_tset_png_import as palette_tools  # noqa: E402
    chunk = tx.parse_chunks(retail_span, allow_trailing=True)[0]
    decoded, info = tx.decode_chunk(retail_span, chunk)
    texture = tx.parse_texture(decoded, chunk)
    require(info is None and not chunk.compressed and texture.format_name == "P8" and texture.width == texture.height == 128
            and texture.mip_levels == 1, "the portrait slot is not a raw 128x128 P8 texture")
    level = palette_tools.MipLevel(0, 128, 128, bytes(rgba.tobytes()))
    palette, index_levels, _quality = palette_tools.quantize_levels([level])
    swizzled = tx.swizzle_2d(index_levels[0], 128, 128, 1)
    payload = palette_tools.palette_bytes(palette)
    require(len(swizzled) + len(payload) == chunk.video_bytes, "the portrait video allocation changed")
    system = chunk.system_bytes
    out = retail_span[:tx.HEADER.size] + decoded[:system] + swizzled + payload
    out = out + retail_span[len(out):]
    require(len(out) == len(retail_span), "the portrait span changed size")
    back, _ = tx.decode_chunk(out, tx.parse_chunks(out, allow_trailing=True)[0])
    require(back[:system] == decoded[:system], "the portrait system bytes changed")
    return out


def fallback_portrait_span(archive, template: bytes) -> bytes:
    """Copy the disc's own no-photo pixels into a reserved numeric slot, keeping its header and name."""
    tx, _ = _tools()
    entry = next((e for e in archive.entries if e.name_id == 0x8EE9EEED), None)
    require(entry is not None, "the no-photo archive is missing")
    raw = archive.read(entry.virtual_offset + 196144, 6032)
    chunk = tx.parse_chunks(raw)[0]
    decoded, _ = tx.decode_chunk(raw, chunk)
    texture = tx.parse_texture(decoded, chunk)
    require(texture.name == "nophoto" and texture.width == texture.height == 128
            and texture.format_name == "P8" and texture.mip_levels == 1,
            "the disc's no-photo texture has an unsupported layout")
    require(sha(decoded) == "0d601248013a990bfa0c6d07e6b59f160350d52021b543c2ca927674dfc55d74",
            "the disc's no-photo pixels differ from the supported source")
    target = tx.parse_chunks(template)[0]
    require(not target.compressed and target.system_bytes == 128 and target.video_bytes == 17408,
            "the reserved portrait layout changed")
    return template[:tx.HEADER.size + target.system_bytes] + decoded[chunk.system_bytes:]


def portrait_state(span: bytes, row: dict) -> str:
    """Only retail slots and explicitly rejected renders are owned; externally supplied pictures are kept."""
    digest = sha(span)
    if digest == row["retail_sha256"]:
        return "retail"
    if digest == row["applied_sha256"]:
        return "applied"
    if digest in row["rejected_sha256"]:
        return "previous"
    # Validate the named raw portrait slot even when its pixels belong to league data.
    tx, _ = _tools()
    chunk = tx.parse_chunks(span)[0]
    decoded, _ = tx.decode_chunk(span, chunk)
    texture = tx.parse_texture(decoded, chunk)
    require(not chunk.compressed and texture.name == row["portrait_id"]
            and texture.format_name == "P8" and texture.width == texture.height == 128
            and texture.mip_levels == 1, "the external coach portrait layout changed")
    return "kept"


# --- the disc ----------------------------------------------------------------------------------------------------

def _roster(archive):
    from . import nfl2k5_roster_records as rr
    entry = rr._entry(archive)
    resource = archive.read(entry.virtual_offset, entry.size)
    doc = rr.RosterDocument(resource[rr.RESOURCE_HEADER_SIZE:], base=0, source="image",
                            resource_header=resource[:rr.RESOURCE_HEADER_SIZE])
    return entry.virtual_offset + rr.RESOURCE_HEADER_SIZE, doc


# the roster's club abbreviations where they differ from the 2026 ones (the 2004 abbreviations stay in the records)
ROSTER_ABBREVIATIONS = {"WAS": ("WAS", "WSH"), "ARI": ("ARI", "ARZ"), "LAC": ("LAC", "SD"), "LAR": ("LAR", "STL"),
                        "LV": ("LV", "OAK")}


def _coach_field_site(archive, team: str, field: int) -> tuple[int | None, int | None]:
    """(virtual offset of the u16 at + ``field`` of the record of ``team``'s 2026 head coach, its value).

    b780 c2-staff: a coaching staff can move a coach to another club (his record content moves there, and his body and
    picture with it), so the record is the one that holds HIM, found by his name (``nfl2k5_coach_staff``): a moved coach
    keeps wearing his own 2026 model. A roster without the 2026 names keeps the club's own record (as before). A 2026
    coach no club employs any more (the staff let him go) has no record: (None, None), and nothing is written for him."""
    from . import nfl2k5_coach_staff as staff
    base, doc = _roster(archive)
    want = ROSTER_ABBREVIATIONS.get(team, (team,))
    clubs = [t for t in doc.teams if t.index < 32 and t.abbreviation in want and t.coach_offset is not None]
    require(len(clubs) == 1, f"the roster has no single {team} club with a coach record")
    record = clubs[0].coach_offset
    located: dict[str, list[int]] = {}
    try:
        for coach in staff.coach_records(doc.body, doc.teams).values():
            if coach.directory_id is not None:
                located.setdefault(coach.directory_id, []).append(coach.record_offset)
    except (staff.StaffError, ValueError):
        located = {}
    if len(located.get(team, ())) == 1:
        record = located[team][0]
    elif located:
        return None, None
    at = record + field
    return base + at, struct.unpack_from("<H", doc.body, at)[0]


def _coach_photo_site(archive, team: str) -> tuple[int | None, int | None]:
    """(virtual offset of the u16 at the club's coach record +0x40, its value)."""
    return _coach_field_site(archive, team, 0x40)


def _coach_body_site(archive, team: str) -> tuple[int | None, int | None]:
    """(virtual offset of the u16 at the club's coach record +0x18, its value): the coach model number."""
    return _coach_field_site(archive, team, BODY_FIELD)


def _coach_records(archive, clubs) -> tuple[int, Any, dict[str, int]]:
    """(virtual offset of the roster body, the roster, {club: body offset of the coach record its team points at})."""
    base, doc = _roster(archive)
    records = {}
    for team in clubs:
        want = ROSTER_ABBREVIATIONS.get(team, (team,))
        found = [t for t in doc.teams if t.index < 32 and t.abbreviation in want and t.coach_offset is not None]
        require(len(found) == 1, f"the roster has no single {team} club with a coach record")
        records[team] = found[0].coach_offset
    return base, doc, records


def _coach_state(span: bytes, row: dict, dress: dict, document: dict) -> str:
    """State of ``row``'s coach model when it should wear ``dress``'s apparel: retail, applied, previous (an earlier
    version of this option), home (his 2026 look in his own club's apparel, a move asked for), moved (his compiled look
    in another club's apparel) or foreign."""
    digest = sha(span)
    own = dress["team"] == row["team"]
    if digest == row["retail_sha256"]:
        return "retail"
    if digest == row["applied_sha256"]:
        return "applied" if own else "home"
    if digest in row.get("superseded_sha256", ()):
        return "previous"
    found = dressed_by(span, row, document)
    if found is None:
        return "foreign"
    return "applied" if (found == dress["team"] and not own) else "moved"


def _disc_staff(document: dict, spans: dict, body_at) -> dict:
    """The moves this disc already carries (no staff asked for): a coach's compiled look in another club's apparel,
    on the model that club's coach record names. His own club, unless it leads another of the 32, has a coach who is
    not one of them (``None``)."""
    staff: dict[str, str | None] = {}
    for row in document["teams"]:
        _at, span = spans[row["team"]]
        digest = sha(span)
        if digest in (row["retail_sha256"], row["applied_sha256"]) or digest in row.get("superseded_sha256", ()):
            continue
        host = dressed_by(span, row, document)
        if host is not None and host != row["team"] and body_at(host)[1] == int(row["body_code"]):
            staff[host] = row["team"]
    for coach in list(staff.values()):
        staff.setdefault(coach, None)
    return staff


def _parts(archive, document: dict, staff=None) -> list[dict]:
    """Every owned span with its retail and applied digests and its current state for the coaching ``staff``
    ({club: coach club}; None: who leads which club as the roster names them (``roster_staff``), or, on a roster
    without the 2026 names, the moved looks the disc already carries: none on a retail or 2026 disc)."""
    entries = {e.name_id: e for e in archive.entries}
    rows = {r["team"]: r for r in document["teams"]}
    base, doc, records = _coach_records(archive, list(rows))

    def field_at(club: str, field: int) -> tuple[int, int]:
        return base + records[club] + field, struct.unpack_from("<H", doc.body, records[club] + field)[0]

    spans = {}
    for row in document["teams"]:
        entry = entries.get(name_id(row["archive"]))
        require(entry is not None, f"{row['archive']} is not on this disc")
        at = entry.virtual_offset + row["span_offset"]
        spans[row["team"]] = (at, archive.read(at, row["span_size"]))
    if staff is None:                               # the coaches the roster names (c2-staff), else the looks on the disc
        staff = roster_staff(doc)
        if staff is None:
            staff = _disc_staff(document, spans, lambda club: field_at(club, BODY_FIELD))
    assign = assignment(staff, document=document)
    host_of = {coach: host for host, coach in assign.items() if coach is not None}
    out = []
    for row in document["teams"]:
        coach = row["team"]
        dress = rows[host_of.get(coach, coach)]     # a coach who leads no club keeps his own club's look
        at, span = spans[coach]
        out.append(dict(kind="coach", team=coach, host=dress["team"], at=at, size=row["span_size"],
                        state=_coach_state(span, row, dress, document), row=row, host_row=dress))
    for row in document["teams"]:
        host = row["team"]
        coach = assign[host]
        if coach is None:                           # not one of the 32: his record keeps the model it names
            site, value = field_at(host, BODY_FIELD)
            wearer = next((r["team"] for r in document["teams"] if int(r["body_code"]) == value), None)
            if wearer is not None:                  # ... and that model is a 2026 coach's: a note, nothing written
                out.append(dict(kind="shared_model", team=host, coach=wearer, at=site, size=2, state="kept",
                                row=rows[wearer], value=value))
            continue
        crow = rows[coach]
        if coach == host and crow["body_code"] == crow["team_code"]:
            continue
        site, value = field_at(host, BODY_FIELD)
        stale = {int(crow["team_code"]), int(row["team_code"]), int(row["body_code"])}
        earlier = {int(c) for c in list(crow.get("superseded_body_codes", ())) + list(row.get("superseded_body_codes", ()))}
        state = ("applied" if value == int(crow["body_code"]) else "retail" if value in stale
                 else "previous" if value in earlier else "kept")
        out.append(dict(kind="body_id", team=host, coach=coach, at=site, size=2, state=state, row=crow, value=value))
    for row in document["teams"]:
        for pkg in row["sideline"]:
            at, span = _package_span(archive, entries, pkg["package"], pkg["chunk_index"])
            digest = sha(span)
            state = ("retail" if digest == pkg["retail_sha256"] else "applied" if digest == pkg["applied_sha256"]
                     else "previous" if digest in pkg.get("superseded_sha256", ()) else "foreign")
            out.append(dict(kind="sideline", team=f"{row['team']}:{pkg['package']}", at=at, size=len(span),
                            state=state, row=dict(pkg, team=row["team"], palette_max=row.get("palette_max", 256))))
    for row in document.get("retired", ()):
        # b778 cm2: a model no club wears any more; a disc built with an earlier version holds that club's art there,
        # which goes back to the retail bytes (no coach record names the model, so nothing shows it either way)
        entry = entries.get(name_id(row["archive"]))
        require(entry is not None, f"{row['archive']} is not on this disc")
        at = entry.virtual_offset + row["span_offset"]
        digest = sha(archive.read(at, row["span_size"]))
        state = ("kept" if digest == row["retail_sha256"] else "previous" if digest in row["superseded_sha256"]
                 else "foreign")
        out.append(dict(kind="retired", team=row["archive"], at=at, size=row["span_size"], state=state, row=row))
    for row in document.get("portraits", ()):
        entry = archive.entries[row["outer_index"]]
        require(entry.name_id == int(row["outer_id"], 16), "the portrait aggregate moved")
        at = entry.virtual_offset + row["chunk_offset"]
        span = archive.read(at, row["span_size"])
        state = portrait_state(span, row)
        out.append(dict(kind="portrait", team=row["team"], at=at, size=row["span_size"], state=state, row=row))
        # b780 c3-looks: the reserved picture follows its coach to the club he leads (none: no record names it)
        host = host_of.get(row["team"])
        if host is None:
            continue
        site, value = field_at(host, 0x40)
        state = ("retail" if value == row["retail_photo_id"] else "applied" if value == int(row["portrait_id"])
                 else "kept")
        out.append(dict(kind="photo_id", team=host, coach=row["team"], at=site, size=2, state=state, row=row,
                        value=value))
    return out


def resource_states(source, *, document: dict | None = None, staff=None) -> dict[str, str]:
    document = pins() if document is None else _check_pins(document)
    with _outer_image()(source) as archive:
        return {f"{p['kind']}:{p['team']}": p["state"] for p in _parts(archive, document, staff)}


def image_status(source, *, document: dict | None = None, staff=None) -> str:
    """'retail', 'applied', 'mixed' (some parts each) or 'foreign' (a coach span or portrait is neither), for the
    coaching ``staff`` (None: the moves the disc already carries)."""
    states = resource_states(source, document=document, staff=staff)
    values = {v for v in states.values() if v != "kept"}
    if "foreign" in values:
        return "foreign"
    if values == {"retail"}:
        return "retail"
    if values == {"applied"}:
        return "applied"
    return "mixed"


def _write_all(archive, plan: list[tuple[int, bytes, bytes]]) -> None:
    written: list[tuple[int, bytes]] = []
    try:
        for at, before, after in plan:
            require(archive.read(at, len(before)) == before, "a coach span changed after preflight")
            require(archive.write(at, after) == len(after), "short coach write")
            written.append((at, before))
            require(archive.read(at, len(after)) == after, "coach read-back differs")
    except BaseException:
        for at, before in reversed(written):
            archive.write(at, before)
        raise


def _retail_archive(retail, name: str) -> bytes:
    with _outer_image()(retail) as archive:
        entry = {e.name_id: e for e in archive.entries}.get(name_id(name))
        require(entry is not None, f"{name} is not on the retail image")
        return archive.read(entry.virtual_offset, entry.size)


def _retail_package_span(retail, row: dict) -> bytes:
    """The retail coachshirt span of a sideline pin row, from the user's retail image."""
    with _outer_image()(retail) as archive:
        _at, span = _package_span(archive, {e.name_id: e for e in archive.entries}, row["package"], row["chunk_index"])
    require(sha(span) == row["retail_sha256"], f"{row['package']}: the retail image does not hold the retail coachshirt")
    return span


def _coach_plan(archive, entries, part: dict, retail) -> tuple[bytes, bytes, dict]:
    """(before, after, detail) of one coach model: his 2026 look in the apparel of the club he leads."""
    row, host_row = part["row"], part["host_row"]
    own = host_row["team"] == row["team"]
    lo, hi = row["span_offset"], row["span_offset"] + row["span_size"]
    entry = entries[name_id(row["archive"])]
    raw = archive.read(entry.virtual_offset, entry.size)
    before = raw[lo:hi]
    template, donor = raw, None
    if row.get("donor") and part["state"] in ("retail", "previous"):
        if retail is not None:
            donor = _retail_archive(retail, row["donor"])
        else:
            dentry = entries[name_id(row["donor"])]
            donor = archive.read(dentry.virtual_offset, dentry.size)       # nothing is written before the plan is whole
    if part["state"] == "previous":
        template = _retail_archive(retail, row["archive"])
        require(len(template) == len(raw) and sha(template[lo:hi]) == row["retail_sha256"],
                f"{row['archive']}: the retail image does not hold the retail coach")
        require(template[:lo] == raw[:lo] and template[hi:] == raw[hi:],
                f"{row['archive']}: bytes outside the coach span differ from retail")
    if own and part["state"] in ("retail", "previous"):
        compiled, detail = compile_archive(template, row, donor)
        require(compiled[:lo] == raw[:lo] and compiled[hi:] == raw[hi:],
                f"{row['archive']}: bytes outside the coach span changed")
        after = compiled[lo:hi]
    else:
        if part["state"] in ("retail", "previous"):
            rec, base, _detail = compose_scene(donor or template, row)
        else:                                       # home or moved: his compiled look is on the disc already
            found = decode_span(before)
            require(found is not None, f"{row['archive']}: the coach scene does not decode")
            rec, base = found
        span = _span_template(template, row, donor) if donor is not None else template[lo:hi]
        after, detail = compile_moved(span, base, rec, row, host_row)
        require(len(after) == len(before), f"{row['archive']}: the moved coach changed size")
        detail = dict(detail, coach=coach_name(row["team"]), host=host_row["team"], source=part["state"])
    if own:
        require(sha(after) == row["applied_sha256"], f"{row['archive']}: the compiled coach differs from its pin")
    else:
        found = decode_span(after)
        require(found is not None and dressed_by(after, row, {"teams": [host_row]}) == host_row["team"],
                f"{row['archive']}: the moved coach failed its read-back")
    return before, after, detail


def plan_image(source, *, document: dict | None = None, progress=None, retail=None, staff=None) -> tuple[list, list[dict]]:
    """Compile every retail part of ``source`` (read only): ([(virtual offset, before, after)], receipt rows).
    A coach model that holds an earlier version of this option (``previous``) is compiled from ``retail`` (the user's
    retail USA image) when it is given, and refused otherwise. ``staff`` ({club: coach club}, b780 c3-looks) dresses
    each moved coach's model in the apparel of the club he leads (None: the moves the disc already carries)."""
    document = pins() if document is None else _check_pins(document)
    say = progress or (lambda message, done, total: None)
    plan, rows, clothes = [], [], {}
    with _outer_image()(source) as archive:
        parts = _parts(archive, document, staff)
        require(all(p["state"] != "foreign" for p in parts),
                "a coach model or portrait is neither the retail nor the 2026 bytes; rebuild from a supported USA source")
        require(retail is not None or all(p["state"] != "previous" for p in parts if p["kind"] in ("coach", "retired", "sideline")),
                "a coach model holds an earlier version of the 2026 coaches; rebuild from a supported USA source")
        entries = {e.name_id: e for e in archive.entries}
        for index, part in enumerate(parts):
            row = part["row"]
            out = dict(kind=part["kind"], team=part["team"], virtual_offset=part["at"], size=part["size"],
                       state_before=part["state"])
            if part["kind"] == "coach":
                out["host"] = part["host"]
            if part["kind"] in ("body_id", "photo_id"):
                out["coach"] = part["coach"]
            if part["state"] in ("retail", "previous", "home", "moved") and part["kind"] == "coach":
                moved = part["host"] != part["team"]
                say(f"2026 head coaches: {part['team']}" + (f" ({coach_name(part['team'], document)} leads "
                                                              f"{part['host']})" if moved else ""), index, len(parts))
                before, after, detail = _coach_plan(archive, entries, part, retail)
                plan.append((part["at"], before, after))
                out.update(written=True, archive=row["archive"], before_sha256=sha(before), after_sha256=sha(after),
                           changed_bytes=sum(a != b for a, b in zip(before, after)), **detail)
            elif part["state"] in ("retail", "previous") and part["kind"] == "sideline":
                before = template = archive.read(part["at"], part["size"])
                if part["state"] == "previous":
                    template = _retail_package_span(retail, row)
                    require(len(template) == len(before), f"{row['package']}: the retail coachshirt has another size")
                key = (row["team"], row["design"], sha(template))         # home, away, noon and night share one texture
                if key not in clothes:
                    clothes[key] = compile_sideline(template, _rgba(art_path(row["team"], row["design"]), 256, 256),
                                                    int(row["sideline_palette_max"]))
                after, detail = clothes[key]
                require(sha(after) == row["applied_sha256"], f"{row['package']}: the compiled coachshirt differs from its pin")
                plan.append((part["at"], before, after))
                out.update(written=True, package=row["package"], before_sha256=sha(before), after_sha256=sha(after),
                           changed_bytes=sum(a != b for a, b in zip(before, after)), **detail)
            elif part["state"] in ("retail", "previous") and part["kind"] == "portrait":
                before = archive.read(part["at"], part["size"])
                after = fallback_portrait_span(archive, before)
                require(sha(after) == row["applied_sha256"], f"portrait {row['portrait_id']}: differs from its pin")
                plan.append((part["at"], before, after))
                out.update(written=True, portrait_id=row["portrait_id"], before_sha256=sha(before), after_sha256=sha(after),
                           changed_bytes=sum(a != b for a, b in zip(before, after)))
            elif part["state"] == "previous" and part["kind"] == "retired":
                say(f"2026 head coaches: {row['archive']} back to retail", index, len(parts))
                template = _retail_archive(retail, row["archive"])
                before = archive.read(part["at"], part["size"])
                after = template[row["span_offset"]:row["span_offset"] + row["span_size"]]
                require(sha(after) == row["retail_sha256"], f"{row['archive']}: the retail image does not hold the retail coach")
                plan.append((part["at"], before, after))
                out.update(written=True, archive=row["archive"], before_sha256=sha(before), after_sha256=sha(after),
                           changed_bytes=sum(a != b for a, b in zip(before, after)))
            elif part["state"] in ("retail", "previous") and part["kind"] == "body_id":
                before = struct.pack("<H", int(part["value"]))
                after = struct.pack("<H", int(row["body_code"]))
                plan.append((part["at"], before, after))
                out.update(written=True, body_before=int(part["value"]), body_after=int(row["body_code"]),
                           archive=row["archive"], changed_bytes=sum(x != y for x, y in zip(before, after)))
            elif part["state"] == "retail" and part["kind"] == "photo_id":
                before = struct.pack("<H", int(part["value"]))
                after = struct.pack("<H", int(row["portrait_id"]))
                plan.append((part["at"], before, after))
                out.update(written=True, photo_id_before=int(part["value"]), photo_id_after=int(row["portrait_id"]),
                           changed_bytes=sum(x != y for x, y in zip(before, after)))
            else:
                out.update(written=False, changed_bytes=0, value=part.get("value"))
            rows.append(out)
    return plan, rows


def apply_to_image(target, *, document: dict | None = None, progress=None, retail=None, staff=None,
                   redskins: bool = False) -> dict[str, Any]:
    """Build-only: ``target`` is the caller's disposable output image. Retail or already-2026 parts only (an earlier
    version of this option only with ``retail``, the user's retail USA image). ``staff``: see ``plan_image``."""
    if redskins:
        with redskins_clothes():
            return apply_to_image(target, document=redskins_document(), progress=progress, retail=retail, staff=staff)
    document = pins() if document is None else _check_pins(document)
    if staff is not None:
        assignment(staff, document=document)            # a staff naming one coach for two clubs stops before any write
    plan, rows = plan_image(target, document=document, progress=progress, retail=retail, staff=staff)
    with _outer_image()(target, writable=True) as archive:
        _write_all(archive, plan)
    state = image_status(target, document=document, staff=staff)
    require(state == "applied", f"the 2026 head coaches failed their read-back on the copy ({state})")
    moved = sorted(f"{r['team']}>{r['host']}" for r in rows if r["kind"] == "coach" and r["host"] != r["team"])
    kept = sorted(r["team"] for r in rows if r["kind"] == "body_id" and r["state_before"] == "kept")
    host_of = {r["team"]: r["host"] for r in rows if r["kind"] == "coach"}
    notes = [f"{r['team']}'s head coach is not one of the 32 2026 coaches but stands on model {r['value']:02d}, the model of "
             f"{coach_name(r['coach'], document)}, so he shows that face in {host_of.get(r['coach'], r['coach'])}'s colours. Give him "
             f"a model no 2026 head coach wears (c06, c11, c50 or c51)." for r in rows if r["kind"] == "shared_model"]
    return dict(label=LABEL, option=BUILD_KEY, state=state, runtime_witnessed=False, parts=rows, written=len(plan),
                already_applied=len(rows) - len(plan), changed_bytes=sum(r["changed_bytes"] for r in rows),
                moved_coaches=moved, kept_coach_models=kept, notes=notes)


def verify(source, *, enabled: bool = True, document: dict | None = None, staff=None) -> dict[str, Any]:
    state = image_status(source, document=document, staff=staff)
    require(state == ("applied" if enabled else "retail"), "the 2026 head coaches do not match the request")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False)


# --- pins (development) ------------------------------------------------------------------------------------------

def look_pins(raw: bytes, row: dict, donor: bytes | None = None) -> dict:
    """b780 c3-looks: ``scene_sha256`` (the coach's compiled scene without the apparel) and ``apparel_sha256`` (his
    club's shirt, jacket and chest logo at every palette size of the ladder) of a pin row, from its retail archive."""
    rec, base, _detail = compose_scene(donor or raw, row)
    regions = apparel_regions(rec)
    apparel = {}
    for size in PALETTE_LADDER:
        edited = bytearray(base)
        write_apparel(edited, rec, row, size)
        apparel[str(size)] = apparel_digest(edited, regions)
    require(apparel[str(int(row["palette_max"]))] == apparel_digest(base, regions),
            f"{row['team']}: the apparel does not quantize the same twice")
    return dict(scene_sha256=scene_digest(base, regions), apparel_sha256=apparel)


def record_pins(retail_image, teams: dict, portraits: list[dict], superseded: dict | None = None) -> dict:
    """The pin document from a retail USA image and the shipped art: retail and compiled digests of every part.
    ``teams``: {club: {"team_code": "13", "body_code": "21", "hide_glasses": bool, "head_recipe": dict | None}};
    ``superseded``: {archive: [applied SHA-256 of earlier versions of this option]}."""
    rows = []
    superseded = superseded or {}
    with _outer_image()(retail_image) as archive:
        entries = {e.name_id: e for e in archive.entries}
        tx, _fill = _tools()
        for team, spec in teams.items():
            code, body = spec["team_code"], spec["body_code"]
            name = f"c{body}.iff"
            entry = entries[name_id(name)]
            raw = archive.read(entry.virtual_offset, entry.size)
            chunk = tx.parse_chunks(raw)[0]
            row = dict(team=team, team_code=code, body_code=body, code=body, archive=name, outer_index=entry.index,
                       outer_size=entry.size, span_offset=chunk.offset, span_size=0x20 + chunk.stored_size,
                       retail_sha256=sha(raw[chunk.offset:chunk.offset + 0x20 + chunk.stored_size]),
                       hide_glasses=bool(spec.get("hide_glasses")))
            if spec.get("head_recipe"):
                row["head_recipe"] = spec["head_recipe"]
            if spec.get("disc_tints"):
                row["disc_tints"] = spec["disc_tints"]
            if spec.get("glasses"):
                row["glasses"] = spec["glasses"]
            donor = None
            if spec.get("donor"):
                dentry = entries[name_id(spec["donor"])]
                donor = archive.read(dentry.virtual_offset, dentry.size)
                dchunk = tx.parse_chunks(donor)[0]
                row.update(donor=spec["donor"], donor_sha256=sha(donor[dchunk.offset:dchunk.offset + 0x20
                                                                       + dchunk.stored_size]))
            row["art"] = {n: sha(art_path(team, n).read_bytes()) for n in art_names(row)}
            if geometry_path(team).is_file():
                row["geometry"] = sha(geometry_path(team).read_bytes())
            if body != code:
                _site, value = _coach_body_site(archive, team)
                require(value == int(code), f"{team}: the retail coach record names body {value}, not {code}")
            for size in PALETTE_LADDER:
                try:
                    compiled, _detail = compile_archive(raw, dict(row, applied_sha256="", palette_max=size), donor)
                except ModernCoachesError:
                    continue
                row["palette_max"] = size
                break
            else:
                raise ModernCoachesError(f"{team}: the 2026 art does not fit {name} at any palette size")
            row["applied_sha256"] = sha(compiled[chunk.offset:chunk.offset + row["span_size"]])
            row["superseded_sha256"] = [d for d in superseded.get(name, ()) if d not in (row["applied_sha256"],
                                                                                          row["retail_sha256"])]
            row["fit"] = _detail["fit"]
            row.update(look_pins(raw, row, donor))
            row["sideline"], clothes = [], {}
            for variant in PACKAGES:
                package = f"{code}{variant}.iff"
                pentry = entries[name_id(package)]
                praw = archive.read(pentry.virtual_offset, pentry.size)
                index = None
                for k, c in enumerate(tx.parse_chunks(praw)):
                    if c.kind == "TXTR":
                        dec, _ = tx.decode_chunk(praw, c)
                        if tx.parse_texture(dec, c).name == "coachshirt":
                            index = k
                            pchunk = c
                require(index is not None, f"{package} has no coachshirt")
                span = praw[pchunk.offset:pchunk.offset + 0x20 + pchunk.stored_size]
                design = dict(SIDELINE)[variant[1]]
                key = (design, sha(span))                 # home, away, noon and night share one texture
                for size in SIDELINE_LADDER if key not in clothes else ():
                    try:
                        clothes[key] = (size, *compile_sideline(span, _rgba(art_path(team, design), 256, 256), size))
                    except ModernCoachesError:
                        continue
                    if clothes[key][2]["fit"]["encoder"] == "greedy":        # the thorough encoder takes seconds
                        break
                require(key in clothes, f"{package}: the clothes texture does not fit at any palette size")
                size, after, sdetail = clothes[key]
                row["sideline"].append(dict(package=package, design=design, chunk_index=index,
                                            chunk_offset=pchunk.offset, span_size=len(span), retail_sha256=sha(span),
                                            applied_sha256=sha(after), sideline_palette_max=size,
                                            superseded_sha256=[d for d in superseded.get(package, ())
                                                               if d not in (sha(after), sha(span))],
                                            scratch_needed=sdetail["fit"]["scratch_needed"],
                                            scratch_retail=sdetail["fit"]["scratch_retail"]))
            rows.append(row)
        prows = []
        for p in portraits:
            entry = archive.entries[p["outer_index"]]
            span = archive.read(entry.virtual_offset + p["chunk_offset"], p["span_size"])
            require(sha(span) == p["retail_sha256"], f"portrait {p['portrait_id']} is not retail on this image")
            after = fallback_portrait_span(archive, span)
            prows.append(dict(p, outer_id=f"0x{entry.name_id:08x}", applied_sha256=sha(after)))
            _site, value = _coach_photo_site(archive, p["team"])
            require(value == p["retail_photo_id"], f"{p['team']}: the retail coach record names {value}")
    return _check_pins(dict(schema=PINS_SCHEMA, label=LABEL, teams=rows, portraits=prows))


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="2026 head coaches: status or apply on a disc image copy")
    ap.add_argument("command", choices=("status", "apply"))
    ap.add_argument("image")
    args = ap.parse_args(argv)
    if args.command == "status":
        print(image_status(args.image))
        for key, value in sorted(resource_states(args.image).items()):
            print(f"  {key}: {value}")
        return 0
    receipt = apply_to_image(args.image, progress=lambda m, d, t: print(m, flush=True))
    print(json.dumps({k: v for k, v in receipt.items() if k != "parts"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
