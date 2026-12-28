"""Controller Assign (who plays for which team) in the look of the new menus. Build only, off by default, 128 MB and 16:9.

Three definitions of the original have one drawing: the pause menu's row "Choose Side" and the two pages before a game. All three
change together. The game keeps the pads' ways, uniforms, VIPs, Maximum Passing and every step to the next page; only the
drawing is ours. The team ratings are the ones this disc prints on Team Select. In a game the page asks for no picture that is
not in memory already. Source: tools/controller_assign (with tools/menu_look, the menus' shared pieces). No save changes.
"""
from __future__ import annotations

from base64 import b85decode
import struct
import zlib

from . import nfl2k5_rdata_sites as sites
from . import nfl2k5_team_ratings as team_ratings
from . import nfl2k5_widescreen as widescreen
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_controller_assign"
BUILD_CAPTION = "Controller Assign in the scorebar's look (experimental)"
HELP_TEXT = ("The page where every controller takes its side fills the whole picture, before a game and from the pause menu: both teams with "
             "helmet, uniform and ratings, all four controllers between them, each with its VIP. Every button that does something stands below, "
             "Maximum Passing too, which the original never named. Needs the 128 MB memory option and widescreen.")
CODE_SIZE, STATE_SIZE = 24576, 512
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", STATE_SIZE, 16))
PLAIN_PAGE, BELOW, OLD_DRAWING = 0xF3DA0, 0x6C080, 0x27AFE0     # page handler, "draw the page below", the page's own drawing
# {definition: (the word behind message 7, the word behind message 8)}; both lists of actions belong to that page alone
PAGES = {0x51BB70: (0x51BA14, 0x51BA5C), 0x51BDD8: (0x51BC7C, 0x51BCC4), 0x51B908: (0x51B7AC, 0x51B7F4)}


class ControllerAssignError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise ControllerAssignError(message)


def program(base, state, ratings):
    """The program's bytes for its place; ``ratings`` = addresses of offense, defense and overall as this disc prints them."""
    out = bytearray(zlib.decompress(b85decode(BODY)))
    for (place,) in struct.iter_unpack("<I", zlib.decompress(b85decode(PLACES))):
        at, kind = place >> 2, place & 3
        struct.pack_into("<I", out, at, struct.unpack_from("<I", out, at)[0] + (base, state, -base)[kind] & 0xFFFFFFFF)
    struct.pack_into("<3I", out, LABELS["rating_calls"], *ratings)
    require(len(out) <= CODE_SIZE, "Controller Assign has outgrown its place")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def _where(payload):
    if space.status(payload) != "applied":
        return None
    rows = {row["kind"]: row for row in space.layout(payload)["allocations"] if row["owner"] == OWNER}
    if not rows:
        return None
    require({k: rows[k]["size"] for k in rows} == {"code": CODE_SIZE, "data": STATE_SIZE}, "wrong place for Controller Assign")
    return rows["code"]["va"], rows["data"]["va"]


def hooks(base):
    """[(name, address, the game's bytes, ours)]"""
    word = lambda v: struct.pack("<I", v)
    ours = {name: word(base + LABELS[name]) for name in ("assign_page", "nothing")}
    return [row for page, (below, drawing) in PAGES.items() for row in (
        ("page", page + 8, word(PLAIN_PAGE), ours["assign_page"]),
        ("page below", below, word(BELOW), ours["nothing"]),
        ("old drawing", drawing, word(OLD_DRAWING), ours["nothing"]))]


def _ratings(payload):
    """Where offense, defense and overall come from on this disc: the modern ratings' own three, else the game's."""
    return team_ratings.entrypoints(payload) if team_ratings.allocations(payload) else (0xC4830, 0xC4860, 0xC48A0)


def status(payload) -> str:
    """retail, applied or foreign."""
    try:
        where = _where(payload)
        found = sites.status(payload, hooks(where[0] if where else 0))
        if found != "applied":
            return found
        if not where or XbeImage(payload).read(where[0], CODE_SIZE) != program(*where, _ratings(payload)):
            return "foreign"
        return "applied"
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def apply(payload, *, enabled=False, memory_mb=128):
    """(executable, receipt). Off = the bytes that came in, untouched. 64 MB and 4:3 builds keep the game's own page."""
    if not enabled:
        return payload, {"state": "off", "changed": False}
    require(memory_mb == 128, "Controller Assign needs the 128 MB build")
    state = status(payload)
    if state == "applied":
        return payload, {"state": state, "changed": False}
    require(state == "retail", "Controller Assign has other changes")
    require(space.is_scaleout(payload), "Controller Assign needs the 128 MB build's space")
    require(widescreen.status(payload) == "applied", "this page is drawn for 16:9; a 4:3 build keeps the game's own")
    ratings = _ratings(payload)
    if _where(payload) is None:
        payload, _ = space.extend_scaleout(payload, REQUESTS)
    base, data = _where(payload)
    payload, _ = space.install_code(payload, OWNER, program(base, data, ratings))
    payload, _ = sites.apply(payload, hooks(base), OWNER)
    require(status(payload) == "applied", "Controller Assign did not read back")
    return payload, {"state": "applied", "changed": True, "code": base, "places": len(hooks(base))}


