"""FANTASY LEADERS on ESPN.com: the season's best in full PPR points. Build only, off by default, 128 MB and 16:9.

A row behind Statistics opens a page of this option: the running season out of the players' own numbers, and the real seasons
1999 to 2025 out of data/nfl2k5_fantasy_years.bin (tools/fantasy_leaders/years.py, nflverse). It reads only. No save changes.
ESPN.com's rows are copied with the row added, whoever made them (the original or Team History, whose 16 bytes before the rows
come along for the player card); the one word that finds the rows then points at the copy.
"""
from __future__ import annotations

from base64 import b85decode
import hashlib
from pathlib import Path
import struct
import zlib

from . import nfl2k5_rdata_sites as sites
from . import nfl2k5_widescreen as widescreen
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_fantasy_leaders"
BUILD_CAPTION = "Fantasy Leaders on ESPN.com (experimental)"
HELP_TEXT = ("ESPN.com gets the row FANTASY LEADERS: the best quarterbacks, backs, receivers, tight ends and kickers of your MyNFL season "
             "in full PPR scoring, with the numbers behind the points, and the real NFL seasons 1999 to 2025 beside them. Your own "
             "team's players are marked. Nothing is added to your save. Needs the 128 MB memory option and widescreen.")
CODE_SIZE, STATE_SIZE, TABLE_SIZE = 36864, 4096, 0x11400
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", STATE_SIZE, 16), (OWNER, "read_only", TABLE_SIZE, 16))
YEARS = Path(__file__).resolve().parents[2] / "data/nfl2k5_fantasy_years.bin"
YEARS_SHA256 = "920f478ed46eacce762517187de6dfda769dd62b349315a41ccffdc52096b539"
ROWS_WORD, RETAIL_ROWS, ROW, AFTER = 0x525674, 0x5253C0, 0x34, 0x561910      # where ESPN.com finds its rows; behind Statistics
RECORD = b"HSX1"                                                              # Team History's, before its rows
PAGE_WORDS = (0, 0, 0, 0xEAA50C, 0, 0x02400044, 0x018D0052, 0x15)            # as Team Standings


class FantasyLeadersError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise FantasyLeadersError(message)


def _career(payload):
    """Address of the installed MyCareer's own words, 0 without it: there the marked team is MyPlayer's."""
    from .nfl2k5_my_career import OWNER as career
    return next((row["va"] for row in space.layout(payload)["allocations"] if (row["owner"], row["kind"]) == (career, "data")), 0)


def program(base, state, career=0):
    out = bytearray(zlib.decompress(b85decode(BODY)))
    for (place,) in struct.iter_unpack("<I", zlib.decompress(b85decode(PLACES))):
        at, kind = place >> 2, place & 3
        struct.pack_into("<I", out, at, struct.unpack_from("<I", out, at)[0] + (base, state, -base)[kind] & 0xFFFFFFFF)
    struct.pack_into("<I", out, LABELS["career_state"], career)
    require(len(out) <= CODE_SIZE, "Fantasy Leaders has outgrown its place")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def _word(image, va):
    return struct.unpack("<I", image.read(va, 4))[0]


def _rows(image, va):
    """(the 16 bytes before them, the rows without the last, the last)"""
    record = image.read(va - 16, 16) if va != RETAIL_ROWS else bytes(16)
    require(va == RETAIL_ROWS or record[:4] == RECORD, "ESPN.com has rows of something else")
    rows = []
    while len(rows) < 20:
        row = image.read(va + ROW * len(rows), ROW)
        if row[:4] == b"\3\0\0\0":
            require(sum(r[8:12] == struct.pack("<I", AFTER) for r in rows) == 1, "ESPN.com has no row Statistics")
            return record, rows, row
        rows.append(row)
    raise FantasyLeadersError("ESPN.com has rows without an end")


def table(image, before, code, va):
    """(the read-only block for its place, address of the rows in it); ``before`` = the rows it copies."""
    years = YEARS.read_bytes()
    require(hashlib.sha256(years).hexdigest() == YEARS_SHA256, "the table of the real fantasy seasons is not the pinned one")
    record, rows, last = _rows(image, before)
    title = 48 + len(years) + -len(years) % 4
    empty = title + 32                                                         # an event list that ends at once
    at = (empty + 4 + 15 & ~15) + 16
    at += 16 if (va + at) & 0xFFF < 16 else 0                                # the record lies on the page of the rows
    out = bytearray(struct.pack("<12I", va + title, va + empty, code + LABELS["fantasy_page"], *PAGE_WORDS, before) + years)
    out = out.ljust(title, b"\0") + "Fantasy Leaders\0".encode("utf-16le")
    out = out.ljust(at - 16, b"\0") + record
    for row in rows:
        out += row
        if row[8:12] == struct.pack("<I", AFTER):
            out += struct.pack("<3I", 0, va + title, va).ljust(ROW, b"\0")
    out += last
    require(len(out) <= TABLE_SIZE, "the table of Fantasy Leaders has outgrown its place")
    return bytes(out).ljust(TABLE_SIZE, b"\0"), va + at


def _where(payload):
    if space.status(payload) != "applied":
        return None
    rows = {row["kind"]: row for row in space.layout(payload)["allocations"] if row["owner"] == OWNER}
    if not rows:
        return None
    require({k: rows[k]["size"] for k in rows} == {"code": CODE_SIZE, "data": STATE_SIZE, "read_only": TABLE_SIZE}, "wrong place for Fantasy Leaders")
    return rows["code"]["va"], rows["data"]["va"], rows["read_only"]["va"]


def places(payload):
    """[(address, the word before us, ours)], also when the word does not hold ours; [] before the installation."""
    image, where = XbeImage(payload), _where(payload)
    before = _word(image, where[2] + 44) if where else 0
    if not before:
        return []
    return [(ROWS_WORD, struct.pack("<I", before), struct.pack("<I", table(image, before, where[0], where[2])[1]))]


def status(payload) -> str:
    """retail, applied or foreign."""
    try:
        image, where = XbeImage(payload), _where(payload)
        now, before = _word(image, ROWS_WORD), _word(image, where[2] + 44) if where else 0
        if not before:
            _rows(image, now)
            return "retail"
        block, rows = table(image, before, where[0], where[2])
        ours = now == rows and image.read(where[2], TABLE_SIZE) == block and image.read(where[0], CODE_SIZE) == program(*where[:2], _career(payload))
        return "applied" if ours else "foreign"
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def apply(payload, *, enabled=False, memory_mb=128):
    """(executable, receipt). Off = the bytes that came in, untouched."""
    if not enabled:
        return payload, {"state": "off", "changed": False}
    require(memory_mb == 128, "Fantasy Leaders needs the 128 MB build")
    state = status(payload)
    if state == "applied":
        return payload, {"state": state, "changed": False}
    require(state == "retail", "ESPN.com has other changes")
    require(space.is_scaleout(payload), "Fantasy Leaders needs the 128 MB build's space")
    require(widescreen.status(payload) == "applied", "this page is drawn for 16:9")
    if _where(payload) is None:
        payload, _ = space.extend_scaleout(payload, REQUESTS)
    code, data, va = _where(payload)
    image = XbeImage(payload)
    before = _word(image, ROWS_WORD)
    block, rows = table(image, before, code, va)
    payload, _ = space.install_code(payload, OWNER, program(code, data, _career(payload)))
    payload, _ = space.install_read_only(payload, OWNER, block)
    payload, _ = sites.apply(payload, [("ESPN.com rows", ROWS_WORD, struct.pack("<I", before), struct.pack("<I", rows))], OWNER)
    require(status(payload) == "applied", "Fantasy Leaders did not read back")
    return payload, {"state": "applied", "changed": True, "code": code, "table": va, "years_sha256": YEARS_SHA256}


