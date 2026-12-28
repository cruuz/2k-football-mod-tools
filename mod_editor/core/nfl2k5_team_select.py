"""Team Select in the look of the new menus, with a large helmet and the whole uniform of every kit. Build only, off by default,
128 MB and 16:9.

Seven definitions of the original are the page with two sides (Play Now, the other modes, Xbox Live), and the 2-Minute Drill brings
an eighth in its own code. They share their actions, so all of them change together: the drawing is ours, and the page's own way through teams, uniforms, sides, VIPs, Maximum
Passing and random teams stays the game's. The ratings are the numbers this disc prints. The old drawing also ran the page's
clock and set where the ratings run to; ours calls the same two places. The start of MyNFL, where the user picks his clubs from the
list of all, gets the same look; list, cursor and choice stay the game's. Source: tools/team_select (with tools/menu_look).

The pictures are drawn during the build, behind every step that changes a uniform, from the uniform files that are then on the
disc (``nfl2k5_team_select_draw``): two archives added to the disc, read picture by picture while the page is open and given back
when it closes. So they always show the uniform the game wears, one that somebody made too. A file that cannot be drawn keeps the
game's own helmet card. No save changes.
"""
from __future__ import annotations

from base64 import b85decode
from pathlib import Path
import struct
import zlib

from . import nfl2k5_rdata_sites as sites
from . import nfl2k5_team_ratings as team_ratings
from . import nfl2k5_two_minute_drill as drill
from . import nfl2k5_widescreen as widescreen
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_team_select"
BUILD_CAPTION = "Team Select in the scorebar's look (experimental)"
HELP_TEXT = ("The page where both teams are chosen fills the whole picture: large helmets, the uniforms when you change them, ratings, "
             "stadium, every controller with its VIP and every button that does something; the start of MyNFL gets the same look. "
             "Needs the 128 MB memory option and widescreen; the build draws the pictures from the disc's own uniforms, which takes a few minutes.")
CODE_SIZE, STATE_SIZE = 32768, 512
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", STATE_SIZE, 16))
PLAIN_PAGE, BELOW, OLD_DRAWING = 0xF3DA0, 0x6C080, 0x2C1250     # page handler, "draw the page below", the page's own drawing
PAGES = (0x52728C, 0x5262D0, 0x526948, 0x5265F0, 0x5275F8, 0x527950, 0x527CC0)       # Play Now, the other modes, Xbox Live
LIST_PAGE, OLD_LIST, CLUB_PAGE = 0xF40F0, 0x31FC40, 0x589D80      # the same for the start of MyNFL: one club beside the list of all
ROWS_AT = 0x5015DC                                                # which table of rows Game Modes shows; the drill's is longer
CLUBS, STYLES = 40, 16


class TeamSelectError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise TeamSelectError(message)


# ---------------------------------------------------------------------------------------------- the program

def _table_place():
    return LABELS["big_helmet"], CLUBS * 2 * STYLES * 2


def program(base, state, ratings, table=None):
    """The program's bytes for its place; ``ratings`` = addresses of offense, defense and overall as this disc prints them;
    ``table`` = the numbers of the large helmets when the pictures are on the disc."""
    out = bytearray(zlib.decompress(b85decode(BODY)))
    for (place,) in struct.iter_unpack("<I", zlib.decompress(b85decode(PLACES))):
        at, kind = place >> 2, place & 3
        struct.pack_into("<I", out, at, struct.unpack_from("<I", out, at)[0] + (base, state, -base)[kind] & 0xFFFFFFFF)
    struct.pack_into("<3I", out, LABELS["rating_calls"], *ratings)
    if table is not None:
        at, size = _table_place()
        require(len(table) == size, "the table of the helmets has the wrong size")
        struct.pack_into("<I", out, LABELS["big_there"], 1)
        out[at:at + size] = table
    require(len(out) <= CODE_SIZE, "Team Select has outgrown its place")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def _where(payload):
    if space.status(payload) != "applied":
        return None
    rows = {row["kind"]: row for row in space.layout(payload)["allocations"] if row["owner"] == OWNER}
    if not rows:
        return None
    require({k: rows[k]["size"] for k in rows} == {"code": CODE_SIZE, "data": STATE_SIZE}, "wrong place for Team Select")
    return rows["code"]["va"], rows["data"]["va"]


def _actions(image, page):
    """{message: address of the function's word} of a page's own list; one action for each message we take."""
    read = lambda va: struct.unpack("<I", image.read(va, 4))[0]
    row, out = read(page + 4), {}
    while read(row):
        action = read(row + 4)
        if read(row) in (7, 8, 9):
            require((read(action), read(action + 0x24)) == (1, 0), "Team Select's list of actions is not the game's")
            out[read(row)] = action + 4
        row += 8
    return out


def pages(image):
    """Every page with two sides on this disc: the game's seven, and the 2-Minute Drill's own copy of Practice's where the drill is in."""
    read = lambda va: struct.unpack("<I", image.read(va, 4))[0]
    rows = read(ROWS_AT)
    return PAGES if rows == drill.ROWS else (*PAGES, read(rows + drill.ROW * drill.ROW_AFTER + 8))


def hooks(base, image):
    """[(name, address, the game's bytes, ours)]; actions that several pages share stand here once."""
    word = lambda v: struct.pack("<I", v)
    ours = {name: word(base + LABELS[name]) for name in ("select_page", "club_page", "nothing")}
    rows = {}
    for page in pages(image):
        rows[page + 8] = ("page", page + 8, word(PLAIN_PAGE), ours["select_page"])
        for message, at in _actions(image, page).items():
            rows[at] = (f"message {message}", at, word(OLD_DRAWING if message == 8 else BELOW), ours["nothing"])
    rows[CLUB_PAGE + 8] = ("MyNFL's page", CLUB_PAGE + 8, word(LIST_PAGE), ours["club_page"])
    at = _actions(image, CLUB_PAGE)[8]
    rows[at] = ("MyNFL's drawing", at, word(OLD_LIST), ours["nothing"])
    return [rows[at] for at in sorted(rows)]


def pictures_on(payload):
    """The table of helmets in the program, None without pictures."""
    where = _where(payload)
    if where is None:
        return None
    image, (at, size) = XbeImage(payload), _table_place()
    return image.read(where[0] + at, size) if struct.unpack("<I", image.read(where[0] + LABELS["big_there"], 4))[0] == 1 else None


def _ratings(payload):
    """Where offense, defense and overall come from on this disc: the modern ratings' own three, else the game's."""
    return team_ratings.entrypoints(payload) if team_ratings.allocations(payload) else (0xC4830, 0xC4860, 0xC48A0)


def status(payload) -> str:
    """retail, applied or foreign."""
    try:
        where, image = _where(payload), XbeImage(payload)
        found = sites.status(payload, hooks(where[0] if where else 0, image))
        if found != "applied":
            return found
        if not where:
            return "foreign"
        table = pictures_on(payload)
        if table is not None:                                               # helmets are numbered from 1 without a gap
            used = {n for n in struct.unpack(f"<{len(table) // 2}H", table) if n}
            if not used or max(used) != len(used):
                return "foreign"
        return "applied" if image.read(where[0], CODE_SIZE) == program(*where, _ratings(payload), table) else "foreign"
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def _drill_place(payload):
    """The word in the drill's own page record that is ours too, None without the drill."""
    return next((page + 8 for page in pages(XbeImage(payload)) if page not in PAGES), None)


def _drill_too(payload, rows):
    """The drill's page stands in its own sealed code: that one word goes in with the seal renewed."""
    at = _drill_place(payload)
    if at is None:
        return payload
    code = next(row for row in space.layout(payload)["allocations"] if (row["owner"], row["kind"]) == (drill.OWNER, "code"))
    was = XbeImage(payload).read(code["va"], code["size"])
    now, (old, new) = bytearray(was), next(row[2:] for row in rows if row[1] == at)
    require(now[at - code["va"]:][:4] == old, "the 2-Minute Drill's page is not as it was made")
    now[at - code["va"]:at - code["va"] + 4] = new
    return space.install_code(payload, drill.OWNER, bytes(now), previous=was)[0]


def apply(payload, *, enabled=False, memory_mb=128):
    """(executable, receipt). Off = the bytes that came in, untouched. 64 MB and 4:3 builds keep the game's own page."""
    if not enabled:
        return payload, {"state": "off", "changed": False}
    require(memory_mb == 128, "Team Select needs the 128 MB build")
    state = status(payload)
    if state == "applied":
        return payload, {"state": state, "changed": False}
    require(state == "retail", "Team Select has other changes")
    require(space.is_scaleout(payload), "Team Select needs the 128 MB build's space")
    require(widescreen.status(payload) == "applied", "this page is drawn for 16:9; a 4:3 build keeps the game's own")
    ratings = _ratings(payload)
    if _where(payload) is None:
        payload, _ = space.extend_scaleout(payload, REQUESTS)
    base, data = _where(payload)
    payload, _ = space.install_code(payload, OWNER, program(base, data, ratings))
    rows = hooks(base, XbeImage(payload))
    payload, _ = sites.apply(_drill_too(payload, rows), [row for row in rows if row[1] != _drill_place(payload)], OWNER)
    require(status(payload) == "applied", "Team Select did not read back")
    return payload, {"state": "applied", "changed": True, "code": base, "places": len(rows)}