# Generated by tools/controller_assign/make.py
LABELS = {'assign_page': 13584, 'nothing': 16796, 'rating_calls': 16800}
PLACES = (
    b"c-j@yd2CEk6vy%33#F1`(md3b)IOwmkxClz$3&WFshChzdut1VjD1PbP)TFUpeP0-X{;qJ{e##BMbR>`B>or-X=Q}S!(cEi-~RDQ-hKC;d(S!dy-"
    b"|jghqX9@7K}-"
    b"dlG{lma1qJvrBQf><%!Z0{6voq(l~7DD9!IA*%;kfI+HAwo6<|P?IL9$)=hGypr@3NlwLgdmUg8|l`#8ASt!7I#9{W8mZA&~5$ng?0LeL!SS*EOk"
    b"mQDqq9IZ!O-dRn1rZoV%y9O#7`Gb1e7fWtNp53_&5~wiOIOe|PU<pVvL-N|$R2KKCTb9$B;`(KKlrCe4T!_a<2`ENno7-"
    b"h1?5YNP%%wvMACGrKT1%GCdA>GLC&a0=1gK{vj*jeBV&$Kg{*nxw19dSO6iMvhdR7kLVf79j3ZIBTneLpCH-ARUtz9cZ#dUU_i$l@bQ{J-"
    b"X($SD3`P+#D8*GY!`#f7Ft<p>NGzsKIJS}l61PcF1WKgsrM%xEMG!~EPH6>7;X^G3?;;o2i0sB5^7oSWUhW35eNxVT#_%Jzj5xRtum@_9bdWvp8`"
    b"dG#U^U8-UCw!^L=4tp=HW-"
    b"i5y=A|a*xsn)FFx#A3cV7j9L&u;&CbMgtXW%ZN*_!W8_J4J;ir;n)tKCo+H2W^tY0;VO*e26ygA)$gSq=OWf0CT;VQ}dQI{o3g-"
    b">Jag^NT%v<CTAm`hxL*pHCyGvhcso@^~$9?{(2i!Moxa!E|q4XK<N7M($V|s!Jvg+v#!f-"
    b"Ya4<DRQ_!r=LN*+*<81#S6U84dCA!!OCugUWb=e_0qJJ!GF8KFkjH*w!c`@sK#>o7kuMh@nq3Z75Yg9t`{rv5K{rwF6YX8l*{M+mFG@omHUPET<?"
    b"%3eSC&k#cTPipwZ7!@(*;rUGof9Szq?j+70NNc997Uo+0V^26_D1a9*4MUj-"
    b"!P~}A4f5L>DuR_@Xc4N>fN)nsHq^~f5Me0AkOLN6D1ZlE_z^%5Hq_lvDlE8BfMR%2g#f~^;po9yxZs8d#qgsFL4={6tc3*^3gCekegqI~9naypkY"
    b"|KpLvs!N2Yn!G`2"
)
BODY = (
    b"c-"
    b"rlJeSB2a(eT;LF4=^IyFk#O0iz}gJ`u8t)>x2`>;fvGOF}{t2uLL{EQkoZfJJoU&04O@RzAe9N+0+st!=fnACQ22Y=9DiJT?N=y#zu))SGUEAQ(c"
    b"xoOfo<-"
    b"A$<WkN5rkp7*at&%NhkX3os{m@_l?EP=^srogl`OTdw4EmXcJD4H&xZLex;F*2rntn3T!Olx6`ZRhZ)2pB8;Ay0h8@8!M5GZ*Zkir?$a@`_~UjaR"
    b"N{ANP-"
    b"A%4w~>(!>If+O+eR`!i)PR7{u$6}cA0k(L_BwZdzz(xsesGp%2W#MHOaLO|rAWUG#5`a=5TqEu3l1eq{oj!UCvn3nc~(hL(kj$V{zHC~hk2+Ux0n"
    b"h#z;_AzOCNE*SU5!p6KsgN=O$_8mtQhoMt#(d-"
    b"Iv&Y~Ii1dMKY`0ASk|mF(T$E<kVb$nBkwtMmfE;QP&{YLn!SYM9XU!<v=Vq0SOk$PGfc1SaWcrA$K@Lu9lg)7~;6zC?<;iJ_jP;H*k1;MTu4-"
    b"=D@;*M!t0v<cKwI3*<+j)x>_@cZPmC;(m!i228ClS4-NOuVMx|43F>=p@6wDa7=fx!Lbc2zJ>ZNJWVi7H)U({AXL*03c_aklOL7-"
    b"6HIeS*wzFG?~6fxKKfme|$;7PN}2PFB+cIATht|^YmQ-HS#g0%|4*%V@|*bU&sR#l^s&Dz&%QRpJJR+!lKc*tu~hd#d*Pr&>ZT4+iiyh)0URmGZG"
    b"214<cH9%&1QNh%;foDwX>_?Q9?OBEGp4$Q?mSD<Jspj6S_QeCGnia;Z`o)PO+UJKJi_0}d%sCO&9x9zNYjzp3F<tqrXg4!3R<K?PkNCJwvs8V~8A"
    b"s8p&R|CRV{^KAe^T|8$Q+RVc*StEE@Cls3gC1|JRuyVSyZ4LwKu$!)VKPG=N74E^d#S*RB87S`Qy~APrY&DBVSa=4=_)n95P12ZbNazXb;Vpg>sQ"
    b"R%BKa&KDo^TyJAqlX9d>mO}Ik>Z>@RH%viv*)dj-@H3>+j^*t;!N!9q4YT^`UyWE-THOu>qk#>7XUfIs1Y8+#^yp8Q?cLLD1`09|yl-"
    b"2INDKOongtbRF=RnRn-`Qpj_&Nb3@>A|?lk2VW%C;N4f8X)mc$lKFb{oL03jqCtss1CLzH(=Uw~xHfvOY3Y?(}#&rJ7tLG|8P$dD|-"
    b"F6{b}07xKP7krt`OCU+r6Anrx~ksS;fb?hxIq2XF%KjII06Zgptsq&SDp1wI!jn(CE@Scy{C)G@L8L7U)t6{-Jg$3Rw=-"
    b"yHxKkMpF_5QsgFxl0o>hvj4Cf>b~ID2Rx3@MDIQYY0g;^#^4c&TQ*(SC$V&v?g*Wn*s&ByFq(Y3&^^neKrhfvFnvv^8~tv^ymKJvFP|qvgt1<GiZ"
    b"<NW=uG&y01*@H#P1urSM%Mrqr}v^c8HfKYs1=xcb*YrrQgB++sj9xUOYdC;IiETM7Vn!<I;7jl~|Up3dlJcjcu_0DUkJ2t<ClhhKYmbI(qoz!Gi%"
    b"Py%VzilF@i?UAbMHv6mwY4oD!P;*O=C#)@!d=kVu#eWwYqW4a3i_u3SXJ95pytvFu0g?T<zCBcn#}dQ?Nx0V<&&U(y*3}R0cSE5ZCV+W<o#*d8-"
    b"NKLPRvmuP8z3CqooO}o^z%;txB_UDqL=<`WV_bRs9{FE#ZD4WZr2(L7Yk9a$C6HeyXvlWo_<-CEANXT7`C}H66()b^QRZ@zjN-"
    b"|21_jaPb=VwgV^m%5gO%O}iC96jeE1z`bq2{j1OdTu1IY8FndM0Ih_fNR{o{x7`H$jexbRr)sO#+>Ig)k4jUqW{tk@UoD7^RxOQI`c=;DA!6F9ZX"
    b"5$GGwe+j((W~#6JQ3+2SExoRH1B`3@yz;e5%@s(`rLFFIn9<35yMGQ|XAk@>LUHy?|I1ioXZCxfLOS{AqO~mY?q%c3MR?VmujE2~_FI#qM|IBRxM"
    b"d5gvQkg$Jb{t9*y8K+}bQ?adA9`<OemD;t5|$M!%F^V)4!5gU0@{8+)aB5jzJd>qu}-$iQ#O!!IL)BwR@Yw345UN-"
    b"q^qGvFOqJ*ViT!tZZClrqew|)&d?b)uL#eu4Pz1)_v4yP2>D@atRskx>Tt>O6=b!Aucm5M-Nm+xa>yRehiky_ZMnj1l+=7zBO7!K-"
    b"_ou^i|s84nU@>;aYE?ga#RC5?wa8anvws5}_xPtC(L16P)L_MTx&1YZ$5Veg^+afL)L+7P%x`x30+7S4h+R$|2q`K4roDiXQ8p^`1@ZFanr?V9po"
    b"WzhF|B>GGyvD$wszb=JcJzvvA~@Hb8a(nY!I|!~!XwWj?@yUg)|w8BTIlcH%X9EF39dXVw`ICbB^S3q76&K3>B8~4ld4+Qf`c^C)O4Zglas2wLoG"
    b"a^I$KU%I2o4YdQkT&?i7#&{!gOX7k`7bxfU4JaBH|<C+#L|Md64>NG&_2>{Xp7J^?9P4BxzKXlgjAHorHp#fd|44KeC~V%W^40x2;j{Z;2Nfe+Xy"
    b"UAEk5^420)t7<j@;E4wHP`Lb9^PyAK_ah}W6oyV(1peZF&|j2;h#AMe1>nvA+=+b%b-3x$$rFo{5DKzQ$4;J5KT^x~s|}HXC!16ttscVhY{8-"
    b"2AKuqPcwjHWYT04+P^3RlN8mgJ&O6*(*8^<34)|ciO0!gmfQ1KD=l)X{mRVKjVbysM$8zZuI6wCTi;A<6d&BwbV8O%D_9IyGfx<>qCh-"
    b"4$?arR^G44I6-FRL3uoh2SBvoG$WyheivT*Ceus0^i-SLt?3vxj?DeFyHosyq_*ISoHb<f(Ww!bo(ZP1{B!epT)h4u;ev*`0gVr|4-"
    b"UJ1bCg_ag7UAylpa*^ck@I0WJZGZshiqb9=%*-"
    b"^9+6t3CGtHuszCe{cGtGoA*yJO+Xp{SSZ`{s*i~FRFaNz~GUtb|yp*&sMxo<fyk+(QdnY+zGPX_#0R6`|iT)qOj@Fk%OgD%pA_*6HzbcI<m;uC;a"
    b"ix5hkd^+xW1xtDFK($5aNqi$>Wb(=I$*_FI;7OOS7(EZcEck^!BeFRAA}6%#FlZOu3MgzB^og1~K{Z=p3`&pwQ$Ax*KJmcPwt)Pk)FXXyicX6H7|"
    b"QFsHc;Cio;eX-t!_k}8R;K>GU>w|fBhg^l>H4#yX2?`lPbf_<u1dJCi!z$)jm9tp;S7gq3-"
    b"i!`Sb+2Zn(ArhK>%wgz$R7f<E32VN%B~mlCFdCuYN>tZ@cvF2mcL6oX$MMaa)ba3LkA*BHW!mubp4O^dt>pMxd;6jbJaywtNg^|P_4psMWwaMr-"
    b"*2$b0r|1n(taN7IBn8~#T*Zd{-"
    b"E+%*O4UFD^=A5#%5gL}Qgq8S=o!dL)EiF)Hk$dG`Cm{2z=W&rqmHdBWxHzy`e#d_ap#pwHj$3Z!R2>kV1Tinwm?kOy!{4EODpl7IDwfbSRQyQMbC"
    b"<jeA)oiYqLkSLuHv)?h-JlT(FJRDUjP~%9<%Qu24=75D2Tv@kl~=#2-"
    b"EN?G+U+JeI^LPk>BWDX>;VxA<N!~mQwZRRe=pBh+AY{TXGSy8<46}z2TD1FB(>H547U^s^|O-"
    b"Qgsmwsh>;L`RE7lLV9YPx&gURbCcjKBZ^Jb5olg0hp5S<Ho!SJ@WchE+K3?PMr??fa0`IvD|Z^bedpJAi;;>X$y@LZ(-"
    b"Y^lTt20DL?dHAVs8jPno{p?M*uK7#W;m4P3p#j2({rXk=O8<ZBaM2LB_4mkQ~Z()owasWNr&@3_NPl4N-"
    b"Z^PBDx43cN*g>TmMiAdmvtRv2Motn~pn#oWd{YXD7*=591#OH>+A&=bg=;@?lBifkPZVm{0QafXn(aX(3cpy5Ytf?}9})s1Ik0)`(=3i}VnWZ+At"
    b"@g*+)Sulto{8Q{9N+b1$u+zSWUHrq?**}EsxE_1v_1NJ3MzJ%02z&JRuzPXN#qe&$XVzBQ8!s!kdoQ%Zl-o{*@hAe7L-"
    b"UGSA@r|j4*1D|m6pJLTL0gIFWAnMtFYk5Ni~DOnR);mG|zCk>se1frCs}VJFZ`EQpAka1C*5(@|IgCLVbWm;sO(_1~}Wm!Q9p4Y%kUo2l+3m23>&"
    b"@!$<qsL^@N{X>gdFgQo>nFRG@LH118|-sI~}vc&VKo-!JA-zqN!91<ljxlGyHnhIMB>Rj%*n=_z?5;rf^9KcECk;4ZcLp4pO7b($vbR^n$V1rVp7"
    b"G8tC;Lsf9fF9gT`|KMXi5}d0t&)W{VH?3{)j(l0nt{LvNN=Xz+;geFW5C{a#G-"
    b"E2)nb+`!}fflll>1t2k2>wzM(_8LD!{~fH4p)IxSpBc^8d<HJ@G<tsnVY$qi^nSGB!E20>EL{}`(Ka+@pM5A85@<4iQ_{pav3w5k4?;y8D~D4}xy"
    b"?FCfNDZQGAytbC=Q-"
    b"!0a$y7?Cl2!9w5PsgDfM%3eAm@U=>t?2$_)FFK`v5~$#GFgJ{52ZtN#TB}z@ZCyL2m}97>>(+c$Vp=Mj~~bEY7QZL}|zmKWP<0sphn)!UzI=SBw>"
    b"h!g;pvlc0Rix(Meb>6QXX)_g`^MPzz3pGNY(Zx`f+=zgRzb!rb#Sl9so_yPcGbzh@ADI^cLe>2JbdxzY=JH94|Pc;um-"
    b"t%ngM&gGkHd{CL$wM(~ySlnKa!(!TO(tl{)ul~=UaGFv1I5x3?_O;x5Dk=FqyAuya78}{;{oe@`|Y=;UZO#-"
    b"cP95uOuQ5*Oet$U`K|CHiVEbmi~!82Ga1m}{OFLX|3)F6VHoY%jSGb$2)G3r0)r`fa3&7T<(}w4qiWi~D0*;AHD{AlN#I(9!SY69*lPi^+MI#oUv"
    b"@&i`m873rQHfky;O0wz`B7N3f8FR(Noc2KI@JzmK=K(rzQ|H39${834p5RF;EsQ4?r#m9!l9IS5eS;*rol3%nvYY9ncc#1O9^Xq#7*m6k)G5h4v#"
    b"j5SBomRjRQL@Hco8Dio_t-fN7s85%3(R3>6|I4Gn2A*B#bSKNNv{|v6yt2?F@Ps^`uA7x^d$Dzy{gDdy%cpY-"
    b"<Yk!?X!7=Av*L3YQn5!a}wgye<+j4Qj{bKL=n~07#Ngj*hvh5#3sWt=;$$4<Ppx*MZ2?($EH+iP3<U_&w;NB3J$)MxFQlv4bLt8hV(Kki&ne0fKD"
    b"7_U<b6DNbnvzza)sq#T95LFPKv}Pk+F*WNK3oUNrv>W+GKK+rHf1|SG^_yT$9b<^v-"
    b"VElE^D9Xmd%yjUognrQ2Rl&Zs6txROj_X;<vZwVElG_7rZJ>FbKV+1A}!c?Ol|w2z56(0sl{;xwJNN5|Z^v-Y3>{pv)S`v-"
    b"q2yNvx<h+|4dG$#q8gYQl2^-HA$g)*F|*T~oEAFe__|OWld<XT4D&&oQ#g-NErjd2eQgGC-$RXb;g2+3y2tQccqM;MV16cpveAF*ME-"
    b"U!f#T$c}tjA;05XP9dfXwW(4Zvo~>AOgqb{&XX22-"
    b"E3&rjzuW?IcP)}ypW{i>LZ>LxfRN^S>2KIxsgwbv`{B1sYx{DR_edGL66lI1j}0FHq^TX+E9w9;lbvHiApNaXX>77`t~PySmJP;KyM=ht8hkPp{I"
    b"$QRAZ2}Ot~{**&wOrVPmkQ5r$=1{QOX2aGIfU#yVR6NN_6#VT<Li^x9?9v-"
    b"vVxz_cONh2dbYnQEfC9AOm<81C@RFXeJ);j)2sEvCSlcR(HZk9f^g-LNh;FO~xB0D#X@_Db9KE1%T0+I&||EuAnHzkw_pCx>j(wnJHUi|;GYmH-"
    b"&VaqJE2i<R(hG&qiG(zejN&}{|^d}g&v6Av71k?Sl8d*v(1-s3QA>uBEeJq+$H?scWG4Fpm0+NEkzUsuw-aqe46+(zZ2;)J8})muosw24Una--a0"
    b"Fof(4foVa&DqJ>9Ia>F*Dfl4@6!;~H)#Sa&-ti#{7P;BpWbfERqIYr0c`B0VHe?-"
    b"~<&6u>wggt%{2fZl%OB!+c?Q>=F=ZX}S^{r=FcEcA;LUfDqSpp)+{|BCyhGfElE_Q$TY$S#iH<&Cv2`xIi%YNfnZQE|c!_$*ljzd=!X_<QABl7G8"
    b"E)`Biaqf~+U4(1yRNh;W!7HK$rs(x*pa;hJg<-"
    b"*6`*}6TuM4;DgL<e0VoR3+ur2T7JmsP)BPeM*yQi!S;Ou;ErOVkZ3bU<G_nk9y!z(%oG{o|%_@0}dW4c1-iL-"
    b"}QB=rNT;+c>=0vOh2gogV2nz#@I?-vvN!8!c+^TNG2G2-$DJ>2-)=IRufV<bE-9!XTsk#;mnE8Ri<h8G9RoE1{!@XR-YA6}P<*$5I^(eR-"
    b"G3&lcF4bm#8TF0p`BtQ@bmppllp?$Z`I(BR?H@FZWIAG=eV8JquGg?_ou<bz`$&Eh+E0J`0-"
    b"ZoG1`V@Xw_`*zuJYQoYaGWqeKHy`WRrotltSZ8YTg;M)SduEa54<GLyxoU=C%DniI%p`zJf<O&Y_!Qa1ZP~XHuyO9w`Pz;Uu<{wcgnkg`tlRa$6="
    b"e23@c~ZOg3YN_7wmr1+UI0R2tje$(i9Js4v}E!*#TwnF|f^DGT|4}%6&m3paWKyZdJ8}!wLZmDLf5j5a1G~*NH&Vk-"
    b"$_kh_E6Mm|JcIV+>i77bISRv1K9)>RV>%yb9I#|Rhrh)QnzRS9p*fH7GIN4>^NOh0gWXo8fk7bF0LaUPG$1hUoXVm)E_F<?PH$M6u8df1Ap2za%?"
    b"e-%9t4*;ElJ}abx;}tf@A-OpGQ6k!WQtQ!YklvbFIlx85oU-zrPJb#Wot!qODs0gh>-"
    b"x;ZDqE%hvWH|i3`W_T8YwZ4_(|+Z%&1>0X0e*amKRc&OzR9xH%1h8GSwT#>?s1ko!)Xh*9$;w%Ya;qxj_mSmzxZ$Th(x9&q`935y9X?NgY%(nxwB"
    b"PMZviXdMtajK@uq(k{1{<W9qoP<s1{$NAlijb?$t*<>|6M%$NG?q~8>hK{{PWfyKCk5x4<h_waA+8Bie9G#aBOu}HwSoAz3|1XU(W<58cw1w7y55"
    b")?a_6FG7v{KF~?de!06Je&%_VC<Uch0PuF}^K#7=!|mzchf%_p4@4Os7PK%exR9x@t0Gd^y?Pp>DvIQy09z;-"
    b"VhylbfPz5>g7`^flPDAuaZWqUoEH$Auoy;dJETy0pt<C5+S2i0qma(_{6ta~a#86OG!rwDqU4b&?2sw&he}EBRUA$i1pX+r-"
    b"X~LTt)`#%E~Lr$vKl$Uf-74Ve^d4Eu+Zg3O@U<f(6#KBSsoiNOhKXc((z{L;{L<m7Rp?Q-d!tLRl5EEJ0f!03bM9i@M)Nym-_DbgofGkGsjHsxra"
    b"eI+8V9iCCq@qGO{6p-^H2j7|z!_(doC<5fVVSy1LaIFeJw6iTj<LNAARDxT<x8Ig}3&@7d*^k&md~3EqKY?SmCP$m!8jT`f2cM?H1Np-"
    b"a0_R(C^t2xf_>Np#w&bseMM_wecc!QD-qQqgVQ)vJ4V5978F)>{+56!0n4dk|{n(Cy18lqm3|U9Lwy=fx62Ra}6Cus_xn8SvoX6m!33&~9GN6Bx_"
    b"YP=z7v*r^qff3&dq%{yRr9m7=1}U$a@e*TPLrAUIDoyEvzwfS7?w5~kjN4yM?iQHpOS&?>93l7J(Nc3E&_Q6<R=hXWl}CV3;a{qWFOblLO_-"
    b"~%%};Bs<}G0m%Jn76&B{b9Yq=sk4eCSZ=XYZlKgSlE30Clfn2-;kmWX#q6XL_xrF5+G%=6bCxn-xuk`eH02|z59p9?s*YDXL!~fuV{I&lc-"
    b")+!qx1c=4M3D%o*mC&2IuUHrCZmU+n*?;wb9o=NGlrFhOEsCWtOiRpiS`TnCwhw<GNNC1wj#hPvW!x-"
    b"4AA1#RyWWFGJgO(RHA}~$16BPjpOwlD0Z0mW(Y^s!{?DnafX}!+H1cHj`Ibxq45HbFG*^ygYx7YvK(G-7w23ixT6$3({-"
    b"p&k={X|1#*+sbD#^!r6q;dOa0-"
    b"&Zhi|g=;^P?QC%kWkm|Cassx<lhoaP6R<+JU6qXCDXhX40{YWiN^2Dh3wAE*);_6Y0lT}xW>Pl0KGgR|x<m%=aR~}0^-"
    b"G$CH;a3ZM*b_Fjc(~`*aC$BBi>TJfU~v|JcBg4=y}Jt~55(-"
    b"xy(Sj3OTa4GoJ|)IjEZx=XMlcEm9>Byh`mYrv4$1JI8Xii^#enccE7H>Fc#JV8~xrkT<$H}ICyU!P8&W&E<eE(=RwsRiV}I3GRMFQ^bC6LcDF&=7"
    b"WfTVp~XjA5}YR@16A{TQOMT?WW6(tJJ8-CZQK0{KnC(oNN-"
    b"<R4A%ESrAym!g0{I+=2ozTxa1k4nh)aFEuNs3HF}d&^ClwG7)emg`$d*}kGUv@hF?CNEn#OPn9F71lGzjF?g8G{v9=ug4^PGK(I>-"
    b"85_7?Lmi!Ncc(D!MC`fsL>S2*p&2y*X)g86$u(a(j$f?r4$_c}MB2XBX-fom$_&HfI2bFI$6L9^SpL>@3R)!PQb7I9E6WgGDJoh$+oriHX7iqh{6"
    b"&k+V>bXhomOO*y?gSyB*M>-"
    b"&D83>@10=OD3>yTuKiYZ6rUNN5@_s3zU?goAI0T6XNOTy>EB7<0dNr_CX^HQ{cdyFPbHK_XhkoF&IjG6={|SfD%CnWfdh^vx@nG3=t_K-"
    b"~AkMS&6&$u2zb}m<Z6`hheK8b$zIro0jf_P702N{-"
    b"B3pB{nQe5;C<GSul)n15$A(ruEwCS%y58QPTvozI&nqk2(F<MK4xZ?UPNn|xDe2*Qa6t{^f;O!y?Xg|)7E8WMGhV<?M3)M*%@{$<yEF@&-"
    b"dWPNhIIkwC28A<py_6CcnhR$&P&13EbGGJN#qtw+b&4kJ~lLDeZ2Tbaws_~yg0Moc}e)gO5=w=;0=eRiTi{%?7W1$s6fA0>`RZ$ms#MHnhi7X8k}"
    b")jk$zcciRo2-ul5$|*El#Hew=HPs$a%+lV=SifamPeY`}bJmb2YEQ29pb)J~&cW5fu-Q_JoLRR4JqFBs}J6noO4!gC(K)^-"
    b"*yP1tkf&^~StMI;Oi)UM7)E7W^FqJg0~NqNwl4xR5t5N$lh1Y;qD4+yfuYo<p0EV#(j>-!<-"
    b"{n7dzxU7Rx&7dX2pysCF;{TTSf%DNlWLY2ipQ%#KkqX6zH^Q1`V0aIQ0$w5(*dU@_<VLQCsm0Nh{&)a}vR6#us~PL`@dH2oi|xe@FfYIb2miaw8r"
    b"Y2?mEAL;E?;t9aA|KvDD<}hUejILFCr9~s;FnP8L)7@FJAa{)ECFgRNnn^+Ze?e3Yh$hieU#A?hLF1=vwdxrz)SUQ`)tac+gUKt`y7|ucba79goP"
    b"2B4JNZC=sm<3a_1!?_@podob))#6Jt<?F=R*Kyz}y8!~*Or2GRv6~lsn97d)i_XnII!`>`W?=iuYrSZ|!q_hKaps==p?mqR92CAhc*ZFJHmA_Lc5"
    b"pRt+ZFK+RRu{z}{|Fncv_y3#<7dW`;iXnp!|(iMw#d<w;ps*6sm2zKXZ^Ib_s3!}PV1}MPT*FiQx>IHf_RK=PI>TMrjX^W_|cj~n-"
    b"Gkh8E`&Wg+U1fzXe;`oe=<USu>&tuOhxbh3=#!Y3J#pQVO{gDd?dCUYrAikf(K1<jb6}(=r`(+P*JvS~K-"
    b"CRI1LfP;fk$*Jkes<0oOP7p`<*4StIZ`aKlfKx0{R;`cJD*dby9)^Pe+RHEe;;V(=T{jC`vRa6<dd@G{5<4Uw&cGHncT|kF{HKrJSEpm+%nY=4aI"
    b"9tbXaz8|`ZF6Pv9u}O=<*s4U&v!v})tIA`Hs%A&AIR;Ks((!pf1BG-"
    b"B6m&j46rxIU5|JZ?F|+3a^oE7l{)(osV3Rq<QWoN(g>R?VOhfbBZ<LjgBl}v-"
    b"4V7|OYnvDonXj!j6HyXycx=;BR&oWkuRwRJVMVSa_61ihbjW&jk1<mf$>K>6im@VT7~>fALbqEPE^`w*pFPksC<S`xjwT(dB#LB*{Mdk&KUWVy+e"
    b"2`G<rhv4=KvbSPPC;CK__ndJS3Scf$Tks>PVJybIR}+kxLTBs?XPw2N1T$27hGXWfGMccB5>oFj;6hv<Yzi482?fE9Gm9mgx=W?N=|*m(h3gaKNW"
    b">w_XfWDgZ+gJEV~EB5nJuO#mpBUX)q8*U!;tC~|Mk^n=;spqDuNjUw!aky#RupCXG1uI`#<%!0m>MD1B_<4>?HCysUK-"
    b"?9+sK><LA5FJ0nlAwAbZyuX`qmj)ZEv!pfYm6}9(`o^R%BB9%h$RWLuMQ<cU?;1Mbl?b7dZ;4`puq=IQX9D+^n|o&sOH1Q7XjcjUr+gvjW8GeawM"
    b"^g_3kPQww~7lhNa8yq+VXefoVdB5_g5pgNb1NX}q~CT4MT>s2GJ`0Us~yTqs$z`3Kn*A>+P{!mG&XN7wqZTJCQx+vCsj3)^BQ$!cObce7fnHl;*D"
    b"YY};!nt|n@?~%4RyrNabH)6K0oNy?AwNI-jkqv_C^X{2mDOgRCiQ>;hzz;|gRC-"
    b")I3T81B1V#s6e$E4u)qB7Z82c5=NHm|vAzy{?UkO@qh#RU+#B$tq~^O1jAC$5pmmxR_6{u)y8!GAaLp?hIMDDJ^o58V+!kA>a!ab2{ir|P=xtl4t"
    b"BhLw=HRr_UJ_=0cnfyx(p46X%ck-A-trC7xdJsoV@lgfUYTqd(jmsB>dVSm#W0x|ny5Nwii=}KB$#gxJciLgYbj@hnp&C6gn91CI~k^pr;jaJ;xT"
    b"yl0PUU#ZBW{o!yHklc0G{lwrK<CpiNcHohSjd>-~-+6jb5bJEukXflJl3w1LHLuKqomeM`8!FV5c~ty+gaI0yuB&~`lMz-"
    b"S4n+Fc?ptX;m``}CWxpSY#4+B^fN_d1Eihps50m%dNv5C2z$<O9a6i;{na*phI}n3MC-rnd!ZhZ~|xnvRkbsF%+h<*&X|H>A*~>u5Yb89OE>U_Ar"
    b"WaoRoV22qoiPd7I=X42RWhf+a-"
    b"_{MG(3xgIoZI72v{p&X8qqi<EMiDb<XVFgId|IrJ;b7~Hgbg2C<glDxb@Tw!?)K=wDXsq?o72XVwr&~^UQH<6FN3y9notb%cF&C}jm&)d>^do2ET"
    b"V*2`$UWMlW^EPnl?L$*HD>pXBwx6h?S-"
    b"2Zo9tA+E41&)RR<yGO>l!6zc7GFpc8<qxG{{Or(xjbCNcDk3vh%DY#CuhxGlM3_f0*<X_SKuXo_&Hk+=?>56_QI%4`w{qTLHckrJ61NqT=`kMB4&"
    b"cA;-zgT>a3+7zWL)XbhbgsWsf~nA@RQ*#cUJA5GekWvv#pHhgzwS~<xn-"
    b"7tnIB8(gG+4}RvQ$*176Vd0XDgMH34FFH(s4W0FRkI`o>x&Q%kmJ!B51B-"
    b"_=d=SL|zx6`|xU7JPw@L1>ru_(lB0C2twiP1n2dCGVs*=IvWwO{n;RO*94Gq6%r-"
    b"YJU;EFH75+vMwl>gC<4FyAn+Lmh|E&Y4X*q#^*)`lTK2(@wwZpuHbi{r8ft2ld}#ypESQAett*%{HFN2D{*z*rn;-"
    b"9$lc%?kEr7R4PejTI<En(;CUVNY{KW-"
    b"H!kzFufpTi_3&6P_^CT>tNYTDa3MjhYCuQAA5vBmhhC|k0MJmSyLo}FSdEvv0=tUw7X<Cf)uY<c2znjcnnr|`eV1`5qbqqFJ&#jz*X-"
    b"xP>Y$PE43c-bD3e%E<hQ=}4p+t|(N#sF+azyELV&k1%x^!UsI?y?#0z)88SrD1@|J%tyyovq39MNKa})64Q|>ZI&J7k?3r2-"
    b"9aFj|;KTZ}Gh?EE4-QxXqa6>iZcb}aOT60%5{Se~fmZ1L~$mN5Apc&ouCCaH%rMfW%pZ@nKpNurOA~n^VosU{z8r9%h3i}aK-"
    b"=DOOkXj&!@@rie5zIos#l6t8sRqf0-%r-"
    b"j13?!FAqbReyD!ovwTJ5cHmJZ)ErG2lS5~`cXy6qZl)zSO%KBz;Lhxq>WfvB*BdWY*Qa6R_Y|xn<7BHhCF&eH55IM0^#1%%tgSc6D>U|Pwtb_EIi"
    b"3Wl2{KT#P(G_plWl?uhby0kbv8~wAlA!@VzO!}`i{Ad6ips9h@Qfq`Ct4K$XsU3~?wTZaR|dXB@2VgB4L8Vy5+4>t^CV)4*b9o9w?r@)^2?<8^(k"
    b"UyD1IbW>$@@tmXYcgbCgXY<7L692-"
    b"om3p?M6^%%rKAOokG{Z$Wr;_m){jph}1F;}C_n;GoI7up2{o3pH%)gevf^H{dKs28%|cH&I{Z^b;w2DBmU44BtwZ81-"
    b"d<)HG`odEID#(d}O$I@(_(-"
    b"jC+jXR5x;ecOS<&X^S8bPE49z*&cyw%@dT`qc<g5aUv5aiZOMj28G`p%1rZ#@Yal{~MRD=HyS+<de~lBG}=wTXnhW{b}&Z%(#mWX{!2s=U?9ERS~"
    b"p|B9dsiIr&EZ;eDBRb2*5&WnpM=K*hHjmG1be{!Cgi#dM(2yqd3J{Ja6bh7a$Ke&5<Xycli2`U9X(r9FM*1APKSQcQ*P$2xJPSP35w()Cap5dEev"
    b"fizFK7WN}Oan50bR&u4MwOh2}UGZ3Z7PQx5%mPHuYWMzJ{A3c&3hde7k;ENfQi2$3`p^WR#Hb)D@9We2XqV24=;l$KiD<DKPGf{@OH!w$+0;7vy?"
    b"|BSD}Fa{qE%c8f}sE-kB4dUvzon|1eU!?y!GYSZ)QH-"
    b"7S($|I(oxnIPdRgi&{&xb}rUNVNKE6${twg^DqA(gP}Y6j6yB=cU>*|!LBY%{h_Wr*L5}NAA0CPEHT`w_NIVu6KvK=(kuH`(Vq5g!KXniKjuyGk$"
    b"Qj=q%xV7@L5{I7s7Pv{>x$&aq{4XW8(1tXzxybH!W71h>O=&uki96zXSWt9p`d0G_3QZ%hN;x;NlfJ9GTYM{7kp(^q!=jyU{Qayh(m^Vm80Ce><D"
    b"xy<fj3K<)zH+I!*C4!wIh%|*7pJhfvq7D<~oA-3cngdYfdD2)373T76gK-X5+2@0)Y4C48Y_Gd~b|1>rb&jPUbR-w_Ox+$B2p0ny{+asTm+r+6As"
    b"~H#AI)?OQ4+4JRkIsQbd}oLl)pOzZuhIQ|p@^mGfpj~|vg3dQ16znLUl|jm-(yJ5MxlAMc=U93q4s5-"
    b"c`9|PUxC#(GcvD#s7e!Vly8q4R*)lhv?7G|+A$rB#>&kEblCqdV2h5?FB-"
    b"v#gwhxhup+Hli`KvJHY7)*&XIb~GZ24WD7b1Pg$j~3AVK9qk0%*D?vZ1c5DcedPek`9{Y{=p(Ju^;AETZtB5y-"
    b"i*y%p#wJ7GBrZ}%>oR;0~|InA+#MWPR;*gPjy5ks(ZEdpyLqB_6?s)AjP}!BEo%nMBZ4Ks;nA@aPlPXWv(Yz@EGJyK}(f;uCCnw!4X|n*TWCk8b`"
    b"l<bm$2ouX20W`%0&n063fyPvL_D_!{<Ip6E@}V;bz?wz3qcyd)WRhb=_3rvoXDSW#puWGy4u4Iagna}2H?%*j?=z60XtWxTI#)N^LwxXuES`*9>c"
    b"6{JrT2}cHwhY^nOQufXyCj**=wd`&Zt9LRmEB1PWC-JQqrd+6pLXkAM#&r=zLK<aD$yS#fD3DL|eDI5V}I#!3u58r}kiW9+v8`0MD*Nmlk4q)m`2"
    b"o?4vB@}8M8VKO{(=PWKSUkn-"
    b"7f;rDXX3pHDa~3{c&Yr5MfKtW0g>x3n`&l_#GVh6nch6hMmOTEH*TXz>7C%w$S;7{VKjB?4XL0J1@;OVMS_rsvQ%9wi&z<LCPd+twUd1zP-"
    b"a@x`arxZT#pO%N7cVUbggJAcVROqLhs+Y7TE3wCaSwa^sfC_-"
    b"3%%t4t~V?wpR=?aXw3xx4=}UHGY{x5A{J90pR;%_t1Mrzh*hkiZ}ZIRz}o}(8H%wfx%f>=<QF*>u&3A)kY=+b0M}DuYy#+@JoYe~0*SH7>?dqIb5"
    b"MCAl_o+exDICtyO-JFjdzbGL2Dj!;t%xLbVwz=AQ{2+#_Yk%0oYvjDB(F+5j>|r8R-"
    b"<ja|+a@0_6$tpA&T?yak5^Y!bmd417%i7_7x|E<hKuX^@`=wDO_V3AqAl6E)KS8flM*=T8U=d&Yi7L2{DJi0=Za#}hB91c!Yf2l<5SAPFZ!zCfq$"
    b"q*5;7<^e`NNimtAi--"
    b"!+cj$1_sP!k%%QT>i^b2BrmXNHeKnwYG(C8wTOMD|_b7GQ;K2kwq9FqxDlSfdnWZ085uU@v0&0`gmp8^mle?Cy2MzZ$Q<q{WDbQyZuQi1!2sc#2C"
    b"V2=WJ8jX4()d-"
    b"kW;z)4j_yLI+%YbJd)D*+pMRQP~uQ4&3j_c^>!+SD~7h*@DC(^7%SH%<>dq$YO%Riw}M@f+agS`=Nuvq)|lLpvK=Dx<bJ_(5xYu2znef!#&xj!4m"
    b"9{H~H+qr)l&sfcPyfVSqm>*^G|GM)wKIFzEo;1)#?|beZ&WGKc%rAsjvlk7S#+h*sm^w_-orw&?O^l&-"
    b"N`QO=<nPh*pFloG&wmE_Vm;pi`3gO+L4K*8KL`02^n3^8*FhftT@Z5)WAEwtz8Hej^R{038zH|}&)*68<9hyX$bYHl?}vQ5o*%2{@n1EW0Qqh`{}"
    b"aet93np*^2vIB7UWSM<6k-C@7MEBLw*Y8@0d7qE{-"
    b"e1C|N2bAKnkh#^4cSkKxEdK06!r(N9y^Kj%QQtg2?!34Rky*5KS!cIb9U7AUVu^qXu`4TE7+*=hsibJ&2#8T+SgARB<L@~XboCR|~w6RH?9rHZfU"
    b"CJVh+Czws(8YexT%Cy(}Rt<pn87Q0MfHvfR2g&_BnEi7dhcG0@moHz=OCI8ULdHiNKk8Pm@NhnH0dKfBpAUJjg%5pF;k;rvZ=5!W7lX|);f@B*|8"
    b"hG&tlSWTzyAsFnI@m%=T;Z-oliOVkKCN!S=1V%e|GU5{Qa^4eElmv?(vrMmgV>I_a95;x6W+kH$7a-"
    b"&ukpV|NQKYF?wabk^JHEG(K<}=Qqv&1^;sKoqX%8zOnXCcMj*T{d_Rb_-zXxzThQ3XDsKBjA)I)fB2^x`1-"
    b"(r7=2#y4nL6dGd>F3usfby#m_E9eg?+mc?Zm##hbTLDt&$pKR?6H|MuuGK6`uzfArqH{E3%S_|&Iwh{+RuNBNPLGX6vvi<R?^U*FCbj^f9P26FZZ"
    b"7>-Z*Ise10{J@KYdH=nf-}vN9d~^nwCxaTfXHN@%_$eR19K4P1ed=cZ-0@64_q{v#>};5l|N5w>-"
    b";G6l%Zgk+awO+zX$?Fl`%`|;sNcrqPoKg0&`C#P@a%v2Z^9_ff0TZXfA&TO|J^gU|F8G=|NGC=bT7~G-"
    b"5isv>DAk~ugKO@F1w%m?oH__@7&CNPnN~Xg|9U6QPX@q?X#zI-+h_<-_g%l-"
    b"NbKj^}yfPw1TJjCdA6cW1G1B)?V~7KjOY2OMA*=@8Z7H!9C?)lyl$I2V&*h0N<9{3;)<C?pu-EQ{Fs@`^xU@DZg_M_szN~R=#C=6Yrnd3;(Hmxo="
    b"!g`|U3@@d1zYv}a_1JU96M?Yd|xE9Sn@_E`IPfWN&Ld{bRD_bqy~r@Xv~`y8WU<*ckGK5SSI{Lh;lJkOWj1HW=A_f5=*l}nm3xZQVSPy5dt+~@2C"
    b"|B9FU3UhkosR4Q1z4*y)<i6XUiIvAzH}P8^?P<Tubje^gon&o&M8Yzrg!oGaEKi2_iulvtOTUWWPwhM6e`RQlulQd2EIysuKaLk^XIyhE9f-"
    b"Tha67#B#uXWA;$FNiVf}x{Z8I#5JMq2bjJrtfUtYUpICZU=y?d?6u;f||rCYAuOljn`VrrXwZT0ushCux(J=v~Z;L&vZwU7B**F0?8wGa55Ya1y="
    b"+v2a?#IVhBZ6fOjZ%k1bOxU*S+FGu4d)R{RwLG0a&1UkSelI=8CsO<CJcIq7Cw?#enV;g=zLl@#zvn|KVL6(x{L}8C{B0iY#<Y(ADweQ}ZJ45UPj"
    b"ffbIeB*X0G|52bfkL_wSRJTQ1>@ihjL5@uRhH%c{-"
    b"nFuU!f75uMg<<;qaL@~XA_b!f+g_0jb1)j$lVByKa0rWfK4@k7Ri?5((~{P%Hoh6&5jgyp}+Eu@rfc$r7jAB`^)UTWOSF<QOxl35Qt=A-"
    b"E&Ztcc8$zbiql-j2!dHX!g=EqyRcgH`?Fm+tLWWe<4)n>M-^OE8D&Sr*bOPsYEQ&-"
    b"&6tlebo&NV;H#@+rJ&m8g_zIymW{M~HEe^tSF{_ug^I%X%YelU?+9@@z_LEV`AVZ8bw#+N_A_{baf^W}>fUv*bLe=M^<&&Ym+S7%yy&dh;)LQXcH"
    b"Hkt8zMrQC=A7uO;z_nW5<wYZHd}Q)|{>rR0o|dwJTSo8xxBBO<q!0LggF+9TKX>k-|2b?OS5fihLy4c=j{mM-E*a&_H=cY;_E-"
    b"+y<KNu>pAVv+S(lLVW3a<=@D?z@JoMt6WVHFljZORv>130OMK)k4Tlk@yAm0KhbNo{S<p&x2nRC%cdE=7&sp9|)U{{S_oxW$xn{V8ey=?a_V}&gl"
    b"8vo`SCF9VC#al4UH_L%HgdsVYufTy<^hd9+aEu;=A&^PH>qFr8Hb8zm)IaVJw&(}Q<9NJyg;%$Q<&0K)BcxhLl{vyrorCa@UyYV;4$CeDe|oNiY}"
    b"xExc#Q#IY>*b^2uq!z+>nYPX=rJq^_;V3;#_D;1^AnC@e&8f3-4@5m!Q2GQYO&76Y3A<u#g>O80lz-vB%4wV8cRvt^<Egz}O8?-"
    b"jw@4hYyeWbo*i$uasQ8^bdSPT98XVKI;SNLA2iYGL{5*f6e)iefuB#_CNORf9%`;*th>X_U%K?e-"
    b"Y4deevV&Pxv(UD)X@^Y^1@*hclnyC_I}PK1UjcGyF}6i6<MDvhTWw8g{ZTyN4UjvG(o<3^y1Iyu>it(4YU(P+=Iwn+@v?)A%*RhlbyBZqN+3vUWp"
    b"X<J)YTA;oyJA>DvC!tgTJPl2b!kY0fFe*oR5cbW"
)