# Generated by tools/fantasy_leaders/make.py
LABELS = {'fantasy_page': 24916, 'career_state': 33176}
PLACES = (
    b"c-j@$e~{E=836F-"
    b"HP5)|s5=G{6sA)Tg+_8UC@`2g3dYkw*Frs%%e6TQ6m{{}9GbP~j}$v}DX7!YX=z|OifpN)WYSs^3}(Pt3QCKsrJ%ghT1HS%tUmnlnfdO1zwh%r@A"
    b"E$2y}3(M#I@YRQ~Z}tH$;p&BjOUCWz_p4F6Fn}HX`C>-r}srh%2~%WJLD|BkIijP{hEfi2l(L`#F6~#B`3I8PPtLvm-hgJKpt#h`!c{O^iM#qJtb"
    b"g?B)<N&lQ`2^CBiqjCh4Q<Ij(%5En$0xbUN5T^R8^g((sFk6Ck(yc9BA;{Mc#dD9{uzRX%$E{|A7exA5js`;vjeeBGNf3<sTr)hy2s8YT*Vu+^e)"
    b"K53t$#%-"
    b"eYcwyk2L`W?ILi1NBBrv2eH^1{QA8_!9AH70H8*;O0h)69L50q4HGL`KD_>@*zTB)|x7gdVh_$yy4Br+p?)HfFJV#ePVmX@`qGfqR8}r$6hu$*%&"
    b"WNS--=&}Q-"
    b"|ejKQ4iZ$)1&4UKGSn=#GL!|si3Cbh(+|Xm)AH++XE3RSx@#s&ppJ$YJbH3$UN$LrL*P$@tFS5_6<GdByD|q&UzNEiYPM3K8~~TartO^LM)055=H"
    b"e;<s^fvBSwDHys&^C2Ds~6dcH<oETM00#IA2goS@}9ddZw8%@ci3$;(Mrd^h45c5sl%rHHvq_+G>;uHlvMi#-"
    b"r=gvO0}%L@!K@&~SYmH43<WHHBS*(5&unewBETUp6_jCt0(#Sq7s{Nsq(G?n$}C(e;&KXq<f^p&2UneCrPtYasmpA(aQwz8K=zlf;O_I$+C3{v@}"
    b"nd11b)KgJAi?>B=dokiLX}dkXWOkVTvirY_=w+C@_eHE?#(rz)_`P?6u0N=q&Fo^B^ol(&m#u#^kAKn^hG;wxF_F3KW#o|0tYjVg|LmE+L~P&%Zm"
    b"NmRw1W{(()CyQ*v#y|IZK9^a>y*v%QNia1TBZ%<5pI)gO<NXT+DoiX!wVES<7bjFwCsi<Y&dO+-"
    b"zYF2if{h*Hr&y7HD|gZyFofOUoPf#R^ulfrBjkw|V=Iyme>Klp}h<1}3~|pUh_ydq_vU^Nc>`U7$#XI{j~n!}zzYVHst1a^!^C-"
    b"_hT9%@FyNV*H2{eT^v^Kak?$rW7Uiv!FReM@x!9CXGswqckSPp%16H=FAi;=@^@0EnAp0F2!u-"
    b"oRwni*(sVol41?bttn=lo1((2j5sgF6uOw%CjZ3bcRj`K^HVfkkfNP8SUxGmGi+nbWVNxBUY@4oLNPB&agw%7iZZXW|Kb!UKAvL!)D)|zGksc$0_"
    b"$n`M2ZZH8KD1@DR$8?T~5Z%NRhoXMe$Q9Hjtf}qMO#w$jeTS(mKbQ%Ti2W7F|s4NHLe2=;b+vIKsHg?S~Op*gs3y#G=opSVx+dVj?qG%>Arp+x!%"
    b"V*?wh;<1D$#zO(vzwZ5_Nb15GEynD>L#x;3=)c2hF!+xFGIZR`xGiA|2d3l}A>+RzP=fF|+Ez;L6J>d|!FSuqC9XE=XOYsncjJqktRF*Kr%rDBtZ"
    b"Ytf*WU(`0(-OT{Y7M(-x>-*t(0Pk`*~>6vmZjLi5UsbTn3uPg<<5}KJM^B;JLSI1Y*8k2cZ$pDrjPe}QuM5_7iQj@;vi4or_TFR9N-"
    b"vDU$q~47+}HI%rVmn&YYvn?{$8RdqAyBeNZphN#jH2oyDwVfEqg<7N2onHv{z2{fIMv)Y&qdPPQ_o&#chJ5WTCcW!mF%vy@)8(eQ-"
    b"W4AWRlaSn6oBCYmrQ2MogP@(vu&s3;VC${S;8M5RkP^3(S8g-g?c$Rju<S9_1OqCk(l4r@#PL4c9N>r#)Cw?O)8M5RkP^A4$-"
    b";pCvfg&Z!RH#y;P8^k&Rx-"
    b"4cB}bkDMM{*ZP^CtlIA%SqWN0T#jywg5lqgf7N{u@4mi4rfp`9!_@)RgiqD<w~y|;Z&i3&B^kNciHMM{*ZP^CuZglEW8ph$@_6{^&z6Yr>tRx-"
    b"4cB}bkDMM{*ZP^Ctlc-MMb$<R)g9C->9DV@6Z&q9d`wNw8%{LebF6ev-"
    b"qMsu7N?c~T)qDrLGqLmCeij=8Pr};GZ$x@(9jd-7Xw38!Gi7IvCbTP?Mq(Y54tqtOlr$Cu1HJZ;5lRO2Alqgf-|CXX+Y5"
)
BODY = (
    b"c-p;v4Ompw*6^7>7;x~Qf?=UjVQE=1W?kuO@i%G(Hp-8HVs;b6(ady4EhPsJV;oOY_+R(Sd-az0?Y_5r^L<M|^Jf6Bfckb3y)`4KXl93o3eziy#`"
    b")G-`^<pVeV_OFzUTX>J!k){z4qQ~uf6tK>+F4$(&P0~R=iP4i#KJ9UuEXZ5-xR?cC=|ZPW())b03Ir<2Y`g0zXBPw#enNhZg-"
    b"=sMTJ)V)hjMSuGY;$8e5N@rL}_KpiJukn4-}ob*hj{C(FzPOOEDDGMPZ)hMRL$4RLsc+3}j#0xe~j)>(s-@EZ1KysCjEDJ;iKsb4o&&!O0h!-"
    b"Mf_;IuKD<U8@TMs{{uJUu6uJVIeO?O$m6CQwe9zV;&kKy<+Ns$oZAS3`(B!p>E^+}^S&iQ10(j<HUk`Tzo^2jNGGVht#tNffA%$gwO7)9$u?4is9"
    b"ULWh0yYSj`b7vRS*|_2+j^~P3Lf7knWGclfum>09bc2qQEI85xAw7PnwmvQ1uGQ&urSs!gg*X+ZG##G++GgXdHlw-"
    b"G+$_hO)N)crtZY4|<=hU_VNRpdirqq+R<Tcs#fV0+uaA;1G-"
    b"^4Py&@h;jI3nBdbu15YQ8r*j>``>0EWWu=jImFRU4s0enWK#JaVj(J>Dc7<%P?g;uZM=y^a&6L*J&bt`)JKO{b3K+5nuoRobNG=GOIN3U!F>MS5;"
    b"uD8yy{x;no_3t)b;jWnf?-"
    b"^mAQRa8;U!Jw433P3X}Cv(O|=@tDZbF)~|nV8*azemb5x?@lARgWZgE*s2Ot=1;iFAE>jxyUn5m#X(0Qv5!%Cx7<b=L)bJv&1iQ4sjZe%iJt_$9z"
    b"^J8%w`bI0c7ZdJ!Z1N9RVd=gHEqS>!1H(GAV18oyD~&45QiP{O<coH?1|DRbk7r~zfo_K|$mglW!War~iX;j_5J&mFpC|5ruAM9v;Ac(i`6O_S@_"
    b"nmx1U;<#u$;^&!SozP)~RWU?znxJdu7F;3HyA>ZAI8M^<O#(7OP8gzT{}2-"
    b"`d>KCZDxGNQ6uRRa2BA*t?=*Xal1`2<LmCT(9o*rzr2teJTIR9q6FVJuO0)E$SAJSi6hLQMWa%(TP8mS_zfmk5LcK{S=@{zx`~JoAVT!!+Jpi{!0"
    b"{jheu4elHp}WWtBGef-`-cnNc1Jf~m8yjzq5CCAN0G2vALsZ=s0;D8@l}yR5B3O#d)3vvpTmx()#m3Bxhl-fE{`L;PH2o1ZY;46Na3qYR#&6rd;g"
    b"<+Rk~G6`9%&H6M9N4cC<kA#v);jwKvZ3_aZ6X8d7@UJO~p<tzT#M)B#C>mSPQG#ZiA=bR_dt$y#$WrCxDNW^7|_k)n2d0HZZu-"
    b"=H54B!Q`#^s*^#3V+BW{5>wQ-"
    b"Y%yKH+2r5x!JFW5Hfocc6bw;Ct%D1v5BwzjF_YJA`D7d==l~N3mfql7>Si!fFCZb!7yaV5H75#t|EJr_?6HRIn!qty_(~^8OD0cEtDO*-"
    b"oQy})A<TIeTK1AWbzeU^XXmOG7uL9-"
    b"ST>%fBwemw&TG2P40}&>ZP~}ni}hfZ?+TT9Cy320IalQCt$P6nYSR}Fewh>c3Du=c;q&DCB>s4f3v&@qLL+sl96%&q=X~!@;guy795+SY@9TOs79"
    b";_T(2mc&tekKiRZnA#?sHAd}rz3;kV5jk$|1I7;zw$C~sk;H(~<iMEVLkY)kUw^?=$3<rdQ@L?hNjK)t5(S5`bYV<YrpyW;4Cp3D@__+sPby8%S>"
    b"iDxnuM+fwN8<aq={STb=TE!lK7QK+9%ue~Ay#)IMgEelZY?FMh7l$-"
    b"DFq)!@3U%FY%M4Jfny5AErlOcV)M=A%$0R73ZEh*z4^_x7!weWE!YF*6B5`Xvl$>+puTO5h;A`||#Q1hh!(^jPpFgHnxT%L)>#$al=<0($*N%{Y{"
    b"(^4@rq>SeT1+hJ*PiwI2vqDz#pVyrM0_sngm?0!)wof*Fw1$u1URh-"
    b"*m<te_ZN(vKbVBTf5CFejdA&&n^+tBB)Tv|*^9VgR%RkmSN#~sVKCkoBWFkiho$*HBE2Goo8k6o7>elS-|PYs+QM?jc-"
    b"y~)n7pQ^k2z43Zx%XYH{p~5zru*JWnZekwcWeO=qu?tccVzk?s0ww-OlbNKJsOE_zX!fq;rj4LmCqG#qRSZZN3+Kq>MJXxCgo8n$Iu|N`NUw`Yav"
    b"Zh;-zjhpY%}$ik|}eDb-A=NkQw1KljwyrXgvAYu*zeCKOyxpLOG;&Eu5D$gVGW%qa=nh!CxE9V-"
    b"eA=GdOG+cTNJ0@jx$n7`SWWWw?k>Mxf8tmQ{6Z~Wtg(I=E3)+7T?5pxn&Y_8gxO2EmE(sk8HhtdJ-4I1WgtlBcQ*+kmD`-"
    b"Q4Ox3qsX*qe;XTI*sZuME(&R;p}<%N0>?LJ%;Far2LigMTg8|J1Ofr8$4Z$vSz94y5_5e|>9;Ivrlv$URs(Y0xQ_(0Rrc-"
    b"D9B!@*5UkpzpeMh#%}8kQn87%c|+ET>t0sEy-G61w${Y6NTd8SDVq+UPsxEj)eh*!i-@5R=d2g+|&~{bdo*UZ4kl1Jb+=;F<xhwGN?9v|Kyex-"
    b"1HzAlh>JY^(3Mui%KU(LeZXiw{uyjv+<ckeEljb$y5j_e1O}IN>|y9|+hHI0Jz*PMoXh1CG26xWR9tdCEq>>;|9Z$oVTPO+L#BpQQn5xner(m7hQ"
    b"tMN5<7@Xp)>%njSvGr-<bb`uH?`2UFf>%R19#nB)?cw72}d>1W;IF%_1PD5h_-"
    b"u9<p9ZV5=LwQ#s#N4ne*6S0yd6)8If4LcuGaE}gKH+G#L0U@LF-#;fN#l)JrOp!#YX`3AVgOEN5}Ao_`Kg=OizwH1`$V6?2^C-"
    b"u5j&YMnG+AAHo>INi8uO4HlX;O6R*byEa=HSw4hx||GM4(vhItKR2LplSHtQuL1~q>*A*pC*qw%g+h$-"
    b"gQF39@=gE7g>jucZ4NUI2tt9vG*SFQG3dg)LCjnw3LWniO1>Nn!l;V!TzBVQk@rf1v>1VxXy}}KReUxxRYkvY}!Np`3p~cx}F(yezKsjrcL18(=P"
    b"uOf>KEoR5b^fVugo_&Sq#an>2;(OK?jL|tbb%#6Dc<CW1QGq|#a8bdz8xqZ{R6!(Mt!>flRZf+?P?S|`LudapT^o0p+_^UMflQMT8FzYr1FO~)_f"
    b"TwT$m!%jF#W}r=rk?7v|l}x}eg#(MzJ&Y8Aaic<QW|1T)US@h*58%7XBl0~Kb@L~u4r5T(HizwM$aQ)pU*gZLZGyQZVyuDjO9odFq^S=uoX3^TAV"
    b"q=HD%bsE_pc6OH+BdL+@ijPwt;Dqi0(uA$3x`}(6pkQSQaN;Xw#e7}Z-"
    b"3DpS|A=s~6(VcwFR(})@A?~u%z?$i`>tyUCAqM&Zk0))Y>74E#yDT4pC-Ca{D`_JUsgp`F@<KJ=t7M42ZVzNxz@2oEQn-vMT<$IE{hhUI<WTFt^k"
    b"hfc7yW?4pdy$kQ;$D9!-"
    b"OM38rBi6r1=%AyXJ)|G%kC$<GVj!&bf%NX4ne<<izx>MeF&e*G#$w<1=tZ0j|(zo<m%Cbr}J`o42D@?|+dQkTM)%|x5`Ama1sd|R;>zSJn#xCvtm"
    b"H3X6u(jF?(`x;@-8{B#YvUVVdZwD6m^|%DU$`!h`jsc76dl{wtQNnI~!u04I#;)^fLqr*Kv$@gxOl-ZY69GWMWOVWt>wP;K5NhisLNDWQlF_%L10"
    b"ptch6GQNwR&f>ma`d^Cg~ZYs&opw53pIphx9JZsjI~?lvR?FOh94kSo=iS#cbNc6;O>)^AIYlc|Ia2$O-J7=sH4F#crK(W8BM0I*rG-"
    b";|PrcLA}pJGK^jV_U*V79H94^D6gv_I0j{Tma^QceBpK@i1InM5Wo@lOSR*FRy+5XYbX6u?X=r#&$+!eSh|7Q3BOc(!p~~=>$$?nyBB{G_tM&UOT"
    b"^V{0LJ!5p7r8Z1R{s#6{Ujbr+W_A#8Qb-dQ=|xC$RfEIq@bi{F8ju5HOr3f-"
    b"z<vE%dChM~I#B{!ZjyN0i@y*@MIqBU#4nvmsyN{5olhNdtQu7?THEES<Tk;2>MYCqq+UuqYE;oiEd#;>&`~<U9B^0{5b5ij7wsv5F(+ww-Lm_b8s"
    b"mHmY`1Ml2W~Vn$4XSld1UmKN%hR@?ktvCu@GP05#ML05{KPc+O!IZfLaNzs{`_hV-"
    b"1ae(Utt>5d*?uG_o=Ny*?&Dc2k@(*f7`cWL+#hhm+mJy7+mMopIU|Q@`%c}{POZo=`0$}+MfI}*{1v{_W-(sjW7_~OpTSIXxjnXue9!7Z#VU1}-"
    b"y|}dFecJS++^%^j(hDQ4-U!sSd^_f#lD_vl-"
    b"0vcNt~qSWwgM$kfcvhX2#)PnMCj!j%8z4)oBT1Q;wfd4cVA(4+XcYcsLFOgXNAAps9#9^i=+Ml9ZsMn#-"
    b"4^Zpl1N+t?4%;Ij^^GJSu#o3hyLM6XzY32)3hvDsh2SiN=2VM|5w0n(RTh7ZJoNfBY>f`%&JA3aD(w@uNkAtOMI{#2VF*1QbU*$w+1U;7qL2IMe&"
    b"0i4oFg*s_`_S0G1oG2@swBhvdK2sPANyctod213+4cTwd|QfbazK=cb#^o-mt#4%$=ACQ;n7XbJK0Lmrb;&@_dJYYi3Arta_G9fQ^kkRNfyiFE-"
    b"q;CiHhcKQq?O3rAhgsdz)1zSTsR6af4n?WzXuYsRN^jN!#{4`-tsL<!F(I`Fe1R+F@hfPAWbeE8?zn3-(e;*?0pa1-"
    b"r0m#&b{A}M737B!I>t)CMV1(-2K&-=zU*)0CK`brqeIA?<b}YM)hI=i2jZd*)$l$KM3Yay71uY|4L-vj%8de(#S0oeD%lPrsOyGz5lKO-aC414)G"
    b"D6^9?TalZNRILLk=IG;r-R9h+ndW=JIK^qD5vEcT&X;6jA`{GkgeXR`LPF++g_>T(jo5Ehnt<v!vF5y8H>0_(Q-B(Vq3W3%i-"
    b"?tRmaojD#>s8798UG|1Ix4=WN)kwUH3-=S$L65=@K??a+YaCyXR*tOB>+qVo%xNZBha<gVucaGC@#lMBL(&R2VvOgDMo2!co$-"
    b"!o+wa${a!(8Q9<qA~MFBam2yV!bnwGbXhlrR~G%k6s;Qq@lQ;Vlib81}ZO^niG?tHnOcN46R8hvM+Snt?S08Yt16lmS&K2m6-"
    b"R66vQjQEDk@3BcV@8XKP}zeE~(j9+VRflXj@K(}+L<3m0WKhNAO3Fu1f69k>KC`|z7dKbW|D>mK_y-TdKkK9$<`xOU~q1Af=d4qQ?raXt;AG&W(A"
    b"^L##?T1J45%}ppI#7gX(AvfE<)CaJ<Kq8lXjXa44H}v{$#smUr2><bVRW^;5?)lVd5G(35o)x;&9K)7+rmZf+;_Tqtuy3PFe@8#^KIdq=e|=UJg?"
    b"=tdfmxdp*EpN9He5)HhXA=9B~3RzA7r&y>}HV^v!lqvYxbu7Ku?)lKhv8g!e70$W3*nI*!+I<`xB*=|BPH+2h^%yEL70g`YgAL&kW)x`~P@Yqqzh"
    b"7KvGNd;Q<1`cLM_#oZ{Rs@amF_Rlq{{@zS?L7UKlvOZHDPF^|OFl{hVQJLyYjlZQXe}V@Vhg}g`dsr&R83jg<XEDA?BghFtci74yeAQE0cU}{aWo"
    b"76hPq;fv(=>Y%@joKmi;mn}p=VU}%2`Ru%1BASwc=HDDLV|56WBixRz#=ce&?cmMd;36Ik=`xFI7Y>1K?(dfwCJn1?R<>DIW#!xneC}c|<%}(;n%"
    b"(ael>=$@m^+<&%OZlCM0LShMWWOnEtgkuS*HxH(t!9zsRtl+0Ip7JBZ{kn=RLlb?F@RGUy^467Ax#5m3X**4+4*_7(ffa&tv#|8Z`HU*t5uqRuh@"
    b"_k?#pd$(-m$9I|tDmnX)7&C-BtRh;heA)}N|T}3H-wX7T^!q_T`k^-BP5O*XiFmRNx>2Onj+!XoPCAcaRNBTC)V>-"
    b"gWR*VNie@tdikmuTHu%ws7{3o-Gd$HY=fTj>(M<9<(3ofJiU9Wwn&(7IRQ-^vFVC$-"
    b"MXdV>^9^mWLx51D_da+gN1t}78_>!Dh#N=<S*+p)=2gnp^cT{QnpEqa^YJ5)c2~L8$&o`q#fwlDDCiQQGN+ucAA?dQ>17bBGl?jd-"
    b"g!C<NJCc9iG#loo*3*)y@x5r!PH%6=pLTN{XH8+@|fI55Lk>u#r`1tH`D$FMdTbj|3)(PFntkT{}Hra*cHX+p-"
    b"BQIk3_SBHxQaITHszHskg@@toOnb$7iX64Dync;ab9T$0c|#PNe-"
    b"h(ch`<HVMs!l(pD{wVY4;anbhxO4S5rRyldJD!wM_0a6#uA_QPhFj$&K!)wP{`(}|VN_J)-"
    b"+oQ2bEw!UwCROz%`m0(>(13LD5c+X+yrh{0&P!Cq?VzrEY=DaH6LijtrH<(2gRnfuV^xArCmp-"
    b";U?<(UqCl>9OJu~p*X~BljOv)xb?LX_a3p;cVg!#%n}YxBq8FOfJpDJ`Oe@opfggqu3?S@;j#t>`k2pfiCQCH!)W0kf<sfy26PI>n6LY`V#)a{4("
    b"L}~5Ym?#%ly?oviZHExHV9;H9qJ<Zu#Nt8T1mmuB&ir<<aU8<zNb(D>T%D=uTj6pL%jJaNLoUfUCtS|L`T2PGi2Rj+A07CDj=e?+f1q%9Oon{UCO"
    b"xK;e;ZNKp-VK(PCuGHy*E50Te3njAr6$)R-"
    b"qhZRrw4Ei+zIED?i4xa&C!7a^a&k$~_RW&zQtMWW*Ba&IoDiIyyRB!qyY?z@UMR#w4(r+j`Q{;PCZ7`X}1?Xv9)4vLg^LU!FcWkhp{Czufxe&;0W"
    b"C4m0xO@UY<kT;jYhCTq*kaJxlzsQajfAmb=fLdrD0`Dw^;V==MT%VM54iqrgO69?0sV<I0$27T_2l&o{(5R;67M<$OiHzi?;jPf^q(e}i#1@~h+r"
    b"0R9+(+;%);5@FVpLi{euTZDz<rf+vU$MQg;{(7)4ZHmcLSS<)_g`O4VZ*J@&ECtln`Slzf2QPs5*(RI8lL{D?k72eBFs*1t;9$v=Kci}M8l`!MAY"
    b"DPX}`awJqDQPU@Al+Q_Nu@CeaI{Pp^tg2n4agpvt)rwCu1x)!I*4AhBH2>J;>jqr(TA$%sa0xla2&;{p<6az6GW<+~E;#Gb<YCuHP4XGKgP>9>zM"
    b"D<7X-Sv^Y;!8rvQjlReR2uai&YtXR1`1}m>Oz*lUl$2@V;REJ-64N{IBcVG-~c{91nFOhgrUnDas=%5-"
    b"gIt(N&ci1$a;!{0mBAbODU!s}g{lqWP+D^A+{gsZsD~QCGfHBymNFTE0vGXfILBx0Tk7ArAULrXT!l!5L~wRu>*ySnOR6Y-gocu#?m=pCNut-!f-"
    b"Cp2<4vNoMtw<x%HqAf28v11qOpWqV-)sQBdRP(>$`jE*6&_)}wi-+>4uGlAq-KdFbCzrh3%w4N$bd{({hn9piN2?=%191CExntU~O!ho_5cUH9^H"
    b"_~_9mm6gdV(%-fPl`kC@#V(&tg$|8yf1gG&u|NSbyu)gcB6Nc2MrXee~s0LH4*8{9c{ncJ8CqN1FM?+(QFF<p-$7<{upTiQqYlEtLK8c3urF1Q3-"
    b"8Y(Q?E-NZpkR+Ca4ijDB9-!7!r%BE<tEA{28AEqYaCp;w~~*7xh=b!d|}!*dsI$-o{$VJjGC4L(D{8Wl+lMNSJhHTEH|-"
    b"D}hEmC}1lIWG59TbQNQKiFr84L}+hWWB|UE6{wMuRK%%kWxk~|K5#dpszNFJ@P&0X_;FD#RS@t!rO=W3=^TEpoD>m>4@?fA_+~CKg?&Cz@m!dG{}"
    b"u>=ppcWEp1*))43Y3JoBELBJ>V&yp6eq(EhYF_@3~rcX@cKaMQrMo`T^87kCmwWe2R2Skz}YjYMw&E0?eQ7<(#qmRo@Atx~p^f3JyO_d01T4dM^-"
    b";&Y%$xD@*;XNfn=_Z{Q7G`0*nlNCpk*Kz{6IY<8OKbc_fHQDbJdU<=a&>O}^=!nEhI68j_8yZydWqV<P;POXZ@boM|MT+3mPFnReS}=W2z=#I%v<"
    b"C|%M>xI=RkC7ZXozxXTA><)t}IPc_ZjYa6ySgCfIX<>Qt|J8yDfqJa7oYK4k9237~}ZH5|*0sXcT!b^wBW#;n+yM0e`g|4RsF+#A2*$N|lY|zKaq"
    b"GEZ}ng;-5^<uEsS_3@bTe!61-"
    b"I;)GtU9q6K|#?kICTkTNL{?|bcC8|IE_xC6#RnKqnxD<X%ZCn#PDm`MV(LNK}j7w&&ru`lAWnhIEG?p*)cR57{Tuxp~6!SWnfR;8TSB`3<zSip^2"
    b"M$!~Q}w^e&sLy6j#SVe)}VhL&_QKO)VW%Q%x=QTN=Hs<^lN>MLWilpHw*E~bse-L1Z-"
    b"_sr4>^2Co8_<cI|<mX^Bnz)LKxcH|=^Kl0tW=BX&bX(weV0v&VTO)IMnEG>A_Mg~7rY@#v4xsnImyIT*>bb@3{&vTGb@k<D586)2YcRs^d{!4ov+"
    b"%^p10Qd{#)Xld<Ta}znJK<a0s{XU^>t<ascBHV2~T<uvB4@x>;xiJ<L&%~zXp>BPtWQ3*~H=-"
    b"S}QT(d9=~)wK>jgr$j`aib_hZ{;j}#8*!le!99&j}}1}1^^fCq}cuEwns;Dk}#18|*tgq;&iC_Owe!p?Y#?Ho&w?p2O2>nhy(B)+nu(S!$%oX6pz"
    b"X@+4!`{qVGF(5ZU1B*O^++~{bk75BP>ThTTB%ZOGFs`MzBhEPq9adbZeW<)0Pj?)XC(&som3+oz;l?1x$7T<+U!-"
    b"WHIdrYZ=(y84`4ebWw_?!F2O>CbqG1gDs^lblRSpMClW|mz&`<H<pSV#Tk1um4xRDl{`AWl)88f)Vy5()+8EIg3+(IPUCa@h>=u-"
    b"U`M6bN3m%QgcY!3LKi1pQp4_P^ouY43S2uF3|RsX&6Kfo~A=D#M~j9xj?tcX2;VF|+!JylQ!Ilg^H>>T3-"
    b"3uQ$sbtve|nT#gV3SLTzq8PuOMnUXAZJHHy@tB)u?90X1O_t8CD~p;<(uP%?UxFk9L-13~*K~JX#q4#Mo!DSEfetW|0r~Hc)-8pn%d;v3x-"
    b"!DiX!f|SgXWaKvCp4m&v93vpMf1pgY*=lqr0F1?dtKx=q}5Y?H%MId$A+vBKu88K#ObIA#<6kr>MVQ2XJN4nYih&<qkk|OdddoKORBrUNh6iq>xp"
    b"4^b+Kgq#W*N`Vqbpz$&mc4990<olg$L>-y%zU5yJy=!g}wz0!n(v}~^PW%uJ@3#z|4*yh7NL-Cs6!3oq<MyGfUi_roIHlHKAzGo(es-"
    b"#HzgScYcv9p=1XPt6+NFefQ7Ox0f%z8aGM_q%x#_eb&=_dC=MZQwNrDDyIW4;AZTF*Vixvg5rJ%+h6Wi7d!qnw}OO5)uA3xVy?1P6*6Uzw?$X_e0"
    b"cq4V>8Lc+&jqd^%<G^|MW$zB7FA}44w$<6I-"
    b"(_!_fdvqKrKw6g7@4U|}JUIorK}Wop(FFSBNU`%|w>48P=pZ{bKhIuV9J2tYegT+L{=CxOuXP;v+SA((%kX@sOR<VyWXj_JdSg+&W-"
    b"K>1SL}YrHh*qcui!~25|g#tZQ<|CEfStLa$UXR7w<rRJ><U<LJqtcdVd(K-cCOb7LR#J*-i3(SX#OL-"
    b"+|#tHTlRb(mI}#QX|FB_p91=WU~AQzPG%d>oY8csbZQQzCi$0c_u+2Rf-"
    b"8F&wdXO_fZrnkt;(%EL%%BM#%k0R5^vU+ue756V{^nI_PUA(b6Gi%aWyo7Nxma1FKTXkQbdXNrD~L8Z1*uU`x?a0!l_SpiN?Et49F!<jc_eJXpT+"
    b"k2h%;5jG8^^5qd|@jNXFxM24!UBYpH;*^n`V{naZ;Hx}_$+Zu{&Olx*8tq0JlKeJcqgeHQ3)CUVWssMfKb4_^wI2?e)d-%<*FIXhJRq-"
    b"U(&?^lzO0=4KU*=Ga%RVED~7ET(c7QL<gRY=Kv=p#2ucDj7d$XzlnQPQYi=yPc)a$2Qu>Wvr{mfiZ}z<tnUy0R&6L0BVXxwkpo2*xevvPBipS+EK"
    b"a!a`FL}E>9^D#OsymAYg80dw-"
    b"2I2koIR4t*j%mvl+U?Z?1TDE#5ACl|0QW|T#bJyp7jNGSs+b`9|e)6XmTdq23?HM$wYOQ@pusoY6KoDY!<zgzmJ-"
    b"#0>VF2Jqf_`_s=P&^RQGQkC4e7J^i>DW!NV1E8-"
    b"&DU5a6@G)?Aaknum5q(jI`((iBrg)c|CQ?CncKRQN=H_Xk|kuQTD&?Id`9wTHMw}Yy70*~@(w&x3et$Z4~A>0hD{sT0N+`S`~akn}ic|P<*T95TX"
    b"XS|B6o`3s$X4rLvj?qH55tx~Oy%ar<@vbJ+>nEd@5NE&Z5N>4c>-"
    b"8MB=xB^kO)3Nb)(S`iujyBO<3A@K?Z)F9ZL}5J{|;i=wG1YHp{JZqEnngcsh}}|{H(Xg$RvkRGr|`}^_C8F`AMNT>s=UoJ(4yizO0>8c&{LXwbTl"
    b"#Jzr@QZj9t#uf_a=PO~S`$Cv#XCF#b!1)xajNs*F%zlzLj(Q-"
    b"Pm;B+ouCSqn3D|?;F^yb>!>$Q5vGO<CvvkR7q=_$VQ9hAmU$z96S9TA20h9s@VS8i#-"
    b"1>AWZkCe%L<)&}YziK%lS!4<A4<~k1QwvFm`!U|cS7tY9j!7A($DADFbEg@#LbqX<NATzpEgk%HkSUf91;$k1O)O~TU2$kY)8RA0BI|^b&N$xXhZ"
    b"&YiE-"
    b"98v8!R1y#cLEwE)6Pwy&C)Gs)9m)v~7^NIZp(E#2?y#`H4050Wcp~D=xP`gS9Pf^67t)&}nZ!h9_B?c^9fi@^7zWuK#JwxEnLX>ul9UVd5G(ExL{"
    b"T`VdH&ueZOYR_y}TQMDo??`p?WG_PC_C|_T+(?Ooj8adSP1x<#FIaM74h0oSbDeYBwj$3iw54()4Km(h^CfQG|+Am5eaW2m*E$#O~Lx;IYd@pqv*"
    b"9k2WpwzC#@GLFqm<4(K>r0`X$+;9Q#1j?;9R?<vX>E=1c3lAihKbpi94kwES(V8@5-"
    b"qDSHKsGMdzo&E|4WeRY8?a1XX+MdP(s^CJXz_J*5SgGQ&>ljF{KM)p7vMqM1Ql`DP>&h>Jqct5|1q#>bCz%*)-"
    b"<p6v=W))17#9+4=S(^wOsdtO84i#``JL>smp9>)SqLCbxm{*ghify9$=C<#Z&h6~`yQcfdq^RT+1ygpNS+?=>v{9fO2^Y=NQb98bgAP_;uE3Mq&}"
    b"NgKxoV;_vp@R34KsKW@8EY6|j0d?|ae8((Lg9gJa-uA7u++;cHpNttMkips+;#iA}o)m|5<0#L|*$q-"
    b"gn?IEm)W}08Y5Dbf^onK3)fF$I#1gunUE9*$NqpGxsk(VKbX}DSWFj+;KG6$Cise!=7)xjT!&q;n0vKc6a@cY&CD!okK0*W;URdkB{3cIg1Mk|w4"
    b"uWqB>M`4c%DTZZ$QEX9&ZRTpj4ur~&0POoESJBD2M1>hqi&(?^BxCF#{aA>92SvV|0`gdo-"
    b"py0{SgoqdJ|ohINuY%5{Z&u{(B&8A4ru|M1EX!100q8wEdvJCq}lRch+)g*9TC+ZPk1*QjGq9*6_!ugcn@eg;q+<moer#c{QE|iNK-MTrh1?4VRj"
    b">5KRN_6q4y5p8yX?6aG;RkHjm>BOcKRHTs2~%^FVQ{~nA>y`#l^y~bnME}H?9_=EiU72;c+EhKk}rW^e&7ZQi>fz}-niG~mHX=)z}-"
    b"8gDMBa3?vv&<fmK#n>anPI3q>a54uQD*})4Cgt%G%MzofMHe73y1N-"
    b"L|3_bKc)028p_VsG$5+qf;{JIT8N=Ikg_|(ZaIndY9*#_R7cK0dyL|XT1LWpsJ2oL>?Q837!9xsUpYks+*b2t2&^5=DRXmThP*b+rp>o$a{2V8MH"
    b"#KS-m-A)Ef6WA4N9Q~ZW(LBY?^$VHkY5?9|$kS90h6GF^G4~0+yZHjw(gsa4T4r_5mV2<<?F`IcmtjI}Jw-"
    b"dvV-F!l+7omV!)%dFIQufEFC^4)A5`b+~5`=%f(-^_7@B6paWr499w9&E+r>*DW^b<+Z)FeC6aSC@7EKOWTb@F0G?oENTY|PPge-Vn&C1nj&1(3p"
    b"aEi&cvRT`m$!nXf*d<r?pyg31-"
    b"LKsLhszHr=PlN9EDjR#>;W**}S|d@~W6FRdZ0CO7SWv4lL)=h$a%OuX^2vOILdy8{ud{GF%Z7YuQ|<7@xB(j#D1#!4R-"
    b"!&*!1bPSeCI@}ZP5PJEQq2+`%MX1yF)|B4tfJPlB%cF55?IHMztXt2!K0?<*v$+LUZFYw}+10#Z16Hz+<}0t19;N<F+DkWxD*tmL_L1dHpuEH`yQ"
    b"w_g(3xb@Ja_8ru$w9V{m|D2d&GvUh|c8ljab3|{ZRwW#y;|QH2(qHm&{}e{|9zjxU5ffTyhNJ-#fL;By?lHE3gYmDX?VF4bzO7xksItsU-QYAQ3@"
    b"++|MXz_TY%4LWLfFWrXuUC_&kENq(7H@{croHk1>-^77FUIO<5pcjeKzirUv`h*_p1@9aeACixG@2kkH5+x<#V5)KW27SftJ_a{RT2VV({-"
    b"2ql2CSU=OZ+B64hmNn@j|{t!uUvPGcw`fKV7fuQ*aGa+j4DTm_yzyb4LJ*|WXMou<1tcWF7cJ5$7les6sy5T1#xn?K>d$u66@_xzP4&7b`v_3LH&"
    b"rp?)G~Az%o7JnK3?)xNq#FRX_u3>M19tZhwPjZ!$^%@}<G1nhCuzkVh+u_I}tLSdys%vo=;Iz4`#XUUrmkpuuh!TE3Z>FJvcD<N;c6f50eT{u{K9"
    b"9+4LS?(MiMZ2;SOliA~Hc0@uu^6GE<97vjae;Eygs{Z5*WogHUv{sCAETEF2=ffUTbJ4JwmTpa3q&r=!(fD{X|6x;<&tOMuruM<;P7v(x;g4^J9k"
    b";xm@hfA*t!wC|>neab<EA(jCPs7spnamb`RF=SZMl@v9y`pnqf?|3!XtlkgD&65Ps7tU)%e~uvX{`;whNVPp?l<tJLSJY;VvwpZH9LZ0W|I7G_-R"
    b"NEyZXAmL@Re>bm{EgxzcC<#OeE^b?A%V!Azqzlqev<$so3_;l;nOHhpJue_XS=P)W%;%_pyNL0XAMx8y4Ta0@ZT{&6|zq{UEdl2d^g=lrscTuqCV"
    b"FpTUH|B{Em=tznoZGahE+(-8jf0X&Qh5UMp?f~|ryTP{DiPiDsE3GK+KO?JASHqnDPN)H1dmZTh!LIR-"
    b"`P8X9DKhr6)Td5Q0Or@#tPkG_WRlPo^Um=Jr6}fU+DTNp{3y%FTKg+_m2_y&Iu>b8?gqby}-"
    b"E(_w#y71xgm_QQYFa4`D^oQO2ktTFQMp)~GMo*>jNP4S7AjYrd&*#2EJWslGxR*kZ0NKu`Y|;ild(oC^1sE#LwWALy$;TtH@{AI-"
    b"MN*Kh*o6OZ8wCT}P^`AA+fWiJ-UrWQQMm__gNiV4!WhTLX5kd!c7-"
    b"*7bNeN*+msU}~Iw?;hyBe%Bu8hyjjj`uZs$zy`=jsu=?I;ZC~MB*LAIq~{)?d;`VQjPrF7j)7T^mioe8dr;>KyLXapcjo5f7mQnU%>+kv>xa{sAw"
    b"spi#yNa6^?m~NEvVVljQflArqQ-P3*J{%Imtq7*Bqvoj7v1|0Ch1(GkY%&XFr3#2-"
    b"NI$_4z1M;%)vOPSB|2J<n9)L!X9{AJTQJsj^E;3WOpQo#!kga<qvKooW-"
    b">kfplI7OOs;2Zw+C&I|oy#~~fLjr>WgAuaPwqh%1Zr62jEA{frcH~*MHjpvp6|$n>NkCArX0rlPUf9xrB|=&1LZJhus<z{55$V7vUp4}oT13bONp"
    b"y0}{cZ?)(w&peq9Yyjrdvi7wEDB?OP>Vk4kIoWtbGXmK#6X|yANN&z=S!I`SdHG`2E*6xSCm|{^nS{J|5qB1w5KyTu`@QQmzm-`H~-pm>WQuxOI-"
    b"gFlhp{p^0a)3EMY)1wU(I&uvZQs!h<D2If*h{{+2$laJzwiqgwK=lnz>1n&xiA=XpefTzodeoPbq#X3S^{98#L&6{IVWfh%S`kck9=cNu&AwY|y@"
    b"!>7vNLRBxO6Ymm5nd#$(#AP-?rD0w%=}e7orS?+NPDr;B4SB{rgKqetb2XMwy!vL`%|J{;UIDkhq4rh<(MIll1ZJN#>Oe-Mu`n$j*E2nNTOf9DmD"
    b"g~!~}i7mm%2b<symu6TY!$m3RyBq{^Apj$SxO-E#1(e>juvuk>}m&PxPsZkA7@dv++fz}R#$SK*7$uh}Z4b|w!AQc5`V28=1hxBhK-"
    b"Y!Xj7@_odoSNXAQWzw(Nb7uD{5->|wvp2IVC%7kYe3fau(4HXN2wMr-(0A_i@x3tiJBx(GM8|-ldQAd1O=#Ep{Y6SzN-sJH-Iguv#=>NG#-"
    b"+rD<&OzHuQ={25>{*HJ4P0piqXFudRkHP&CPh-e0d(IHtwv!dd(?+eUTU`)M=4k2i)0P5^I;6VCs7D61uGQcj95-"
    b"{mds0jmWQk4VyzdkV&9^<9+bop-St#so2d5jfuQ=<QT)XO-uTkj9gq7@G8fp$eRGq>|AtfIS#e2HQ-BT(CbmNORVFCC6FQ940S~Jd5^1OATBGw!F"
    b"hb;$M}9K)!a<2P<tT2-jdZhp%%8u<G#l2A}lxGvAcaZAe6^{6(GC(>q{usR;gl*aRgu1rH4gEx)e>-"
    b"A$*C&WRU73Rz6=uC4=1WYHybx2cRmXv@G>kNXbLKM5%<}Fd>s=JtQd)W^$Z-{UUxJ;C9@g-"
    b"mZwIqaxJ_@L+Dm2pDm0zyPw3+YpVqplwiYS+hM<wGCNs$JBypx^keT-#V#;-Z<&3{wS6H?_MOqKe!lAqQEp-"
    b"<(`uu3Ud9AssO72VE<{@CAS5ds+QTFX(jOEC+S7i2dBs_-"
    b"8U=95{tfKB1(ssQ0TnqfR&FK?v8nojX)Jx>}A4}DlGaU1AMXv_(X2TiJcpebcr+}_Gf~xg$JwsJas|UNB!|T86on^JV*#43j-2l-"
    b"Iyk!Tf=WdtrcA?3N%-"
    b"JZNY8s+P#<h1ZzHP&tVJ*a~sDNcLxCFw&SN**e11K?Q&DHr2m^2$Sf}bh()BU#JE#q7<bJTK4q@kH~)w=B~sBE<QHh}9pUn27(}}iL@GT>${o}A@"
    b"O>^Shol99V5PD|0r5GGN<spe-"
    b"$I>Hwp>P8iS_qkSFzqdP^lD9lVUReH6V844(w4LPa13c(15#7ea#~6UBfh=$mF1RuDS@)i_VxBncn<TUC;nb9yB5$dwY^3$9@&qX~r)IOz|9Kdjh"
    b"5PS;5w4jT}8n0S-x$<x5z;ilM4VmK$&&<fXG|^5rFfvE8T%&?eB&;n?Y}D{lRr0nJ8ExQPC>{LLz7+<lR*D)MFH(LCPGwhuRx-3&z2K-"
    b"g6OBY7N~h@I@w>TBLQdpwJY=Qal%WiHPuUST^1Z3!bBe<Biyo$|oTfzdB3R(VUFdl9FF1pFC!SdcuMf&i1*0l}o?&GKi#;#Y&kBl_z9Ap0)Si%kD"
    b"-ZX-t5l}-"
    b"LTRGo|u5Nd_#A#~}=z0fEBcytew9AgKz8HoJdIn+8ZYHk!Rt`&Nc#54T%8u{{9c!Q2vU8Ks9ekm0=r;vg<g4DyruhDs4&JL5Z_fVjL`U>7)IiR7k"
    b"Oofy~^%a%=Ym~T%xxMP2I51UlTplizI6(zmN;e<n|7b>~wwTVv9axQT%cz&d(NROxpM-"
    b"}VWIxJEld@9JPHAy*wQ_BvdO{Y@V0j4#+h>bS0|symDMppzk;7v-"
    b"{6Q36Lm9qsTd7yC1;@tAuMncR;@4K$)kYN36cr+jd<Kerq3UHW)a$)3nS!^u@C=L>Yyr~o-"
    b"(cSqP|^N@(2fosVCrXOu=jn+UNkf0SC8X)woLhtC()Bz20f9o%gOyo+OimpHWTUPxW4TJK*;jzccEKUYxYRdXmN>p@~Cc-"
    b"r+@QPlg$5Wbq_4i_FFyBlyEMnf;;g=#PV~vMr?y-Z)AM3sBuu&RrkB$?5GKokdsEP9Ms>-"
    b"Am4euPxVE8`7ywB8^8^~+8)>2_j0uFyh*4dW<xYNFMC4m5x1T3sVl0GqTen>*AOT(@ltr{jf~V8DULg(r}d>b5)u;34qi%$0nG$GVB6Fx>if0NGJ"
    b"&r<;>GNy4c1Z8aBR+bainlFgs*IdjWMDcGF*-P)*8ODam+D1+z=fzri#P!eA3ft(#$0Hq>YkwtXOi|)y(b#NtV-zwaoD<X+=w?SW|id-)8cz-"
    b"_gr4Z;gD1&^9vB%e&kJ-dQ6@3T<mei_9OkbP6R+2J{hav3w8XE^GsGPI4L7!v0nwJBDv4_<mxnD-"
    b"4p3LHyxKuJE<wwB$d!sVQko61oRDnq1fI<DDhn<4yTGEniuhjvys+Vz*-"
    b"mUs*N)leqm!C6_d7*549pbixgb;|r;vO;gZ{Uo%=|6l(SD57S3$T49+4-"
    b"jVLApqp(Rqg_qEFDb=!wb%^&H1BiJAbR6#+DCSEl{LCcPTM2Fyj}s?r{(lRoIB%lzgE0~Uj5l!SFPfy8S)#)=`6;>c*Y{rDwjagrp>`4dy%u$%Q;"
    b"&c*m2dd{dfW$EY0>|3!6Wow|k44!*$WDck8$tic-"
    b"f{>0S7y@}ZqP9jU57CtyTr&v`IV_RU<xaVs7~QbA4|=A>iJFuYv?IbUK<KIVjilC>BN|Bb=#OyGA|CW;we>Cv6c$7A9v*MCxqF5wuzk*|8=F1+$r"
    b"Z|O9!iRCMuSejU~+@NH1`oD!NacU$?>-^W_@E*nh$3J0@e~=9G4smL%_#9dz_dElb2dJ1eUPN3*h-"
    b"D4xg_aKc7rWl4*PNH|a@k3U?n0iFta=!@dm#Fxo{d}N$<j1Q+0dX-"
    b"9)vI1rW(Njl9D2=io+|91F9A;S%NBlJVb%^!{H&VGzv#z=%AXUg*|Q<D%j<8%I)}aliT#R6qfjzJu=nbPFG&Y!~D6~BThBBJo|qGG_!|D6}S<Lv-"
    b"B{^wP_%z^ZBh1o5nc?fDW=Yf#bK<YMO2OuqI*cL@wW9!rV!iTXRtx)+A1iYX2`S(y*-"
    b"qNKZVsF#FOcG+bG8OmfJJYGEVj)VRw+dg;CP39ubYIt}}-"
    b"y@t0%*5Y~e8qv}wr_&oqx!%%&A5&ZCF~Y=B#WY<AzDr(59|N)+kSr&FtMSlpBz?}y03CLxaiK6J^_HeMI*KPb+RV)xVndu?jw~;z<11Ulf>v{j<Y"
    b">}-"
    b"E;<?{M{D8_%kP#TmT{uyI~`v+!7ODo2p2+6^_HI$E^AUwT@JhIZ_+rL#4CVGob!6zb$v*j{f?)^GpBlhl?U218#3zhPhA{y3Ja59k{uFu7T>XK@q"
    b"mZ|Vu27cH`iRymaa|Ebb=(^0fY=Y##c6k9h;;PXGINb=BsAwg^N8xZRjM;u<OF*AH{+W;i!I+X7jK{JPiY*&Nqq$ZSMRq;Q|!43N<0P<n3lKfTe;"
    b"1U;~c~TNwqifIn>2ic!Cp3R?L}s~%$TFo;=i#Q`4+o)CZIA|R{eI4xx#(Hz}YdQl0*CAq<94|Cqo2xqt?{}nv#TWKt#Yog&otu_hm!h2v@9NEv`4"
    b"^y$g$Q{C!S0fLAzR7vF=#}Omm^!<8<xq$YJhTK^DjuSd)x{9?<3tZWgp1QY5TYZiS1iKmwzO@lx3m)1T3RK1Ee*VzCzT^7y5A;#EI93Iw2zds+xV"
    b"(su*7)2N}K3)48)s_wOao-MZ)8peIn3D{6R7TWbA(fHb}6v>Pt&niTmHgw`!85Lvmb#Re;9~s*<#0I^9-"
    b"0NhG^&0*6i2OBSyfdYkY2uorkT=TI9cx0&XaT_2zr^Zwd^H@BBZi#I@x+W=Klg`?@h_fFwvxT96Ai+3vVv|ULnh+SI<6GVB!s1M1lISLVRSO2Vv2"
    b"QPlZ4&=xIkRyJuch=)&s`vIV(KS*S^-18A-tUpgTZCQ%??Qa-_-"
    b"fFsh?5aiP)6HN+cf6J+4yo<%G%M2IE4UC0da!;KMtri29hMRn&eqMxVBEi_JbL^G<U0<)`P<9H2>^z*adv4u*Ew5f*<lg1zE~+x2mx2e2qBA-"
    b"KuFS63d=MsW-KKIlEF%2cZvvcJS-rM5qqYyASEOAIX?1=K}s+IHUoFYmo6CM*XLYDt7%vKc17KaU*AMaPf_;a3chEcglo)dn>-"
    b"O5##}5ngZVl%q;EjlGA=(FZs0DjuWZwfiT5Q?p%#OME*T~FNQ2m(UpaY(XuWw*h1yR2D)Ijdm_4LccFSBB~28%N3Ogxkm#@ah%SV)84pc-"
    b"4GrS0OHm0rh`(2NyIs|E+GD1&7kguswGF8HVy15^=J;G5iqE0=kzV=|PcOUnHKCWT@1rNW(YGU)AgF9qI^DO4$7VUwG2>H}y@-OYI?)-"
    b">A3a2Pp9|}$?&=-W@R;!4bi#!BX3rTnrV@!4-DL29%<>ZHd^@nns$y`ZQ)|>#uoZ=H&649z1~A%m-ce4v5M~cv2;-`geN<hUu=ib{-"
    b"xRNF8tZFVD)se657QGS2)!Y^Yqr9MrR>E42FI0<%4jIx3()cdbm2WF(SXytd<<#ZKI*oYy!_Nt=VADn&f3^<h-"
    b"|COS@Nmc;0+vt;!<V>YU0PxsLCv?^7&!1HH69UvrmaIm@@WeU@MN6FO$*LL5<Vh2OCG%b(~KU7QA^R$FqhR7L7fCj(1(g1Fwv@?7|35ar@h-"
    b"E$Cna+~iKxBsTHFA%L@jdgeYT6S0Rt|F_8(Zs8Hn#Jc5U<j)~myzNDhN}J`uK%8elCHSre@^-$6N`i8j-GPrNK7cUt_lMCHWYhXwL|N=SyOu-"
    b"L*qJ<w`ksk>KYd8Od)q!m!I=Ckej{lw_GABRi|7n*1&Q%m;UF#{Bk!V%RCMHD8jffFtvSymp5mvTkyk;p#fwR8d69Y)xiRSGdhnOrT;iEN7gz3U0"
    b"T<U$`Ms<7o<Speg(f@*#gmh3h8%Mk3F3c27OtwkEdXLIoVv}yHADXP5UEYafL8tl*7J~0524-"
    b"|#ZsZ4z6+`SpX1ol&RBEgPg#vmXf7l1l38w$cIw2FrI*vkaBm+}Y3H8-"
    b"nR8MDQ$3npkx61un?5CG>}M<%fBs@0Uj!MFfGsM@(NZ+7S4sbmooiA4;A(=z`;@@`qYLdGG`%#in%!wh8kYe@sx3U1Pa^;Z=4uA>HF(OmoGj{jBo"
    b"^4(XB@)rWqEg#prCs85sR8kk{g>%;w!TTftEna;oNTg^`AMjH;Z9$^{X=`SjSg$TO}GQtf(!n3PkAtJ6=p>tIgcvHM~vNbra}hX8*(5#UV?GHtQK"
    b"}#vDM}*tEBSI0GO|P|11%l89i!k%{i5`otYsw2uEwpB>&&LBf~>*=?AV$NE}2{HZ#zqE~dKA?e+SBPp@L&f^#l681@VaP~IowOcO5{*;PB-hBvtB"
    b"55Qh`>;D{#VrjmNEwk~*0~F+(1sQ>)E47Gt1z`c#awuAsUlyMim&XWn>PY&{9It8co%0bVkb!#G|nB<Y&!PtL6w*UW_Ulq!EMRKQ9!d9-"
    b"bVEcFC_Db4d}BIa_xR~@WO5!2Q(DdZ-"
    b"0rU9jk(xOG3)*Kp@?4)NR<#&kJdKunj(>?PfH+7ny`S;^nuv#^J4(y;viiucVZ1NM7ktR1s96d3CoVPB=*0vi%Opjgdt61lqJf4fw$w^_X98zK-"
    b"9QB2R>SKJ`9{CUrD!W;5wiM0=Bh8w;b}40-M`WcS!0Jnk(!Cebd4vtpkh9HjBuA7r(C1`l1Xqy=(;-"
    b"4{@|O`uX|CHsEJb^Ac)K^zEo2)7$BvG!t@q=Uu8VSz2>10dKeTKw!oqe)g}Z*DK!KILmF&rV<;QxU0q=;ba&?Tz~AuojPuy$kxZn8}u%Nh&V|KR~"
    b"25^x+zM6K(YVg|vyj88+-$!&t4dnpy!QF)4wvPiQ|6bcl^#-gS`OS*9iK9aT-MG>L{aOWjD=E%1Iraa9MHXEMq!&haax0jUu9akYu+E%RjWr~}yK"
    b"1Q%)x{pwo+_0^s|<e}5lJK0Bcl7e^C=C2OiQDc*7)8ypPw~PRLLo&Mw&d@4*QLxAzRVw2BI87>1L!_-"
    b"VS#)pR+yZsI$*h*xskyF7l)rvQGaV2kS+G|xs#E10e<)33Ec3jQ3`zPNB473}eE~sS)EKVmqzQkAVeGoW8dE+Y5#-"
    b"i8>Fg0;ZokO|zK~#WI0A%QEZo$rSinA0>!#x}net7L0L59f!J4Xxzv*KHmoR%7W&g8^bV8dZFhiN_QY-"
    b"6&*R=(HY2R<H4D9;?eL>qkoi%K*TO{`+de5)3Y4TSL5V}K#H47Jeg<8Gqq+@ho?qL^ub4dWNIwtw`08;;hHmyPnfq6$iQ9p;!AGmiP1CB{;--"
    b"+2IHQ5>rXD8uos*poPkqNsaG?Y0(J|(&M&%MOZ`@dThU=>5PZ82#AKGy`Q*RUoiFby1Sg7JMajWz>cqq;|{*Rv~<tuy)yNG1$`aPRG<#Tvawy*k_"
    b"z&adx8V<sApwx9^YuS6hEwzr|pgM!gbs<Jybob;q5&^F94eG&=sz$GToJz^oVcoWUzLqN${Rymy3YMd~cOh@|zsz_J$W#?fV=N%P)+uD`4e@x1#Y"
    b"K8r@#*<iM&h0e{S&iG&MU{JUyrWLs4*dQn>J%5h3mvub@(ZwC6z>7j+f4GT{p=br+o9|Oi~ou+A@Y-"
    b"uKleFR!aMHhE5BX@<py~ql;_PZmJ3mVkq7O^eZ02+b&I0lx!@=<yF)6)Z;FT+oszyr@FYC_9@%}a@5#vC$*y4wqo^@*y@{4f(ki_$ioRA-"
    b"B#b)14%uCjxWuEp@K-#W+RMeE_xul7Fm)`--Z$x--mFKRJz@OorIh&XmbJ80R+t;bGh(-"
    b"#+YXazRZ4s20t2j^XFz`@`iYsH?T&H{q=SoOgg;I;xme>c@m1;TdJ{9`*T(sW_tun4)$9{0QNjFhDSh27(X?)wUzQ4Fw|-"
    b"rbm{26<YNrVGS?v~lwXpen;I4!CR;;8$=LnalV)`%mip|m?$e}{pk9^q)R%~=cps(X^odB_qWq|>fim}2rx*d6)U1)@k3nen=h{6LW)qBE1*@44*"
    b"+i$QFiITIzKpj1wgQtZ%sq|EP3!PYn8VTW81EWCh>PSjS5v0VDfi4Y4jbOVwS;O!D+O#YTej}C-"
    b"btfBaA?D`iy1GPCcoR?B$NBGtvVqG@@@SxMV(oHWihls)@XMpY$RG5yNa*CZzC)>>>(A%+7hZ~4Zi0C+x>J?+=pO=rtYQ2*lp&;t{Mvx)XSv}$d`"
    b"PsI+_S<Ho0f&St<W&06YJ~-S@{-"
    b"q+C=Ipztt0FX`3SSg2nSCN~V%F&Yr$6Ym%R<t~iBna{W&LF$X&)2KahhfUobPMjxa`7kSd93cUBH?CH?qcg6;e=ZJd#ho$U}>YbB$OsagYw1Gj$9"
    b"8J8Cf)dk!nA(3u7Y~A0q7tT=xOotELMVD^Ssa(~%JeDe@SFPlvcke;5V0<P{uPKkKYzvZOI|4CUMebrRMEmE&o5s1Y9Y6L;esU(EnLDaf8iyEowG"
    b"l`Y(b%YIk&8Efn)LW%i@+7KEM2>B~W*M+_<>H`3vpbi!aSzSo8|FaEZ;atZ;tZvclzs%T^RZh3DtL!p$#y0V2x*YvJO;7wp^%FD<bzT;eDMaJ67@"
    b";qxmB0oQy0utR5-+7|-;rPRf^7oJ}>pDQk0yp$`dpl_IPrZoJ@3SQSos|fGzv-r}q#oSBW0tnA>%K@%0#c@-(nOp|<6gM3L$E9=6a>-"
    b"m8rKeJADum42>MZ9T;mq*F4<$^4(hSamAD!lALCEU|$q`)tntk<B05+9-"
    b"hU%qpIq*9j(ugM$ey2lT9AKUT|5>1a*h|*KOl}&%JO%xl4ltOD=~RHu=CUB31-"
    b"NEHsRd%0RK{|$02*;8!|$_H3tPr^#zC;qn6bVUMx9K3i6b~{1A8!&>ZZ{M(;=RzVz*E#mFi|djhQrxbb`(yEQmi%h0CJSXQ7oWz>D}ZgKg%~SmOW"
    b"}_BV~Fi?yr}dzgEadOV%-XVPdHm8^h=QF0bQTOfuQkuFaI%uE_t96d7$e-8B^m2kxcTaJUavWZH-IY8~yer0SP0xe~!Sg|+%GdOFo^#JYTf_=re5"
    b"INN2WNMqub24D$xL3I6xn<mZ;@GFCRu)l&^>sSIrx4Zp@FC5xcDl+xaS)P;L;J(@(T`I(1zUbLIL}!$=h){sS|7;ctmL5}?=iZj5I@XRXE&Kf*_W"
    b"S6qs@ZyWTHr%%G>>6W&yr*O83n>@?s8gJL3^Xk5n342GN&s&NPTwi3_vg$+#y4%4QL~m3rPkX9mQv#hHXHg+`r8{b%tM;@lMK0n!BfIhE!xz!S5G"
    b"D*d@+I?*kQ)@2|sQ(cYy^B8rq`teO4uH;|9mHZ31l7EKFO0i5;Uc~`L84cN}vQ--WQkjL;IHU8=%QIE^6j)1HL|v?L`^sgKhw)0ETw)kANgB;0sb"
    b"LAW+Q%oiuhXa09OSHA;+3f?=LV$7RDeT1PFE!n_9&C)Y9>)8tDiJry-8E$UpmR0Wa52X4;-"
    b"yn4qC=hB1bT}ngKLmTxe0{F6Q72B8IW59Kn916Vy*7>e!&v{(1h-"
    b"r2t#)7M1&_QV((6K0@$;br;7?fE}a%>|oCA5Rd*0;!%QNltk)a`_HN~8ArQPfCKvG6Z7MO|CtHrPkHEB8ufqAJ-6c-"
    b"4}FRIZ}{|f=%2!65p5>)gLqbzf-{4qkM%3fg1LP5w$Wx%ANn8yG<fK?+$k{53|RT;Du+Ewe8ZqP!uu@A>Nu4<*jh!1XH*(;ggf&WOW59-"
    b"PGwW*`QP(V|NW37e0{4Sv)_)x<Y*pAY_>bF9^8&C?icwilQ@L?mt2A?=pia+`v^y6nWQB=rDDd_k35)8>thP-sae!=-"
    b"Y=}vDKy@6YQ?IKnn@2f+Z@s2DRnPQSG6Se%!b;Wx;EKP@Dx3n{*y{=p(J4NX|&I<XBO>oDXOlPt;(D<b@k`M^BIx>=_>AYRVJhZZ*!y>Cacfss&r"
    b"yAg1>pxYkWRU^kKcSs+ts=1$<5+Nti;vtY@=`N*w7(Q~!k|$fR}|1sP2cD@uch;5QNCxb7ePMQI+$<DhS8sw7VP*`Dyz{UadjIaP<?xKNGJG%$i6"
    b"6sb21(CR|M!iy>@xR3z@UY-wTD+DKmNxw=^9=!h^W!N22O4Q&;dX9f+v@+tZ80Cuh4Q{<AK|4n`QGZ>}-"
    b"ye<#rl1bm>tXnM6yiUq@r@AI7P0tth{ve$oe;lIjeh{~$JF>=A)cbfD<M7;;`s02{SD%a)%bCUuTtYp{o-"
    b"Fhe4QHq8sfiI<KII3k81on#P_K2AJsViD}Eu+-$QDghj@b;zXRf4H9i93my4KHG793?)wmhr0~bK#zNvHOBQ3d|$@nQ7pd@~iH3^UE;-"
    b"vzP^FTZ)3GJ7)If^nr?HC<TU$ttLlJ|t7Oc{GzX+Bn`l&!Wa%GAY5<0CVbVIQ_B!(S8?rD(L$lr==jP3Tpo+}EfmAK$B-"
    b"5QhfgA6uX(ccouczI!7_Iq*`N@++I7+@I4P#D8hoeac@71}U4jI2F62P-$EBi1L?tamw9u+Lb$>s#Y%U7@_><nmdB{3Y-"
    b"rsPZh>1gDVx~&P8u3mzUkI?43IxSpNBe(aQGMqm{9LYEwop-k>}`Sy7%I(;kHX^go6wo25ZP{7T;Y%F&cpm2pQE<-"
    b"Qlol}jtIKZAqgdEc)n%XU>#$X{Ebd_UW){Oy?$%5%xrm1iEQRTjJztIT+LXmC7%XP`gA3Qk#2zy;G8XKpW7mW)$Q=L}Z3lZwK><WiKs-mM&6AFT|"
    b"mRg^nk+@MStt0=KUniTutHsz_8oJyDb9;NoByOh_?Bq;Mgyia*938v)1<9+S!$WeB$PE{U$SW)8R8<mu#&z14x{uCVlsM(4#d|Go5p8J3NH)Win{"
    b"A$#9$`|j9RsQ{zd;g!e_y7CP-tvf&;=C(3u9j{0D9)V7zI4H3it~}!zVv}ziu1*SU^;tCi!v_D*;oGDEXDa~g7UBMkA0&>8EWl=f3#(_66>52Oy^"
    b"E+QOtMu!<TSeaSmJ2m!AB9;*5*#OTSsDIA=@@rtg9Jk#YU%pB|?;SI6|FcTH2A1^4%*-"
    b"yg3y=iV7ikDS$_3{2=(|D{J1=aYTq_pWPE20h(ZK6WgOXQ=aE@<mHQuHu|v4wfea{Js6)TWZP_=hA2T(yMY5XWF=6Ix(?D88M;{{`HnLCBr$Y558"
    b"oE;+#4*n9ge%tC*d4^p(GwrZ_GA;I}vwXLd^8c&cDLwtoFdYEqo{yb?@LE^ATlex|Sd0sS?NL4TI(2w?%!7{WrYX)v7*&()z9einWgdW6dNhyG5}"
    b"6k7DN@I~k-D*r5$g#)^C!EjV}r{-"
    b"RG*6MOJRl4=J1<e1wu2Qo?*ZQ+y(OsqT%eSs+&fhx6eQ>Kqv;0;Sg^{=JqVVvoTq;Yy^~TT2hC%*$HALRJq6EUdw?0$ey=CW~ytPMp{?-"
    b"l(fwItBcXC)}yfu}JfG36k3<fMKzqL`3d+prf-i^vA<z;S;@|&N9*OaML{<bof`?C`Mv+$qFc?HY&DjStQE5j*ZIuJ1Zo8IBddy2Og!zSf-"
    b"!GLKj!w|@OS+P-`MM>%%q{RI!H1`gn@{>1*^!{*jxPqbK=F1!gd-u!S_8XEirrXpj-"
    b"WaZw+%)yR4doaxKM+2+DFy4~>2@iBuugYOIi_90y{o&a{8?w_Fkm_mF#U;c356uhTS_2&q<xF(#p&J(;_6>7hU<gJcpw~COud-LYfQZu;zIg@Bjj"
    b"anQK+f+Q0U7XhU+)4X)t_#^BlLc`<iBL_c;#3Zk?$YLyzudu2XO7O*OpCJ$dhTC1KdVDQ}E^Lir$xQ+`*(DKke8R!ox)C}od_E5;`dC_5o<(##P`"
    b"*%O?yY5}J_JoJdNY8j`LKQL37moQKnoAk6&mS9v;<_uP*q$DX>>6|kD;jzlL$2sMFsB1EQpyWIpsXQEWMA<SoUWt!gtQaR8`j_(Ofv7#oqeDDTeE"
    b";2dPyE*j)00I-m!Am#;$HlBq*KWl;GD_i3+Cpf;AhEq4gBVD^b6O7#r_&J-W2@0F~B^r{`nZxxt^RH{srPmBDI%vFi#Tm8}Ed88-#@9mj(-"
    b"ubKI+zrN=X#jB>?2iPv*Dt~~jTQHLk}_MHckRvsETndx$#<lnxN_ayq9p{J>wb8Z@b`4~bP=gdsQFOE;xT$DCp$P&n(27P@Zl}l=b_&&&gA&u#Rd"
    b"$5nmc#aM~NsV8p##f<u(+rQxaa?f<(-WUZc!<A|f^X!xr2I6_Ge3=V$)tnuv?k*vEa(fAuS+FEigQB9g|Mv-"
    b"v}w{cKl&tO@_*Pqh4E<t#t3EQDV%dG)W09X#?(Lm`vXsKTsV~NN&T-"
    b"ACt#d5h?fCeFN8lpXoAoUVG87j1Kx><AL8$(Je0t3C(RtUW;_cQ)p$At69g@ke+$^Fpho;O(4oNy2~B13#~>_(_#eUiSqdi9x?*Te4e$1gS3>v<!"
    b"VmcA^MxE23*j*c=@8~(Sj2JT;W;0I4Z>0g{|@^23V5!8&<62!3t3nOu#1;++%3@2%OU+HgtrkM!XXIF5H3Nu4k6qIdOn1mE571dSANCeIb}RMjF("
    b"wDUuOZY{h~dPU}N6|PKPIc)1w%k_@Rk%c;Xj?x7ZkO+c^9uKlD1v<RZB}YW^X3HmUJ*@a#l<(AS|5CO|l_<n}e91>CLu@_vany-"
    b"*(V64)aUhC&zt;XVitLwF3r6A-"
    b"3Am<}Na!W;<mAuNVqhwv(dbr3c{sDSV`gq;xn2;oBrpFlVO;Ru8i5Kcol1ECFq48af)VtB|<gzpBqhYZHC5UntTgcuB=p%q4;Rv6d7g>&yJTFwA8"
    b"GjKX?tY#pD`yo64!NiRROLjh#ysJ#sY~!AUkgRFoQZ+r?Fby!5Mq>mlIxbw#X`y-"
    b"uXA0#ajNHI5E+m}O4B#en+9x?}GP1q)2~L;9=~6gd8mCL<^r@U-7#DIU7YcpSVADWSt-"
    b"h!tt`z1Sy&|Q|F8sjBo(VsBHmzlLApRjgaT8g*6UME~gw+DiNXXY%S^k|6*Q)V*Ag)v64?|oJar+VmZ|DafV*S_nAA`K75hjP_&xCmB92U=C%2xT"
    b"jr7T}RuP@&K`AgM&O}~6?3X40jZz=z}-G7Dif6|}-n|A*vb^mYrhJWQtnLJsc$`X_tC|fvgv~|_aqKeV@7xljZ(vyj&"
)