# --------------------------------------------------------------------------------------------- the pictures

PICTURES_CAPTION = "Team Select: large helmets and uniforms"
# archive: record on the disc, archive on the disc; width, height, bytes, slot, the texture's word (DXT5, one size)
ARCHIVES = {"helmets": ("helmets.iff", "bighelmets.cdf", 512, 256, 131072, 133120, 0x08910F29),
            "kits": ("bigkits.iff", "bigkits.cdf", 256, 256, 65536, 67584, 0x08810F29)}


def helmet_table(clubs) -> bytes:
    """What the program looks up: number + 1 of the helmet for club, side (visitors, home), style; {kit: number}, 0 = none."""
    table = [0] * (CLUBS * 2 * STYLES)
    for kit, n in clubs.items():
        table[(int(kit[:2]) * 2 + (kit[2] == "H")) * STYLES + int(kit[3:])] = n + 1
    return struct.pack(f"<{len(table)}H", *table)


def slot(archive, name, blocks):
    """One picture as the game reads it: resource header, texture object with its name, blocks."""
    *_, size, room, word = ARCHIVES[archive]
    require(len(blocks) == size, f"{name} has the wrong size")
    text = name.encode("utf-16le") + b"\0\0"
    at = (0x20 + len(text) + 3) // 4 * 4
    body = bytearray(0x80)
    require(at + 0x1C <= len(body), "picture name too long")
    struct.pack_into("<4sII", body, 0x0C, b"TXTR", 0x11, at - 0x13)
    body[0x20:0x20 + len(text)] = text
    body[at:at + 0x1C] = struct.pack("<7I", 0, 0, 0, word, 0, 0x80000000, 0x1FFFF)
    return (struct.pack("<4sIII", b"TXTR", 0x80 + size, 0x80, size) + bytes(16) + bytes(body) + blocks).ljust(room, b"\0")


def archives(pictures):
    """[(file name, bytes)]: two records with their sorted hashes, two archives, from {archive: {name: blocks}}."""
    from . import nfl2k5_historic_styles as hs
    records, bodies = [], []
    for archive, (record_name, name, *_, room, _word) in ARCHIVES.items():
        chosen = pictures[archive]
        require(bool(chosen), "Team Select's pictures are missing")
        members = sorted((hs.member_hash(n), n) for n in chosen)
        require(len({h for h, _ in members}) == len(members), "two pictures share a hash")
        head = struct.pack("<4sI", b"CACR", 0) + bytes(24) + name.encode("utf-16le").ljust(64, b"\0")
        records.append((record_name, hs.build_record(head + struct.pack("<II", 0, room), [h for h, _ in members])))
        bodies.append((name, b"".join(slot(archive, n, chosen[n]) for _, n in members)))
    return records + bodies


def _image_state(path, want):
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_music_archive as archive
    with archive.Disc(Path(path), descriptors=()) as disc:
        target = hs.Target(disc)
        have = [target.has(name) for name, _ in want]
        if not any(have):
            return "retail"
        return "applied" if all(have) and all(target.get(name) == data for name, data in want) else "foreign"


def image_status(path) -> str:
    """retail, applied or foreign: whether both archives are on the disc (their bytes are checked when they are written)."""
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_music_archive as archive
    try:
        with archive.Disc(Path(path), descriptors=()) as disc:
            target = hs.Target(disc)
            have = {target.has(name) for row in ARCHIVES.values() for name in row[:2]}
    except (OSError, ValueError, IndexError, struct.error):
        return "foreign"                                                   # not this game's disc
    return "applied" if have == {True} else "retail" if have == {False} else "foreign"


def add_pictures(path, progress=None):
    """Draw every uniform and helmet from the uniform files of this private build copy and add both archives to it. Nothing that is
    there changes. -> (the program's table, receipt)"""
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_team_select_draw as draw
    require(image_status(path) == "retail", "the disc holds other pictures of Team Select; rebuild from the original disc")
    with hs.Source(path) as source:
        clubs, pictures, bad = draw.draw_all(source, progress and (lambda n, total: progress(PICTURES_CAPTION, n, total)))
    want = archives(pictures)
    receipt = hs.rewrite_archive(path, {}, want, verify=lambda p: _image_state(p, want) == "applied")
    return helmet_table(clubs), dict(status="applied", files={name: len(data) for name, data in want}, helmets=len(pictures["helmets"]),
                                     uniforms=len(clubs), kits_with_the_games_card=bad, **receipt)


def show_pictures(payload, table):
    """The executable that uses the pictures: the program with its table filled. Needs the page itself (``apply``)."""
    require(status(payload) == "applied", "the large pictures need the new Team Select")
    where = _where(payload)
    if pictures_on(payload) == table:
        return payload
    before = XbeImage(payload).read(where[0], CODE_SIZE)
    payload, _ = space.install_code(payload, OWNER, program(*where, _ratings(payload), table), previous=before)
    require(status(payload) == "applied" and pictures_on(payload) == table, "Team Select's pictures did not read back")
    return payload


# Generated by tools/team_select/make.py
LABELS = {'select_page': 22748, 'club_page': 20264, 'nothing': 22820, 'rating_calls': 22824, 'big_there': 31652, 'big_helmet': 29092}
PLACES = (
    b"c-"
    b"j@!e@xVM9LMq3XG4QJ^s*ySaXSmO9O=!VkaRnXtwTxAJndA}E3s)|;Zi$)ROfaU6xdZ~k<mIgD{NS2qoU%EuXHvjbhpAf+u3dl3pd=(!os>$Pycv"
    b"~@8|dX{r-"
    b"GzR2gYCcHuDo#l7RCN#mvY_z;t>ldA9?p2(NZ;7?2~ke1+?LaBa&l*Ph{QpY5z%^{sdUXfIZvB{FV7}F#_ic9#OF10wNPB>;r9t03X4vt%-"
    b"21L=1v0E9NDcv@UwP=8Sw&X<?`{qdLGRby_l!P^xHS^flMf;lhjF(I86~uNwYdzBX8mSu>mPkcQrBJOjyiDp_E|qvW0}0qxk|UCcuaeHgwwgFlj|"
    b"99AkvoQA_Y*6+)<~l$Su2$zia}g~ZJp#q3)1k_v1S8v&;i><VuuC)CSux5j*m*!Tj@gz!;eY%k5j8{oP)Y2r4jhHOJQtzN*cFAy0lX=yQIa~h9fw"
    b"CtsP`<^x-NN?Pl#B?gYNQoCD83>H_bx)ES=V$R#9czjP{0|MT3*3*0?|IDtN-"
    b"k=G<`MHsGT=DmoQcoVHs59|l|ewiAe2N^^otb0X@AdS3NrCNls;5DfcQFI}N<|yZ31eJ#vM-&+ZU+2D%M)VEpfc!S%haXMwy-"
    b"6;Ii3=Vyyd@oLmwIsym$CD0sq`J{fQA@nBaQ5Py!H2q>lky;gmz5%fV~jJ5$yj+I*!sfd*CSYJ|;G#KIQDs_)UB+)gXf_*!%@^aT2jFd9%pD+rt="
    b"+qvj;{i5AT0rA`Q-"
    b"8J)0j5iJSgh36D|A=l44`i7cf1h#L<38?{cg6lMSV(S^{5KL04z&0GfC%6RX_q@G9?hcN#QY+p?=?}cSA6Wwr+EJULK8V40jyw_ii8fNmPg5_9oX"
    b"5}9Bf~tz(Fgs)85kbocXxrDFoYeyN&_hVjk`zPF!L@-W$3^Vbcr?aqXR`*e)mXX(PeT%>+jNOc>bVol-"
    b"!ZN!hV18cF>6fSGha%|4sbZ{SWUHDHQ(4SqRIh9pUjtLj^|l*BeD(Vc`u%K5Qv8YC{}J45M;_kr$n?O*C@ajmB{FM%LYAREI8yQK-"
    b"l$?`9+WWY!cLrQx5#7{*|mN*g897)K|9C75pHb{YjxIfM8xh`O1?f!r+2HY&fJF^nK@j!^?fFjU6hxvZUM)C8A{@A*cxXhROwcN*=0h5T~zL>#K1"
    b"4hSQGEq573k$~fFqcQ|hT*<!ZgJ%J;BL{yK``trL(2a_PMl0Z1L_OR_1&fL4KBErAtJ$-"
    b"LSm0U0zSy^v_+iyD_5d|nMn6iI8^th+K`&>opg!nE?St%x6znU>6<JjKX#1%f5*S@$)UuX4TF3n%2S*)iVIi=dvrxW)8X$?_M)C=e7aATm8h{=#T"
    b"7~U60c(>{Q9bkd=bS+n*3-"
    b"0+g@V)rE_e|@2oc0#A%iUJyO|3&yl6xSF~pHX2HL}1xZp+rjffxy3rS?5z3d4Wya*tK2;#7=_4hI#&ae1J0F4MCf*9hkkVFPqC_x-"
    b">!UZ?<HGOcx1vmZ&<}eS1"
)
BODY = (
    b"c-rl~ZFm$#)-c?Y%#Z;l^Z<bk8YOD721U#$?h+LVNd|BwI3y$_fq*E9VE{##0bE5BJLA$evm#%9++-"
    b"J4cy4xAZ+Uk42naX{tVw{?7`U~Ygb)zijuSC_2mxa1J?B)<BvJRh-s`=t`}y-2tnT_ab?Q{rsZ-~isvece31($lf>p^#u;s|-"
    b"vU8_PXWPr#S|S8N{zN|L-<QxL2*Mr)k76aF*cb3b75`PLjyQ9{5h(tvQ7pX>D|n;iYx*YxA_e)hUQ=Qgl*jD)w^s)Uay4X3m<Ji@RyiXfUP-"
    b"sXYp#4<KJ6Ct=r~c(HYNlB$tBTV9*Xpb@Yy9XKRX5@Dnw3*_s%dcjfT_=Gdzx65@*$45(n~{{_=!Ucmdic#OVQXgdmPcwL^%9kPJ|E2$N!JQj-Ls"
    b"bX-"
    b"m9!}tOueIOgl?GpfH{$p{M#F<r?HCoBF%C0d;p)LYmjg#dsx;%T<jKYI%p`>0Ag_31J`au{nW5iY?1*i4NmPkQyVo#H$$q9=hYBCZ$5s{IRWpfjj"
    b"_bFwpY%;z9w8bsB+*U`Oqd|}TEJ9E+<8;^I2*K~QeI%G7BjgULC4zY-"
    b"#9_q5Jg>&+r|TjFp1m{yO02wO^sD+xD5(0@>OG>5ss#*19kXW@9;~ziK|xDpA9&@u6i<Rp`dE~{YL_qQ+su)IGzDmzz)36SluaSR^4tJUWR=xN2("
    b"u3MU<#v)t;J?xPZY#;@rp6O#ZSZh=2&S;AG}Enk5%#NN&z~>T2=#^>ABfc-"
    b"%y@6uW>ZUE80_X+C8@``Bs12F>&|(Dea2~iMwBjNU2%eZ$$h2z!Q<_=Ab1ls5t@!GiJ>$L^7t!U*sMTOoEWTR#r!RQl(qVzGMQ!u9uy`i1<NsB7c"
    b"8Y_Aeg!Sp49c=~z|JYU<#?i4a&{HH0%aTR!Hfdo8Aad4p%TxO?=Z(!=rMfd=W5_>|ARk>i8sils4vr=Jvv2&!&VUNFKDm@y0cMg5UK&z28LZB|$n"
    b"gOySnkmhK_6{2ih{hmb-"
    b"6!T6O3=`z^MKrDNVWLqi$G5mUQg*gW9r0d^bTA^=?g&UL+6A#3$5<+A6FzDy1fX3}<pGa5rQLgzGTkhz`fnIxfX+7G*=AEpF9S&MN#<;mYHZSqwx"
    b"Qln_m0koDN^;@0d9=~_-"
    b"o^R4W9l|N3pk$bkMpsc#G8G@pg#2(<7ir>Uh@MRxG_>j`yCE4)zJQh`a65b)*Qod&$?ZS3p8DstfXIxK=wFd;xF2gHm0*bnO{W|1@#8&E>1}ej9v"
    b"1+&$S9LHWgA9TR3sEbul$^VVYNMORn6_tRo!va3(o=~Ey~yw$--"
    b"N8lg~DU79DCGHl8o`v4=;_mSgjs{9S?;Xq8#?h$6RP2D>I<CBCz7K{3rt0D6Z1EGs0|DvN_>>xto-W;p^lFZVpcz7+8EcT>HGH0cF$?8-"
    b"an~or9A#&qQ*2(~8+gsD!zVBjFF6elp>M5a@ZiBh-}-"
    b"~AbJob`q&9n&X4z392x_La#@UIoWAjFwq?SmnuwAoMQjtw7ysVjhw%H&q3On>yVf+i;sBAd`ykGCnY_D8|tDwH_Ao0zc#5hO%zG(nf*0u?-"
    b"x%BK#NO*0`YkgCfm=U*c(3ep>2J+YH^C7A@V<~CZ3n3*PO3>einy}#b9OdAoF&Z^uP2hUQ1kGuao8?n#k+tj-"
    b"DBo1}DLh-$=zU1M(~2E&#;8ShH99~!cCE0@{Y<|8DxlV&+-XZhG;&om)T=*rVd>pd-vBD!WZrh5BuhS_#U<#s0f?;0C$gEh4XED$B|vrXu9K=uz7"
    b"Ei`3Q5Xr*T3r`*oz$2x|XtSdUF?cDJj&O;?=8-b-"
    b"y7yG+LE3T8TFpa|DQJn^y5Kl+1867K;Z~U!DasU^xW6&;rHs`pHnz?8m33H=Wk%)XZ3|ViG3n+~$H2)zS?!)OrPL70bSE=;l_01oWr13QWJ;Uv=7"
    b"eG#GJG)d*C+o{r7$&q91YBtjiqTY?*<53@>-"
    b"+5o2u0o$AFwD&P~YJVyMzmMgLALIJ%H?TI+B>OOf?L^!#D_J<G%fAoha2R!=eX2rmSX%Hsj+b4!(a$pkx+1IM@2|oTy8GshP+Px&nEvARZstHyzE"
    b"*0BTZ2;y{0cqF(Y17QQ>!}Ps;#)*e63i?xnBASke$;(e5B>HX_lkVrRF--QjdeWu;bK<7H#2mC9_2@xsKd%S+g965@ZU^*``LT$U*lsA+V(ds~*<"
    b"$<})w=ShbC+wgp`<hR(}s;#mZa))Dx;R@Zppq_#8zC?P~`G?Y2l)qC0@W{{-}i4l+-UqerP-UwxI*<qwuKX#2z5$x+u9UhsNVNZA3;E`#S4#mwVY"
    b")u5F=JNZ1P=LFMf5lm;E!l0(zqA#iI5<&_7fw{2)U?7D9Hfcn#tV&~ozxsxw45f**>dW_NmZ0;K-_D%QlKaBUkv5G`k$DaZiP`*Th-"
    b"{xw3@IKJ4ZMITH$fIT5~pi2EA-CUEF4BtUIYSzc;9<5Qm}zYg7S7)zXQh!pCHQ<~+{pLv8F`s?=fjRw7udW)bEILQ|b~SS>o<eE3xPuMm?KP@$0)"
    b"UVm{kv=^cvXu+{>0k~#>YdVNfM;kAnY+4+HP!MfAezHkBq7@#}>Vkt#Hfn%cJB;Jmf<t*oJ=l$SP!Ggf;Zf~yZ~$OO;7kP0Jlb5<4Q%fPTpP5}Ea"
    b"f0zPOauVbn3z~o8~;KIcsq&mrjBGGXNyY&U)rmv(^B^!`Aj|V0k5{9)$_~cSygpJAIsaYxQ6BN*~puXo<udEKztI8Y@&=ABD9sLF$SUeJK$0!%kU"
    b"aPU#SR?E9XwG$ec8C~Mmx&}@SQRdQmvnB>w&jW*BY^F-"
    b"aMz*P=~!gwyFxk%R^xPer}_^x=yXcik(fPF=7=K^MC0`%GjlRh)Ss*$`vkvucOj4xQ^Bd*gT_pzRJJN|9mg?6e7FR1&?HLA;nr%ONo9b@^@)(jNp"
    b"ZVQ)_iVu@oAph;F*FYA&#$}=3MY0f|+Ip8EF!M)z1`ux`gj^+^j_fU9DefJlwQxC!Z>$)cd{RBBO4m%DMCn?D=Mk6%AD3r@7H6NwxOBZ0%6YRK3d"
    b"=cu!shO)S*$Py1;@UY&Y0xSJiyvk=syYdV1JyV(>wu+@*1xl#P)}0n$%TV1<K6e0Ci!^hkJKyPvvP}o!l;F)PPDg(#@pnreTfJm#(sdxFbWVU|3z"
    b"%m$B062~t&({sIggZGwH(wVVWFyz5jF$1azw(!dk3DhX?xf!$Z(ZLx>p*M=%&Wg$54C5YE>g;%fAlrfqXX+J)Ph`uQ(%s;r?&7H>Hn44YJHU^9}u"
    b"sM`MyX-rT><_!WPsK>O-M{+p>30cIM}KAXdQ|7+o%K+#Yz1)Q^A6^?B5iGfv=F>s+TR3`7d=n$NWAF#hk(q1#nKkvWrR|ESUGaJjZwD38}VaY+-"
    b";sD`;LB(`l(pHo2p_8O+(p-"
    b"7(I7M`w{YG?>f2A&g;rfn?fYZPOH(eR`&(Kam8aPeMA7Ymp9}`U{k<UtJlLcY=B~$c%aV&jyU+AMpOD6sbko(w?nCTqj;sVzKN(s;`Jq$Ai5s0%H"
    b"``X8}y=L6*;CA=T|%Ls}sv}VMu*UEYCtact7IPBDM8Mg_a%zdl_MDq=rE9LOMW2W~~nP!9h(IAgcmFv<fT;nsEt$<tueWc>B+<>Ea_5jFGnD8>T1"
    b"HYrT5PXoyC}(cq|4AB(H;wIcv1oqU|s60=rOi%{#&5_%n<saCC`4I*x1hNM8Mt8!CAgy6QadgU>zp@>Rb_wiZ8m$H%O)Ys@8$}1_UHW*<dtaS|RV"
    b"(y5KRzo#Dng>vU&DUr^K~5lbvhNU$Dw1`=k8xE{B259U;t=%$LDk3X9HUCWTE*FL2i3=7R9|hl4{XUaw#3E0@cR*jeU2@JaK!&q?SvoI&im=wsXt"
    b"Xaqj&9@y=#N@8>*fBQ?*C`sCEy^86V!A_)OVJYvXkpSMP;(m~#6`6}KV~IW(^*6#_rpbHGkkR#=q>^Z|bcTd-Y_ZvexO6L${=V`>Z-"
    b"Xr3hL`iq`uxn2KX?a060n4kr-"
    b"2g)m~WG%N&gnUH^Mk*6*CfM7+z}(;HY|k?U2iY&04o!g(!$$i$XVIRbO@qzkJUp$yy(pUE5|}rRd1HI+Wc|KH@iel|u&pxVz#x$`V+-"
    b"Z#)_7Q2kmqvG-8>Rn$ak{>Jp(8yX*gQ@1d3_ey-"
    b"0{=p&`+}7YpPnEvFOOg01M@3~0eE=wDnkD$#>^K@$pW!ZL!<%K^h?R0Dwy=)HwnbI+yrjstmnuogA5rV^v18MbE;p49*5cmSWi=pt>(b%rc0YuiG"
    b"be2m}s1d8w?yGxBm-Ab#NiHiFFK9BpGUGvT4TeJ&$jsp9?FQCYc>rrGQ)qOwZ$8+ON|A0~nl(OlYFL2xKB;X9S59nO**K4$k$i|DWL){%Ze-"
    b"y1T{<g#dWdNvFxoDzzoAbzkiY556w(aP)qRzPVOW&Zf9-"
    b"~IbK|L4Jjus70Gi;gBxStv7Mjs+HmhV|vSfwsYU1;NjpjqPQaYYDZULIx~Rx|DDLJ&ZxVW^oghPFT>(R{|>BvL<`Pb2#OZ0G3tQ27wY)T!M-D%S-"
    b"7@Ff7$_kV-^iKG622{@BXz%66~-u?|4eVQc!Y0tE46+{nVY_?TI6k#_juV25;ka}vsC=#G3-RNyBv{H7X1~3-"
    b"nd#m+KK&ljWQhP9`$ko4v@c>@mbH{D*muZq}oU#4;^}DR(#1*z`-*H<aH(P2OsQ?E!W1$-CAy>rme~_E!R`mEBK*l030xp9(We9l?&P1Zh-"
    b"0eZA*Uam2ErO1(Sstcd#ejLCg7%FHvDXT!wIvD1zpzQV@uDZnrQZVVULZSLfX^U@95$LIc^)dwXWdbGVn(&>)Op2`RIv>O3V>>sF_7jZqao%8E2Z"
    b"$VE7$Kl>eAmO6$Dh<R457d0h=M>q~<T`;I6OLIgSP#2&<B56L;GN`szG=i)EW#s*VV@nd*zBc!B%ta8O430&))Qu($;GJP792hP~7Bre#&O-"
    b")k01o`f{3_pdm#Hy&bZD@PTOgUng&ny$YIbCv7TSED-pmjaw{AFYL0UnAl1#z<qayTYDaNL5aPhv=-"
    b"G&at;VY6iq>eT|;!8rf06AIuv7RT<<QXp1!Fv~e2>G}@=ALX$2@6J?abjt<-"
    b"nrEv+_`a#mfV}lWnMiAI*LwcCc=pXWd{CW0TMM76#_abhmMQH;tAI^K_>NoBL>QWARhHozEIwwG6Xyx`$-"
    b"k{A3D9`H&M(tT%fIi$kufVHh6+C+O4wTlZw05z7xhTKM5cvPqHJ7fFp%80K@<GniN})~3wE7yK?^j%7x<|O$C{;yBH~PLb$lXs?XT5#3%QaO$2D9"
    b"=;UV*#c+F5TGOLHQGt6l!_5mI$>u{_Ygmg5M}3OQ5?*u>p2<NZ6Aqw?M00flIsC#qPEnUEU%s#x0MTuyGL3zhL=q~K^|z)brJDbJJOH{Wb(*Xx7i"
    b"0UbO-1xq9*w!Fd9lwK@Po7ENkHa+-RuD-7Wg;WMD9vijaTxa-ev;BoFQX9(YZ2cDUs^RA5hKY*FHfHL+PGk8KJg_)yDbU&|WhKriFnR)yiMvgbo-"
    b"B3rT{c+U{b+<gzaEBVS=9VMKmRmS{fsrl|A=rWI%4yr>xq@irl+!HcE!9tt^{4eUJK=fWIw{n=rr70I=_HP9XZPeRkfIv)thDmaD&%E*>!8e^J2}"
    b"`KL+qwa<#bYko;LytG)EvsihOf;yK8&aZ<o8?mC=OwfKQ-eF=b(FUL{0HcwU$pwe+n7k35b1#UNy^E0JgocQsv7OBeGw_3Uu>pcO(wua`-"
    b"Si@lQ;#!w;+MpwHX1iEU;_F(XH_|;k-yI<z$?JPex-p!(7e5>EU#*u~Os0UNPMPM1S~<&Zm5)_@Y4(4J9a8>-y4C2t$#LaF>{#$-"
    b"N2BA)N7VJ}Omv<K_H&z3YG-*PmDyHhh23{Wj(hz>952t1sx#)4TCY`k=e^k|o0NC9AV#kpOu3oAw|a-"
    b"UP5Hss+{1yo0+F^pAhC5Wyz>fr+f864DPF=J@bq)({b7;juMI}J*$g+>A9<drT>a|zC|y_B<w9Ez1La&7%KW{f?!Jqme>jOtn9AZO3TcC_Lv@ChV"
    b"onF`j(p|ipubK1Qp;(FOxQ0A+qf~`bWl42i_xwfQLAam9_H43Q!8Jj>cTeMr!IdD)7Yke1zg+7ydBJYnS8HpZkDI3Uz69=9a&-"
    b"@Fo2;<NSutDd=CYVxO*C`aj?X3J6-K&l^Z~y6trev$L$Tr#Ldvz<pg?T3N*0L&`AiplC`k)<{Kdxa>h$-"
    b"$xsMJx^&&X%w{Rk1`A4@PvFXvuThP5(N<GS>IQkS3J-"
    b"Z+ES4S;JWKuFqaY15xklVQ&_5$071r*AE^+tN2#^N1qFUQe>KNp0b`P8#G~>|)lsk|5^UeN=5yjG6=TT_l5OlP&vy<V<t<7a*<6~cSPlwSzY?uZY"
    b"Rh&Xwu)N!7rhVNCZ7l1j<k;jGAD+;l-"
    b"d$PxMjru%M8#v@qmmJbz`aTOvfa_3*zB@xuvBd>yS^QAz2DYIli@w(@hMJOt1NvFZL6|FSYZa|F9R2=FMNX+w}fr=dbEsz^9t?nCgEO?jH;{k&3w"
    b"7p5xBIq#u5){6RxfVqD)AYItF_$GD`vi3v`;~jgk^mA@;pK5xvMu?3L{=+{><hjCtO%O1c>sdf?TM&6w=#(htMr6$BHNNc~~po;8)IJ;KPw$n8>#"
    b"S?Vwi3naF`@D#g85Jn5ikW|tjW|G#6t_S%G>0hQR)e-XkF_7}uG)qaiOc`qz$V|@Yxcc!VbS{iVO<eT-"
    b"M?{!d&rs}bj!h}WZu!mCitsLR%6Yjx5wj#hEXcmmi2u&2^A^p5{$A;diTh}zuT0SAUul*_)G)bmlBE3z4ox*$(BB&CxT3Acl2aGFK;nWhq?R7Xj|"
    b"Vhzr>KdmuxNck*kj*#@#G0~!1}Hja7N`Mqqm-L3jJ0zBKy%(!#!#><h>DuLunx|mP?n;VCf|825d_!!BVn2z_59>HB`oSX7qsAlm><KTFE8|IhT-"
    b"p^|ZD=nVfH`FNu6?Bgt2H>f+KzG|TER9LI)AqGmzQdt<}N6NKC4GAudXs&1h+?A#$?45Ig5<M1L88|J7;cI-@MJ-V_fO|Q|pC-REt-"
    b"q3ii>s1B%c_f4F92u^suj5rXNUvdm5g~B>IRMd*pXMhS21z4JK*eTzZjT=heM92Fq7Sg0sl0j<j@jxoea6=zuWB#&1Opz>AI%_ewi8EBznjBfNw="
    b"qpz8YXss#S7lVgl<qO)wX?fzmIdFFpV>1Fz{gdz;RN?an0k6MF{@w6lCr>N0BdS*M9E4h*IxA<`F}HFEW@(CA4wBdr0?NNC^e{Uwxa!+vDoqffd^"
    b"f1dk!HOq41IqY?CIV@Y>8B%$k0<ibe4v^v;uBDHLN~9H%Qp`2#&q>+z4A3kuc4Hc4sLP}&lg>=lN;Y!EnSBn6?2{T|1SI*21tmd*W+@G?CGQC71*"
    b"_n_1G_XH9+QBC(t{cL95SO}t(1pBm2^B4PjN?(pa$56bgJc|YJ48`e^9+RgVPf?L2WP*jrumDe$7XF!u7ZJuJ8Nz_1z{TcPsXXh{)wG274O2-"
    b"#~&zdg?`NEe7zQ7XLm<XLPe9iMx}5t%iuZ`#CNcN7hy;5P>$%*<wW~PKgl9C4g3G#I*IafGqC;4P>6fV;#;={di*q@)gF<&|s^IZbu@CFwL^P$9m"
    b"@!XK`W!<9R){B&N9v(v#DsV&zpA_&%2mrWtvY3>nHrq<1h#f%I7IJjg;a??|Ba5P!I_Ti${QTD_~&G?!UBthuZxDxuDa!y#-"
    b"gn^xr^3?5!9RFDVCik27S31jart4WPV?$PpMHCLSGO3?B~YL=Bq)y-k5JXWrs1gU;0uMca&uH_|pZc`I?AiY@C797I&0+8-"
    b"Bt*!T5$DS);U98$Hg!K~8N;ap`!F+`5JmeW@>{Nv<U=m?#qOq-E#x$I#0nyRS(MYS`kX`5-YJr7*$2Z9CE&9Fi-kd}WK29oX0;9TCv+N5Y*+P-"
    b"y(hZYm@Jn~NP2w))gF->bJJ!<I*%Tb4S+<2B*Kx=ir;01kaYfv9U?V^(nN8xm*A{~&S}R}I|8kO+xl>{`(1e)i8Kzkd;b{-"
    b"+s}<IJV>HV~LQ@~?t62g(%Dl&2dc{Tb?5L`<MRnFUS80W6{_F`-"
    b"*Ff)Em|FzxAD@TkvnSOh{nDiy7SZ=8bT7QXk8)HVz*@_rn&pXkc$GyfJSy(`J5nmQuXMt&Hz_%)_-?)U%I`>vsg*D4mzx-"
    b"S)5ko^OIN6Uwey_g>iIHgAJ4q?s`DsvbFO~iJ1*h7Y@VB>F3~eY>gvmT=(S^|jpS?KU4u$mjtUC|mp|%x$EO1-"
    b"Qu1CuPph7Ks{)14qk$rA#?p#If>^!^NGq{M^<f9>1x5@=S(IUHIKmv1<Y{0<`d6GS`NKOKlKDeOozoj+ID$CO(y1^kHTFOPd7X}`ATMq~`=`c&&j"
    b"^9Kx*Y{#30AhH>n?Iy#mEE}vKs#N9oL~Nam{lB#2W{OoU$Tb>Wc8dxR@%jw|mQ9@G|t<L_!WFD*yhMcPS^`EUpWHy0xx4z8+q?0&=?5lLc+YkLR`"
    b"o83>v)7M&dYY>?{`PM)-a8sUuLCyO>1OSBy}HWRHik!U*9q??~C$YDT_Hysp-d8ph0I;iZ7X|CqTJT{yxmCiha5n7$pX5*;4@#>EUX-"
    b"5e8NMMzQ?@Kuvrml6=$ya6d*thbEcC<uSv_n@$bjUSVPl=D#fEj8cGqiC{LATD1w^_1WdRIFh6<yBOD{w>2ygUmG-&x|Wx;2XPvbd|sZ@w9f-"
    b"fVG~^Rj=mkaA)1Br=V~T^Gb%pP1@WK3V*0DG-~YE>5m-UgkEjT>s%uSj4J0@gTQ|otKdo4e<Bye;Gb{n7l}RHgMjXu(#{E#-"
    b"*Jl<_+wA{VnvOM#3OG1hZEDI<A*Yo6;AoXP0gR;tNuo?cPE1MY%&ijW;$T&`a>_vR^^fvTwQ1;1;(j&yxrli@wEE+m4*2eLreAe2_T;K@pt;l@HI"
    b"y3G#j$)Iq_XBtPg)gvJjbh&~qmf?+qpc7nX(wNN1*4=ytII7fv2ZnSY1E~Qr7J$T8jkaLrN@gJpwV03j2Th>SVI$qq}P%PW=W?174bn)R(zzgfoZ"
    b"-|>8m?rLC711t`mt;habnQuhIVJZr%>c&y7#{LDmzZ&wyjP@p;C(1Z01!xH(W8s*vuw}cJqY??`+a7C9izJJm?I!<!XsHh3Yf<xna~285xRrtU?}"
    b"<HWM>mBRyjv?F>jMTqYKS_kXO>fm9THuWb8kSz6E9G{<Gq)$@{+&cU={CHKtsU+x;=$(IvOcDwy-h2W4lA-"
    b"z=xpzck7pa}o<6dPmtcy#BfLW`BBY%EvFq%&&`@e<f;uV^r0($f_=L)eUp-"
    b"erZLE;JK%4Mav%n^5ukibx7{KEA(u{=NoTdUD5K!27GQ<i_f)Hr|nf=S^Hk-tCiIuEBcr`dH-"
    b"3j)oq&HnuaRSinDkQrFeC@L%wuOKNbWI1*%7=^1-W(;v^Lp$_Zr7Q_}U>FAu@qjuAZ3(sHxliK=m)-TB@YCO;5ElKQOQd-"
    b"h#4)<B#oE7VI{d!9Fev~X#b%kzvYZXGDNjhk-"
    b"j195bttzENp%nRLf)3<>P{PE?sypS)8<^&9AGzfiT!nTsUel*!f?*9gEc3hEn(t)=HugEwWPxvXNH@9j5wT`Q-"
    b"c(4Gf3YnUI^Ki}5iGFP|Asm5Fg{D@mN<D07VRelcmOjMqV>O>vYmIwYC;X#(-"
    b"Np*t#G2H76N`{?qe#t+QPv~XRV{czQg(*U{HtX$FV|@65ppV7M@W~x4_Qra@2eJg&9D}SO3W<&p<3#)f~YR9_6%RCCYU_K7<E?ZVXNs9@u;s6XM9"
    b"F$9HaXveMR3{$e$>&KB7;B7{5MS-"
    b"@||5tCP>|X@hk^JBSrsv<J{7d7vHgvP9<vmp)S`*Le=Srn~ehWP!yN*9fy=0Y&uoWexcneOZVTr1K})*=yyTcCXpNf{v;BwXgAbIA2^>C9SZE;)d"
    b"$-&phX(jyspNC@b1c0aFKvmPn^n+`UiO@*H_JKpq%tSuF2BQE){pM;V~JO72rou+Ngiz;kQKWuUg?Ey&gX>t8Uv(-"
    b"}zjm4<P86Z2Xtu}q1nScRA~+jI3ua^Y=0M2I{|kSCw0I%BCiZ8jY?)u$wThbWoWlu2f9wBoWUUYk5rNwo%-"
    b"L1T8HjHF5pc~*i6)GjxgP{7bx1glq8*yJd5SWsp+jNxuqhEUTDo&*4_`qH9^FbY-wGMjFgPQXqe-zTS8<=@!k0yAC`?tO>oQ#uyFTVPH*-"
    b"RHW^Mdt}$!qgPx!w!qr22QF=ZJLhvb_(smV<*+=x#YRChkVl;&h@<fVVpI<@<X@!8a%L<I!t~aI?IPOg5cJFc^$7<?nRvfFz^yIo5vgKO6jlhBvh"
    b"ZlNTuFjM)yo+JBQO-uTf>xReDx#!OCOM?n|S}w=!;tB!xFeWB$F*NMlK4dx|!1d4Z;E=H~aNY!}8d_K~pEh2$UD{(7X4{o(fUX3(X!7=ADI`Q9!V"
    b"ewr_^#I3H9ZJ2uu@`uheb`zd|l=4Fd7F@sh81{lOa?U=N{;*CP;4N~Er?0r{4{HE-Fw)&`hVp6>4VBpw<p{K9n7WzM^R2{&FZ)_z13l+>p5J>&b_"
    b"PoDR4P}GI)~eP0CW(v>NgakGI$B1*)F~QD>|elZpr1xQJkd!={vcc(J0s8B=0`C4_Mo<@bg-"
    b"$aa&`9y#3v#S?<XN;=3mn50=;f(D9@j@T`hIEbh8!y5hT{<XJtR_!>Qjl~fyEVi(2={b8IxEW07V9DVc-;29Pmk6J1a%`yX?O-"
    b"g_HaMjnKSw@Jv8oalaokmdxo9XpmEOScNt>~d+OCNH_=8dSYYKaRv#9dWVbxcb2lDn~9tS4b!0Cgir!_}*M8EuB*#Okus{Qk7bWD@#T$^E5+=HMH"
    b">`4V(Bf6gJPZM0t8MK+B^aUKdf`LP%zA5#8K!&_KOW1Fr2^-B_1TfPjR^}YRN$gP0`mu-w(_W{-"
    b"F9L<7TlYEZvOw1ckzIX2L#_OWv+(H%}ih&l4+ZL**w8zoewR(}X)l6&i1v>qD;1lCg1K`z3yVF{vwguXX1Dfs&oTxjg$<7^e&L%l?omRNoI8uy80"
    b"*V#q0nND@b{93;?8cjO&V6WuZ3k`H&3DX&`%bOcrY$_6IJaGefsTzPf2VV$-x+W@0#oJBl$;&<a$K#>jlRH)S)O6@ojax-Kmp{A%2x_ET2O|*d1-"
    b"5KkWv@`7U-`ycQ_h!-xbEzN=0u8Wh=IIq0If=n`m!14}lJ}PRZN^Xo17@TM6@9zCb}f7?&$H3f?}_ih$rvnV%DG1+(-"
    b"0ui&geJDwP5*Z&GG6#w5sZI3RN{**-"
    b"W^DZQ>SgJ&5!4u~;0XYTw)$gbocLb$cDYa2ru?@C@^>jaN+q|4@8}Pb)OKjEGR$~xWp_fibMpwy(bPy}Ifmqp2cjo5jY+DYw2hu~{pO4a^2x@}$u"
    b"Wz6O>UbE72cV=D%^w)-"
    b"wZ^=|>y8Y~xm~R?oIWjS>cZ{QA+F@CYQ2bSeg)c5zHjN6cHQ1lGx=g~XWmUp<_`VM4!onVDW8ASF#}lkH$9hecyW*Z@#4la=Q%J03SwFZJEXk59&"
    b"pGjkHfQd6=`Fe^v^r_y|ZUbWIbXBlHC;L^p_6pMgQ&TJ?Os=>4ydiHv#sC-a_o6FA;mP9owMJ$nDwKk58}mTt&Gd67zhG1!DO{`qHElX9k%2)WRK"
    b"F;SPDlCe31Zlie3Mk-"
    b"14buUTT;cp?xBPmlfN39$2ys9(bhI*8`q$tLyiL|7%w2WcHtsnxg;663JSVO$Ebs@66i#(VcWROb#_3Y%alXqI>csaA3}sdY2}Qd?}*nb@+!<Y1b"
    b"afX8TfC}v3jxTeFJCCME=Dg&!_B-X|OqIG?^xelyT<Fsr$8lcT|-8N2Q!$k6%2d(-Mo)umz7wEWZwHiGdZ~?QegsNrLE0+O-"
    b"er<)Jpt3Qzgq_=AIfqzrYlszhARi9+4s}srY&YK@$qg_xz2u!e!;z88s@>}epMLH#F|4%WEy44kG2;*SoN?hcnDHHI)l@#?^}w+^vT4RwD$cj`Xr"
    b"n{0PN{wX>Sy$*|IVIx&N1Z4`sb=@<e02b{f+uR$+sNWOHR{y)O&Q^Gs(@b(9qo-HF`287aHF?xY;bOz<)RfbTQXQrSR0Z)`1c)eiSJk?8C3MiXVK"
    b";RdcSGlj1%pe9O1_u}+naN?hdrAoZD!2Uc7H9hb5UxGoNt)eTZ`iL}C$Q{LANZFq_Yw$53t#Yj^OP;&qY;|PGB=EtsM>%H3zqc2Gwc^8w~Vzg<%T"
    b"~)+DHm$n%kt-M>z(dy?NpDVR_HLm{^e|d!v#ZfA93+k$aq!E)(bH(?tUc~yN2m4#G>3BY3_xgU2iQ~HP2i?wz|8!~CZ70l6YcYUs)@PXO-"
    b"xm>Gs!*XUpr46u(s!SH8Rb=uaWPqwC(xnayUOr)3p{&$HOv*aar4?SJa>lhtO*D0&LE>s*UE@EMKGC;jy^Qc_TW+U8^_3B;l=0EE0EZU-ulgH#u}"
    b"W;RIEb+gJMd^=WFbf?G{U0y$`a$*Oc~kE;q_(y`4N&M61z`;WUXAbP^`x5z6O3-"
    b"TRxP*Yh?NWKO|Nc^B4R^+iWh~#qvN$ISN4IIft{p)rZDrU)_CHfv>VGB&!@1koc9)$*1kGaYRs>F>pDQ0=_%LhIbiI^LzF^N2(nq?8ntSVZtYE?;"
    b"b@mCK+d~^nPJwq?D_5%2%=2j(q11^?!xwxPeti-M8=kMXOneKlv!780?XUjT6OL-"
    b"*TRrcA@YD|403TTD}NhYL`n2d?`<N=g$VZu%cWk>*3;;ngIcoli;O#Z6nuWkH=wy4lk?~#4e@K)2-N-Do@_WKa>U9^$>X(p{gfYeejgx=-"
    b"2tzC5S7+;Pn{yZjq89BdkWZ6N_-T!4|E31fFU!5mY*-sf|sBWa#_E#cKSC==|Z+_X-"
    b"o?=0ap8nFA@4Yu6O9lsNIwZ6fPv4U&i`ki!5956E1nJ;NsVma^Cy9^=Ua^LnL7k-"
    b")@5Fq#sofzcJ8`(!F@@T8G`@>%DKt{=?nC4B9uPkM^~<~H>=G~WuKWhi7G<q+d*3Lo1l&3QSe)|8%C2+5B(T7i#Ts$2|AFsn%6)l8tLf4WtM`z9{"
    b"Ypq5ShooJw0|Xi1$Swy-xmw9EJoCTJ#h-"
    b"JyknydU|ec86E7yMN4gaMi|8)|#V(~2En>~G0LD<WJb};9S15eb=3m|1u10%sWhO4iJe}ui`U(141slZgaB7He=yak{SyjPj!fOj<myQd*<oA`}3"
    b"O(UsJ1SfT3Dw`iGM^2$OuDqcgt$FXqbiz?2Ce58nq>!m6&v8JL!U^k4S*qL%Hy2c$f1djUNwEd^Zk_yoU+#WBz)AZR7?mp%Zs#{KyDvtytK@YA1O"
    b"7T#&dD}YzvRY@Siq>!<KdrMjYTdty#(;=hQ_Qfb)&`nOB85JPc-"
    b"|zY?`37_3N?DeE|gHh7*>Hqrv}?<^sQ4pw42e9LJ%^*xuuH8@Y_X0LGs^bP0v;d#K@&loJx+0hGbO>Q<0>caEr73d8o?I&`)1Nma%gGbkzq(oeEc"
    b"niZ9pzGx3@F0q>?#BM_AKJyo4@-"
    b"&_A12jkv`)BBEC!3;$LA^Pt@b`b@UiFTZ|Xg?<W*4J{c$to>axSpw*Er&&9OrTZ9Rfz;lXTjhN~(V0fMXQ%UDuq%8tCb`Za+c)z^OprgApd@ONSr"
    b"g5YI4KBLX4wJ&`@t&|h{$<$F)lD|Yn^@eF!Kx#2tO0T>pDCkP^q5TiAE`sg+9>m!b(Ia6=;@2TF6+aEr#mc~PT&8b;Sh*?8z~Zhl^ap_PrJG<m=j"
    b"Vl?UC;l&LLY0x6=%?5v&=-{B~0=<6>6VzgM1>Fqf2$+WNvCh-"
    b"~E0p7xFwe=W<Z_1c#YKFfX=oSD@&71j)G3dacXwwm4YHdoyuRAms{OB>^3j?L_&iFVmpcrPl_7fPI3?>ACz>!e0ycYY~5W@I^*6|4gX27#l8c+^+"
    b"+~{DX0hhKWik3Nd$N{?!Ytd_5v3@pV+Gm`m#c8<1{9EQ^zftI(<+E_FnRZ=%qXi3fuZ@YQ7EmzD~{r+IjnWPHirW}^05dMENgWtv{uVBFn;b$_2b"
    b"f^Vc$K}}rgMxW0Qs?lNKE1_DiakjU-"
    b"N5;xFcqW)of04H0M;U@vfnT_!?8k&yzSoRG{wxiFQts2k+%~^9PATIZpH<^)GrrKcdPOPQ1eu)6l=AgBtn%l+E3yy2|M0s^^17XvC;A?R&dw)P$s"
    b"c9`rCMq7!9Bh9O)!NLQ4@d^Je#Yu_4t9$srM0+@$IZ-6?S4h=0GwpEjO2xI?HOv<~+s~)D*HQY?Wy<QQ1J+Ok#%01w^VVS5G-k-l-"
    b"`tMthBG7`18L9zeE}z8#_uj8qF<7~Ft|f~I_ZVvw=TTMq3Jq(cdlG!g{fyZB`V0;kC+{YXuG%Z;~x5D(fa`tLra!^F*-"
    b"pz0*==pHpx%f`?omX6~!R3elvG(67hp^C$3URtLjmzD2C#&a}CT_%}6)slUDun6P+dio5iB|Lo1b(#fP#d{N%S2Z*}NGM(l>A(-"
    b"J28Hv+!O&A4AFmHfkAW(5Y;9=t`097*-!+h$M_-"
    b"{qcj*A4oj(1+&x7*7j27rRa3l&UJW7%}9u~{n=<_#(+xy^5I<}IH59Tn>n5!Bg9{yEMCWeMd5i_b?`ezLYMPH|#@Ml(P75KrCKI1Iz2y2Z20WAY0"
    b"JIQ+bMk#s|^3zuOIE~;59ivZ=^wI_taQwq1?qwEVU57vBB0be*&?p5Xq(Gk(b+NtV&`fm4#nm&mHm@M~Y)?eL?tw^698KrHh;G@=V6C)|2s0@ah|"
    b"l}$lEZ}O_^08{0y^)Q%4v`tywk|?CQaIl8I`Fs=~pI#140ENWx2BTwV&dh+`P&~s|Il)buSm2m8GGKTm3#Xz4v;cLdwC)#T*q>&HEImhs37l<BLm"
    b"h8=^z?;lz^w`L3PT&=hwBEs=cD>F25lud;>sn?{-H^zxsB4B~8ph+^oJB}Uqhl2s7P?<1yPNhXmVuFrSN(50x-"
    b"k7z+8a#{A9qdiKvPv9<Nuhd5!r5nDj&7C-+Byqjjo9BX1Lf;fc{C>Rbtl0e|&-"
    b"5g^g^1C;#ucjC^dC^qHxZEW`t*NsF&blBw=oPrynRStxa~xhlkHqi+fwO_jOn4zwTST3L|m*pQnPG#8$#R7FGaA?73eOINra@IpvlWsEj!$F3(DB"
    b"V_8&EbIR1pk9<GXqc7K@hQtq&i@Z4e;3Py%mT+cTf%nU|_ZH&phVv@3&;I3oEP!+nADmo1vs#ir&Joa(DmwD~D7e5;bi<m3O=kV^QPG3ugHN=mU9"
    b"TlkB<Hb*8Tkp_r<&h7gR?$fU7IXdSCN+8`*^0;qa)+OG5tXWHv~2X0f6>Q$H$zo3%vGurW(W(W>$4m9!PrE_w}AI<tl>l267m5VVz!DdAm(JC|3o"
    b"D@3CYnJQ|Y!xf&Q^>T$w|f<m+m5C3zT#i1lW!bp+D!OJ<nYx6k1oZz@1#C*C6bdVr9R=e;d!IM?g{I7PDYyaz8}(!C$NkgC2<oByC*dDI?Wv89&I"
    b"_b9n%A9@?F@FDQzp{zw%Paicg!24#!<EE*^YVLvh^3S*y-"
    b"N>&Fd8|fzeRvx`fVb<DJ~MtH!=(6e<Y_hZRNwd*PpULl9?IeR&>EQvGeDXh?{M;2W0_Fv<PcST$ii~7VM2)N`vTcBX1dccOWI0`pP|w!E0GOlRcb"
    b"d?wG6N77%sI$O05y|>qknbzn6(T|K3GF6`pJkuev^5IukjfdVcjtzURC~44YtDNn0deY$yDkw4-"
    b"2MfiEm?Qf>*}7;^I~SS3v}jZXo{Owk{&Gge!0DHs2a1})0ep@EjNj{8~<YZWN*FNq^*BWkX5&xPG>Qgs2(PpKCluZBX}c~h!i8c<4Vm9Q5Z^;$@d"
    b"=HjiSSiF54ZubRamB%t-H>qYM7x$5(&w*F_WDsp7XMolNs5rT!^sIU`LU4)YRVEh-LjMZ%OcaP2AG_Q(eRMrCUu8MKg3xZCo$D6$c*rZcjI|^57>"
    b"pNS+^k#cjSt7XQI&{1XeXtaHjwj`$8mhzk@^|fF*d&knhP1UKLxptAT4?&Kq^CGz!J$LsQlk};(1!S9_1Ob8Do2~K<emQxo!sElH69k6zY|1F94e"
    b"Q>7GvwJ{HSg2BrvaaiVV#eS6(Y0j}+#0C#bHVNx2&-m-50TjEhSU4UJ0=j#A{PCDL+Z6)w5z8=Q#lP-5;FJ*iv{$dEJXzKe$^-"
    b"27$X?zV%8|Ng<)GYO3sBFF@&;657a`RnHJVe^7ofbf^Ms6xJD92L`z2;*8zUMf}pKc#O54w9$g8Pj-"
    b"T7U7M|DS26!I}H<zo(tV!vK8*N2%}mZ?vRi=#o()UX%&l+w(u&G5ZJpHh)@I_}9OVl(jufTT7JqyQ03JEF}1jFM{dZ?hp-"
    b"AGzm-)+L&J5LKk9MxBwq6U#PTOenGxCEC=mpYYVs2&hi)DVi%PCE#zjyLkt1z7f3AbZ-DriCr+7=s!*=%tH*7|T&X}CbmRdW8)gaaK6xqBgqTh*z"
    b"bi`8`=qQ##7hRdqoK5gmr_%DG+2iSM)zY5?10|rcebDxj9=wJvh-I@U<LxzSa7r+`Bk!^ZMd!Zm$qhs+0p-"
    b">C|dSl30ThlR`g#XUHLP74Wh3}pksW2)CriJ$1*~nLaa{HS0AGFDpB8~#aFY)h1kTmcRn6RyXcz{m5fm&_tg6;jRLwYwe>3H)RLnEWn%LM{xe2RR"
    b"rtdUnBVPhhwOZ4J@9DA75iw0etQ)_klut3joMMiwh*({c7?umfGTWfEoV8X^i6=fG4T5qWhZxYzk{v=^mbj)U(?Y$M4NRk9}2YnSDnT|jYng{5y)"
    b"2jJikCMX$pCZqNV-"
    b"u{9BhJ)LWXvJmy~%$p<6l;F2W8nEkgDyJ9uaiMw7g{1%8WwuxL92P0B0d23qB$iZ`*@NpcXw4JPC%##AqnDIx<*pC^qDr?3BjOgH_UfJI15cr^Tv"
    b"y~6JW;x5vS{h_f7wCf(*>{MV3K0o27a;FuN(C|Ix`4|q7^7^_0fF&FxTTFooDkF0Ow6FKCbIOMVB7A+*{ghW^=ouY!!d!NMX8V)Le>rlat|11PN*"
    b"EDhe|F(iJ`};X?k=uvE1I9V}HRoD*AF<bXLDP9UxM}2=UO);1f$2S4VedbDCaNMYt;QMs0|!c4<EjL4@f06aF4!FB&^ZVD1aEmC%(IDiY?05r3Vg"
    b"mjGf;4cobov)%PDsJR>Te40L%Xh_b@4Ha9vi%ns=ZQYq)rRnz^Ai7(Rpb#W-1^(r_gUS1`y@`#!eKf~*sE0peLyN607e78$1N_>z@ew1bN5=82-"
    b"u$(3IBSWS&p&^t-"
    b"p^M!vv{}s2zxBY{{9cJuj+w4Zhjbhol3ui!12c$_@4~nkMjPBPl5O05}aG~s)YwW0icZ&_T2E8B+U==#jWZ3cOMZVx}y+Y>kp>0oyfnmhbhF$pcX"
    b"5u=?WEB75{vkA6oLZtqLuJV2m-Wq$7FzDD-WYarFVWGW=eIx5CjthC3Y{GP^WG^9;{RCvGNMWy@q6IxH)n_~kHqZ=&}aUxO!E+#Lb?%m}IDVNZfT"
    b"v(g~UejEicQp0KU+@o2VV6K998>~tUTJp)vP*+@fbRbkEFJH5$Tr1BCTa%j%l4(bc$T!+ChbT6N;Bopk)i8R0g1sNf&>w|K3qy_ThO+j8x`U=RDZ"
    b"MofkHq)W#^_Dvdxfw!1C#;M$?!)6K#7co8JcAj&IX$fFJU}|cO`c6kNvv6+s0m$6*6t%QIMfq4$v&DOAjeoBY_xHjJhTGVmexl@3z{q!}fDx@_fV"
    b"4rO(gaI)v<!L_cF-SGJQ)dOkw>>U+6@%TBJ*^InsUOft2n<1}ni8v`;YLw{+1$a8wddl#r&Kh*u%PL<d;uqs2(3c&`m_*TPWD)79_(a`;=R&1IYj"
    b"h28$`vY15_zu|sr2V^k;`~#<Q0(z1I7J__bn8MCprk+#Rs3f|+Xbo7dRXCp?ohWnTm*4_^igiB_0q$Fcj`@G!v*`*ST-"
    b"4V1VJ^EwHflo%Jx)IFmyE50(0>Loh=76HThgFC}-"
    b"L7=kk$d@t~bu27P9&e&7sX9Ii`0K#adgIiqsZSio9H2>G2x{FTz=NjBjL2%8`jKf5?y$b5dvgvszspR>5AXfZ@w3+6lzkvVgh&UxmkBH`KMVn`Lw"
    b"duGmpdA}_ZmdtzlnS16vBP@C9S+7U%%vt<&k!Ojpxaeu`f;o%hmlVxe^6WEEcW(T>@kMjzd4z?}&Yf5MyfE(>w|8;T-"
    b"1x;sONtgRErJSj<~}dXEqV$fO8{%pf}*E9!c)&a<C*u2w+O(Ef(1o$mKFi7xd7k+VitMk0sciqV*FEc7S9z*iWV#qidWM&fr2dqzgoo4Uj$)FI(`"
    b"eo<BKvD2+s;nLzpcr0l4mzAWRUlgiPU4VG0C6m@GUlj2AK}J&{rqA!PTevqZRGaKIbCd7cENnSv94C{LIUA-@NtKyW>4cGpV-"
    b"*mU7Bs+S?;!gC6w5l=Qer$AmjV4eW~oIoE^$tlbhCK1e|K-Uz2!CXwI19Xls4dT-PR~D2yA(l;LJZBm}Bku9=e4J`w%h=An5S-"
    b"L!tnY$ek0)B<2@c!HqLFbzO~jZ9`B_BkWWtwAu!toCVw0(5EPWhsO@rEqB|D5cpL!GzEg)4HG=^BqMWcfK;_1wA4|wilL|-"
    b"=lPDz*p;Ynd0jO%R50ag(f!qWq@GYayH;a>=1K0JHphv2cUgZ$ScA!GtYdEp#^@<O@sK;L-kKj(~4X%>w@2F-"
    b"g8&CmoIolI1ZAmuV((kVBC=pRqxoKBqMqFLi}JPQ5^gmns(#T)en;U4(M;iu4ePJud3g9|b!mPP!NK^Wr+-"
    b"*}?n?jMy+0s1EQf(gYqcT6T)r_n4wZ$JxSPMkt80=3#R{W$RewltaGy}~mz);PY!tD{U-"
    b"+kj|spxtcg9}(H7Z$FS}LZANqQ((}>L6`*L;a?}SyYIZ64f{n5iy366_kH&yv0HDBWf#;{!mFm_h?$XN%va3fo&5mo7^s6X7i?8wD#Z61@qCCMHs"
    b"Z4(-"
    b"eSZ{Ab#G6FM@cN5nl@NelvLdC5Ybyar{kiKg35H@wE_7HR5mei2o7dzcJz;Kz#X39^VP^Cyo3A5Xa3N<Nq+?_>1PBKzzXr9{&R3OO5y`h`(yYzk)"
    b"crUGVQ4h;K3C*C4(R<G-9Zb1sf0=q~v29H<-kEo3TgnS$^Hgg`24*(d{_j2FJ11HrnoTqy7BGs9#JNsku}-"
    b"vPl2>6QI_X8Tmr5J5;1R+%84CJcNEv~~L+VIckj!^-~UW?aFm`j&x$5YN9DG+XJts;|Xt&k|yuiWl^^`j-"
    b"ua_ZdiAA^|tV{{q4NaxP<YGw@m@W6PH>XZepXHeuuuh97d3zu*D2c>$}tKZ^}}uZ7*RP-"
    b"d(+iPcXV%<_`E*o0r!G4}U6*im_C82(pJGj{XjGwl4TT(<Ao4EAd`V|V7ZhVh?W{7d$J;Xt-"
    b"_T`BW;i&)F@``P<X#IxIGwz8WZtz>5^Ze@Ra@fTryg{7m|qeTg9&@RSqn*V$D)#5wZ&RPA#<)80MVsHL#2pjq57M8T&H8y7~W4{^E8ixPye-CAAm"
    b"4RXWEPo68IPJIWUQpbAxo{;ryA<ge6z<QKAY+R+@1juf@@n?&3<vwiW4E%|<FByC?yqJ~zaGb?J~uSnpU^u*kF-"
    b"=^PZtW|bmocP<?NYz+40;#OaRqDeAdU<f8EADesu^N00!bO7QV(tgB~0=xSn}FYGIE)TgtBbZ)erd-ppP)k<8}4_e(ZA6{h6wBi-"
    b"#*<g%?Vq_a_@7)wZ~V`-_Mv-|G-"
    b"bGZMBGZ?#NQbQPC_#gh8a4%!OPCU=PczY!K%ky{qkGJ=K`p?sNKT9jUIoz+t4Y#w>TzhxA@K>z#{<!Y+zRj$3VPQC(v#ycdJFT?4eD-u!`am-"
    b"KclbxHYGgxQ-S7`IzQE#2Cxp{^V;h;{wjTJBkFe5VOS{u!?_#C#L%P$yFJh%r$Ar_jLw$REkNU^&Wu-5~cBeN_Vx@(5cBi-8$4Y126iyGH-pB?d_"
    b"o)Bu{j79ccljN!G_rxe=`J5R68bZ=^xyJDV__aE9qkC0j|ccWdcZeUm9x@Ck9DV)=d#j_d&B9Jlty;zt=;gyYs_GorHS3}E2gs2i6g`5{Kk>YQTm"
    b"JS^515#QfCkNbzWAQlh)mz-OwL*4|-DTS?TT1htp%r8`*7-"
    b"b(h~|zHG9XPYP{)c)&D<zEPJ=n4S#p7otx8DEuMn5S8zZ`h%%Hs`y9Yi>O2@|0IfseUZ)K@Nwi#raRzW9hqy|9r<dnfcbxn++|uC+4Q5}jJ!nUUv"
    b"*wKo$72Bwskg|mUQl>Fue0-3ZpvnsBCiQsvngNgZxuQuy<Zyp>Rj%Cv0P<M;O<+oz3a2pb#pH>byz7GHd5VAsXHoLNFMxY-Q&gOz-jt3%cH5iR?L"
    b"HCVTQn;UzYa%HLumg}<_XKMH?irx=#+WN)y)vRf!%IutPdWY;b1U8Z(nSi}Ah4w%L=457T|n49vPEVXMOi~mt*=o(DrpWPVTb@9e63`6aW=L8I%j"
    b"^~6ouPJOqhpkJ#b_-i^!`Af{lw-jBP}p`u3D?Pw+{{AZmB_>FaKtmh#>gA&uaOP`1Exa((>o%cp^$2NorS^&5wBCd_{i78xO&!$6}sUu9tua8tqb"
    b"!+ldTIwe4p;%?em;4Kg!m1AnG{*!<8GCO&C7E(JXB0xNLg4qglYPHPY6F;d<nALc7`4m2P=X7<b2;EP2>}vQ<fsux+UV`$Mt7vXTZd+r#@<`GftK"
    b"^^tvS6XZRdbt@}>L}1IG7TBnvhuHGP0$X`k7JDLj02`V58&;ldWoa`9u?cCZY}#aj-"
    b"8X6^+wh>kwm@B*bsNhaWoM&e53zN#5?Dgq0%je3;NQxhyJEJp2L=Zo`S$$zNB()#Hm<n%t4I2MaR>fCebPzU7fQ#IJu5tshQC>~dBE2XqHSB%H|`"
    b"<441xy?0Q1PJb7E2F8#lJ!7l<d7%nQ;11F78h-IR*HLP1C#|Lh>?K|%PfbJ3B^aWTI5aR3IeE61-&{OI9#-"
    b"o7h!*@59>xh@$P|IXX_<IrvfO4IRLIsO_7gbblHI|F}?X!P3RjM0Oif&588>my)m*Fk&_<Uf_cb<yoe<9PhlB0RIgU#vm554r{gp%Ow#8rM_jAUw"
    b"oZrJ>J8NG$*xer^WovZ?#w?E)A(ghf#PN;;W?LTMUaD1&+#?J$0S{mWk-"
    b"!CQtx=|@ohGK4qM|N57^#=i6R+mGCT|NY}g2NrG_C;YF^q3liwA3&Iyj@J-D%ZGPjI)1A1&&k&G&-W~T5WUEP5SNZFdeG9-"
    b"$(JDXNk@+<=)39tzIYerU=zgSQNJGd&!b1j!q`64c<rTecnMGtj;C||yB6ZhAtd1(LRop5Q2G$`DJlbh`3QCqc;A<fcNM_0NW+sOu$Lgd7{V5ar&"
    b"bB2V*qA+hTs}H0jv|qe;^$_>wq&If22bYL<qM)7zkl7ggYP%O9z^uy|ZcWygdwP>;(AB5FAhz3E{U864HOx$$!?#f7Z!=*2#a?$^U0`@&^ll&_Pr"
    b"0<WH4n^~ifSPZ0hBVMiX1<NGj#+{gL56GCLZAVlZ$IKFR&a5;~^Kk536O%pZ<rNR_pl&O>@38kiE@N5?FIm(nI;BSJNS*&TP@O{@UrhUR!T}h_%L"
    b"VMR3(@>L%<(o#E2C)Ay6`Ss5&8D@cX{^)qq3O?znRL@_Lc6Jd#Jj>SQ(VN&rbN>$p!*pJFG0XBcYhD>+U+lmv7&!!=*S7&PxbTP&woGv{rvay-"
    b"_L(P|NZ>;^WXn%fBz3*v)!T"
)
