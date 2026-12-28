"""MyNFL's GameCast Live in the look of the scorebar: score, field, last play and the list of plays over the whole picture.

The page draws with the menus' core (tools/menu_look) and tools/gamecast_live/gamecast.c. The simulation, its tabs, cursor,
buttons and every value stay the game's; two words in the page's own descriptor are ours, and two in that of Play By Play
(0x54D7B8, "GameCast Stats" of the pause menu and after a game), which is drawn with the same field, card and list. One jump in
the simulation (0x1022E1, where a play's record is begun) notes the ball's true spot for the list; it changes nothing the game
reads. Off by default. USA Xbox, 16:9 and 128 MB builds only: a 4:3 or 64 MB build keeps the game's page.
"""
from __future__ import annotations

import base64
import hashlib
import struct
import zlib

from . import nfl2k5_rdata_sites as sites
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_gamecast_live"
CODE_SIZE, STATE_SIZE = 40960, 8192
NOTE_AT = 0x1022E1
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", STATE_SIZE, 16))
UI_LABEL = "GameCast Live in the scorebar's look"


def _word(value):
    return struct.pack("<I", value & 0xFFFFFFFF)


def hooks(base):
    """[(name, address, the game's bytes, ours)] for a program at ``base``."""
    return [("page", 0x51C468, _word(0xF40F0), _word(base + LABELS["gamecast_event"])),
            ("drawing", 0x51C234, _word(0xEC550), _word(base + LABELS["gamecast_draw"])),
            ("play by play", 0x54D7C0, _word(0xF40F0), _word(base + LABELS["play_by_play_event"])),
            ("play by play, old drawing", 0x54D5E8, _word(0x279E00), _word(base + LABELS["play_by_play_old"])),
            # the end of the function that begins a simulated play's record: XOR ECX,EAX / MOV [ESI],ECX / POP ECX / RET
            ("true spot of a play", NOTE_AT, bytes.fromhex("33C8890E59C3"),
             b"\xe9" + _word(base + LABELS["gamecast_note"] - NOTE_AT - 5) + b"\xc3")]


def program(base, state):
    """The program's bytes for its place."""
    out = bytearray(zlib.decompress(base64.b85decode(BODY)))
    for (row,) in struct.iter_unpack("<I", zlib.decompress(base64.b85decode(FIXES))):
        at, kind = row >> 2, row & 3
        value = struct.unpack_from("<I", out, at)[0]
        out[at:at + 4] = _word(value + (base, state, -base)[kind])
    if len(out) != PROGRAM_SIZE or len(out) > CODE_SIZE or STATE_USED > STATE_SIZE:
        raise ValueError("GameCast Live has outgrown its place")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def _places(payload):
    if space.status(payload) != "applied":
        return None
    rows = {row["kind"]: row for row in space.layout(payload)["allocations"] if row["owner"] == OWNER}
    if not rows:
        return None
    if {k: rows[k]["size"] for k in rows} != {"code": CODE_SIZE, "data": STATE_SIZE}:
        raise ValueError("wrong place for GameCast Live")
    return rows["code"]["va"], rows["data"]["va"]


def status(payload) -> str:
    """retail, applied or foreign."""
    try:
        places = _places(payload)
        rows = hooks(places[0] if places else 0)
        state = sites.status(payload, rows)
        if state != "applied":
            return state
        if not places or XbeImage(payload).read(places[0], CODE_SIZE) != program(*places):
            return "foreign"
        return "applied"
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def apply(payload, *, enabled=False, widescreen=True):
    """(executable, receipt). Off, or a 4:3 build = the bytes that came in, untouched."""
    if not enabled or not widescreen:
        return payload, {"state": "off", "changed": False}
    state = status(payload)
    if state == "applied":
        return payload, {"state": state, "changed": False}
    if state != "retail":
        raise ValueError("GameCast Live has other changes")
    if not space.is_scaleout(payload):
        raise ValueError("GameCast Live's look needs the 128 MB build's space")
    if _places(payload) is None:
        payload, _ = space.extend_scaleout(payload, REQUESTS)
    base, data = _places(payload)
    code = program(base, data)
    payload, _ = space.install_code(payload, OWNER, code)
    payload, _ = sites.apply(payload, hooks(base), OWNER)
    if status(payload) != "applied":
        raise ValueError("GameCast Live did not read back as written")
    return payload, {"state": "applied", "changed": True, "code_bytes": PROGRAM_SIZE, "places": 5,
                     "sha256": hashlib.sha256(code).hexdigest()}


# <made by tools/gamecast_live/make.py>
PROGRAM_SIZE = 36960
STATE_USED = 4832
LABELS = (
    {'gamecast_event': 29508, 'gamecast_draw': 29528, 'play_by_play_event': 29540, 'play_by_play_old': 29536,
    'gamecast_note': 11744}
)
BODY = (
    "c-p+ZeS8yD_BcFAlQu1Z2~ZHVYSp6Pq7p@yuCUvZ22rVomX@|yUX<1vd|OC(Q3_$FQHCKaZw1{I7rx3azI~V9uFzNk(-"
    "vt9td@d0LrW=$IyDu;%R(vGdCoa^k`~>4{&+s0-"
    "y_cCzMOmSx#ymH?m6e)JC!D<nWU*{7AY&unkRmfn?FrB6<OZdZsa)eGqEnPE3KX5xQ{e=l}g4^f5?+i`kqj0JbA_*Dt%AS7G4_0c@xA-"
    ">SqJuIPrv9UuNQ@M{Mek7YA@+EhJ2Q8WJ29F)J-qa#-PKj@T`paC2(^6rNMwNDDzF=XhI1G|&&8L+ALy+++yI5ID-"
    ";J>9gRKg6b+;C1*MKcnd!KaiCSRHXUf2dbULPYdxQIeuh@4W3kZMgx=$o=M5|86!B(_q+Oxargt3#6vRX+a^Mlg^#41;~%fVq%l&yMRbit3{@WLR"
    "Tx@<lJhfXOfRl;b7f5&&y_6%)a!s`I>lBa1}D_X<~UArVoyg4lha->)@P-8jB#;s%jcvmiuY;S^2zuMpzUtX<+j)x?ak`2Lq<-"
    "@PElR^ja<NM{e&~b8O1K4-KcpcreMIJd0tLdPc#}imb@Shax5%o%**Nu$f)_z;ys|=)c`e=bj_SmTo<$eLSb_-"
    "9)9v&k|)h7?Bj)RBjOo#n<<VH9tGScGSo^LW{(nL1#SQ*w3as+xfykRm_qMjN2!VXC;`GMe?cGL(x+g2^DH!^zqyW&(W-"
    "QHkb_QX?W>`hY5BQR)<}y@YwgWqc_ckA;<-"
    "gCv;<NP^HukzN9GOUt6nmu*Uw8D8JQcJ73VO8%@e|kJybM(#>`?wW19F?{vOW2ak=Y6dE{p`s%81t8mD2`m!HG{|M#}x?Dx>}?^s|T|MyFV!!==x"
    "p^E_zheu14qjl!ziihouE0g<GG<$C1tHw<7?N8<RGz*`lrhn;;%M5>0DvaekNkYgNmfePeu+bixJ_Gwj{Sm*+73+jf3(ShalFtgL*;{aiNN=ou-"
    "^_86X-5W-"
    "2~rZVnvVA|(!y8ZFJBcWIwL|?s@E*k8N(5KNGOkRd<D{2DCy)r8CDKJI}<8G9#eY6d!01RB+BZ;nx;W@*1673tK>@sknj_lvs0+I3gw+cy`NV<<$"
    ")oR)ms2=tpxQqr23mZ{e-SkZ@f@vSr@)R=<;~G_$r4HvV^YZy`81POQuxsH$q)}xSg-"
    "E3EhYhboZRUxtc>nvucY9iCnAg&Hj)#sZMB26)rvJ={JF|vby|@-"
    "XFvF@l}&uMoKUBsu(d*<QZ=ZG;b*tmbiLSy`Ps#lU?!4PaFqf;;jwG*+X?eQlO<+!&h;H&$Hf4zADpbZ>HE{?|8;G_7*95Q~MGi?}e47dw?V`RO5"
    "bcO`XW^2??L4rq_E^hj2O0tJs^vCV1kfuSJB{vT*{&EEb#iou3hNEI$dI(w+|e06$MR;u{!=<(z;Qm)Kw)Ja{md*i^SVZ>{)^&}qw2%<ZpmoSbc`"
    "cV0o+v1JtwQhS_I98t`tD9fr8pI1!&u}eW*6nCjF1O1EE1ltb)?>7aqBf%GN7Bn^15#MYi#yJr1PX(~$otvRHmzsM8B3`TJwQN)cO%K~Ps0%5a4C"
    "(9Cxe%0`!zgM~iy<cLO;cZok}%=e80F!hX+$+*P2hS>;}oY=Y!i>mC6?u%LH_3DpToOd?yn;9P78L#nJkys<o=zMVpEDc-Om-OFGJM|<U6gyu^O?"
    "aKa^`aerCb1rmO)hHfr7oV3H#qRZ`N_n*l^r#G|>Iw-"
    "d1606Bnl_>N<;OY8<{QHCfbM$~`z5bRk7YgtFhR<*4MyEG!&o6^;*^?AP`H%hG_QET{RO|ypxX{)kn9OO*5x0LdGR;S_!m?O{&B~&U_PKKPe0KOH"
    "q^@P$WXAe_0O~PoS+f+2NR=8|}Qh&fwrJ}zVx~&5tq52cbCX6rZCp)by7&ac06#^Bz9oYQt9IVfeNXX;Qzk&;;ACr6stx%^60V8dV$_E%azB>bfK"
    "frt`fMNBP%UBw568)H<?ZCQWRC180i++lxFc|q++Z2i5Ft_L@q?b*&oa7k-"
    "T@hvej~9W2?!<zTa>ox4QkQi1G6#zCbwX##S{zc~SLjimsyIxo9r9d@Qr_KmsZ`4A_I(Cu=XDVuDS4fWxeL0~)+n2=AW@&~I$qwcJlid0x2t8{$Q"
    "|buGq-"
    "}{fGKWLoSkxi6GY@YEh}&wtnhBzuc&P&+Zw~a0lGQQ%foF5&_5XgPAiQqXO1Zgegmyj;bAL~e0kmSohcB~QE6+G22;bG(D3s8h?tb!sdijqg8?hJ"
    "Q-xRdd04%jR(NGwguN-"
    "#i#r|w_SJbPf6rzQt{j2#Q$puxx2f>lRtO>?5?an2tvRMB#qCIt2Td(!S`Hmk>=%^0R>j$V{LC?#7wSQ@D>y5l2k?I~rM~<(Om$d*f^vu4KNY)0x"
    "!5VHBcv1`5o;A^>mle}yW#9MLrdc^rS1JemU1LP8kVSm8fEhcqz0qK0L6KPm50*UzYL+v<P9QNhhiQDfUS+ne!1jG+y3Jf_hU^;NQOq*S^0VWp}i"
    ";uVKdUa9pI7xuC)%K4z`>>);cd4p&;0D<XEe6Kq=m<G=>KqYf+$TWj|819f`SDuIsIMP@jsG;)BZm@BpYCfwK`f`(Rs5FR<+@;D)f3#wia0^BNTA"
    "-s5K$S{3I(#o2(gT<|EYm7O5qMQ4-dm2=htbHg(B2(Y)5*Mx!t{@<%U&>KIZc^lMUT@^p5UQg2@RcDIgBhXl}-"
    "0=|1gNZ^<0`E_UPyklNdQ*BA@7I3nD>tKZX3g@>4>=lbkd{*3FeVb2q>=lN*2jsuwFzf*831Q8iOj^e`p{*>BH4ezGgdK=g#xgKh!G}C9#4Z_TVc"
    ">2PqQc_8&Lc{o@T-yn9$?9X+rz8zGb`qYuRUQR2F`qtbvtfg3_fLFKAk!ur&(>x7*BQqU6V@5-"
    "NQC;w6xKE1BF2xJd5dTd8#E!m)7VA%Iwe5MqsRBJOHoN@4FHrJcz{{KbOd$;aelvT(`Z87^EhdVUL|;AgUns>RV~Atp(0gnZU4gTj1PKh@?=RLo<"
    "521SRz7fu?)Lmpsl3-q4^c(@-9(Fqm-rFgB^1|s_7ldbY9WfRKB@BsPQ<d3UA+@8VW{zfsvXVruHG|H_B-"
    "G*yhgs)x8>u~jjSkbkOHD3=CPD~VPMyRj;ThnO4OO)3!6m)tw$|QPSE>R}J6S6W1W*mV77va}DE(X6YS|BF}!C5asl*S7D=^_o8M#CcP#`h53|0o"
    "LXy7Rr<8I@tV%R9${VFvbvRBRLdN09wtW%tV%aM%K?|LM4c6T13IV=7T~6L&O0#=>&o#Km^aenHsU4skAgudurn0!utkvOp^D|CB@Kz--"
    "}d|9OOx{8%_{kyWE)i8T_yFkfYwB>E5jgt{nSQAI^DhGwAX#~M9%2)hw-nRmTdY-"
    "43br&S`9MW;pYSjW;cP{#$2+4oxxR9x0j0D%o5LxXw>hG7F_Tlqcl6IsRKzv)e>vxTl}7rq{irRv!$q{>#p7Liw9IS0W?tW~V2Jg?)6N>tp~4jf<"
    "Qw7-"
    "$B$On@8HNGMTZQk8jpAx53A{L4x85VA;v4t7}$qVriWto&lSn~$8o`IxI2%>DljIar(09d&~m(kmAZha4<R5)4KioY;CabC;C<9b6x8GEz6QGO()"
    "-XB2#P%s&t<T8`8sR5xXPf_(MzB4S!rcMaB^$`+68Lr^wW+UgeXid^17G3ESw(er1h(FRBG^YL*?@(4q%CG{339*i`u!^~jpR9&rjGB8;SuIqEpd"
    "cp@JJG+FsETME4PaR2q&P!J*|e8>fuQmuHddodz{;jmu@1_QB+LGWSRb_cQ?>an?W;flL9{Qig=ihA|EYA^FG?5u=h7MfsdU!Wr60e#G+4UP(xd-"
    "V=`p`3-3N1xk#`5a(|6F^cvZyNYX-"
    "&++m6Y&6oJU0aYd;R`uUmzHnCK0k?vCmyaRS$gcC0V!~c%28VrWhSTM#sBZTfHp8jG)t&Sl7dXvLuOdcqfTgWo*m=5U@7mkxAS`Dzafibze#ThBk"
    "1qazGiV97E!J>`vk621;iZT@zlhg3F0QaJ3N=ehaDVlfKRV&$zKcaXV)u`K1*(qRrh}px6#oCTBFtt#hbh+njNr5H`-CB`44Nxg-KG-"
    "k|<uol{Bt>)9Rb%4v0{|BRtzTC1x}ZT=Iq%MbX55_m?ODAby)<uE85i1&c?6>_BTHu#m=+)D`9T8aGQMCy0IdEG)FBmLft6RscX{XAw2&tU{IgI@"
    "m)Kl#f7G9pO^>7Eed08(VK&A8I9rBY&^r{$W~|7W(kIJGs`w9QFg=wSW9o5=rBTeP9y-"
    "HpvHn1@MqOS*buRetDvFj+Pf{CE7l*zbMC*$EnzH~i0F-N7G#IQ+KN&>B2!46zc638gXI$#7r&0M%miteFaxTOjEfgF|SQh(_S-"
    "}iDsN#M?bQoKga<E8aj{K~Z5kWCeUcr<dkZT2)uwTx$$<Kn2K`lbgPS!O7qD0$Com)u7Xgh(`e-"
    "&ZXGgA4njww@mfn>Jc1K|Gxp!&lP*q;>Y514e1lS%hBnRGcnkP)YtU5I<OP1!{FP>pTYO?OpbH-p{X-"
    "5O#~4d_{;Aj_fmb`rF*{Bk|iSXAh(Rm*=Mrl9s<Op$ZnJ%dI;-"
    "bc6IoO+%HsopuPUsBR}DKDkC<KM94tR}yZ&^by14sZ^GVz5qJ;43~Qx6O^{!P$e1MP32q^hRk2c?3?zp<3MQ5ol6Ol_SU_a6~beQLmE0gpfhQMy1"
    "zl0rlBD73p8xDqLRTNpPvzz&}NzvmN*hQpf?Lm>*w(it#CTLIIyuD>_wHuz(77qR;?P#XJY%EN2#k0$_<0pLgX4oCjU%C!}V8`uYsygyX?3FdkC^"
    "C0)#wwK~t<jD)aA*;c;FI?&(fNh}quHlfxS?ld%&3aK3Pzade^_(NhItfFXzeRLE|stwgs3#R4-"
    "BX^s)GNYG6e@FS=>Ja3t3x4JyhnKU~HBH?JW0mhxSEI`Ouonm1Pjg|IzlG}YCJW=SyWB??AQn{N#XB3OvD(`oGC{@b{4Jho3fW4)ADS2Je=Eo`&<"
    "Kg<v^eWZGT57>CX>EM1EuG}stw!?xhZM6>T%MThlP#y77)toqPmt}?;rAk_+{=oNkG?L?<9`Uq_hH<{|x{Ou3mFHV3%I!xoJyT&o>+dh6cAs(*|v"
    "MhSI#AaKcB!yy%nt=oa`X8wIbvy#vK`3e8>YUp~rcQuhBpb<L%kSl9GHu46nc6<eiji@#-YQfa;6PVQohP-"
    "7G>CoUc2P7>uAuV3tOO;HcSsH`a{awn~u@p`E++sIw)31k|D+R>%rK)tp+dx&PpULVxPS0!f#b}T{#yV(Ou&+j}5rDF2LjPSRm!rRV8<Tg4JOy%P"
    "^dy59lw5yoXJZS;b^@fPbb&^MO@JJb~jpSh!&7M|AsW^2;Pxwbi_)xwoccGAafri{l?YA}R{@2_<al6ooaynPNfxKk6fVp9yl5_Quy61{M{Rtje9"
    "9Ai4?Jj8rjwmpC8Vm7N20<MybR{kv%vU{R3=}p2Sr#VD4J8Gp8k(lBCH}_>cc5dnK<FMGTsSR5TWFI^m6KjU7q8b$DN)&vup&AEt9^5eG@&bR;h>"
    "s!leGFEhy#DK*G$QcYh&YL$yN6O_zba@-"
    "?>*jRMTPeT{^yC;&|NGSok|3WaD@4Pp_GGU#>bIz{odaZ(LU(%6m|;IIQwJLr;fpF_1GeJ;Fb@?{K?NV@a$PE)DY@1+uNBant88n6)_9#k@}Fh?p"
    "JWE0B$aOT)c!?wbnTM)5#F;$h+PP1L=~OR@foO+vfD5VAK)Qv*;cZ{dyN;hL{afse66(x0hYE#B+w7e2<0g|D}_*e`rSUGLU-"
    "=kaio+mPNc!y6~fv`FPP{{=DS)sK;0o*^|SP3a9@i}WXXDat14Pfb{(*9PX=<A1bxuXP&=!z<l40d_?^Eq#Du#~k=AD7xA<0!v8pQtcs6l1uFele"
    "BPMIL@t2cY}>l;7Q0=FaCtmwcI8aTl*Lx-}Eq<KP}&W0W7SLZvE3dWTqpnv*c6UG!~-"
    "F!nU`#)HlC{nCX7z<!kZxv7ljgo?wni2)2REItEb&9<R9m$Pys-WwSz-"
    "q3(60j4vRgjYUPW2v_(Yi5bg^e=M2bSxh4V<&8DkcuetMXzNfmVTR`}cM&lMENg{o17Nq2-$RwS=M>hoTR@$c@`kP1sD6N1;oIDcgv*A)Yc=6J-"
    "|~9wxEo8>d^fB}mA;MI!1dY=tXu4ID1PjPycO}8f~)OO6}^*LF$-QMFQ{uH=Iv2+-"
    "()=RH=(|D<{LEjK;JXW==cb|lyPNOu3XWO*26uh#E{+t`c(?io5Va*y>K=?1%lw147x+FQLN9MVUjlmJysU<L|M_xWJB){ZXK4S=Bh@J0Yx|i`{N"
    "AsA$!4eP4&0Xg!NvtWi)y7O+uI9+R*TlhgWNNo<92+ca9%el8O$bWOP~K79!R?&}k99DWX#stR0{JguGLI*RSr-aIatlTb+WXvx<pn8kM{&OpJrZ"
    "i<%Xa+Ii@EmA_W<B9I8WR&ghD_O#Y12SAY9lml`tiTnM`+tb>?1ibugCsI}g%2s!(FhJfbpbKl>^W=x`bZZ6bL8AHypsj7d07lzIG1@W(pCse3i#"
    "j<$HoCRo{jeAnbzIXG^_RLebcQ+s-"
    "{c|%EO>MngGOU1?l`W)RKt+IAbt}ABM@5@>Z7jcoXU0KszZ){wW=G9P|+DF^6=u(k2b&cEf;*@_XBWg*F~D-jOfCwf$hxnkz-"
    "$fay87{P*Dt^9s$11nWinUY6~pd0+V*X`p`LA0+optC0?n4={V7<Of+Gr<s2KQ1(w!>%E7iX;i1aGmNN^IU;%}gasX5$u;G<jRP|Pn{X}Mze2V#B"
    "m4CJT8=g<2j=)~aO4%#d;K~hS*LI4=(!yF&>S!cQZC@+<VJLvSv2{HP&sKG|po4};&`eF)c!JCy^r80tvxfk?%1|HQK5di<ougqS0xl4|wuM%6nK"
    "GD@Qv4h<g#0aX|0Se0HpHfwQoPr*q*Qo-^DGE>55mf>i1mEcz`%542CTyqd-"
    "$p;Mp)TzL^Cu==o;j0a}S&uHsQ7+<U0=r3Qd6rjitgI=Rs&<uRf`96>iAa$R~%qr*1p1^BXoy%#K2=*cz_5YCZ$*(8j_fDbFe<`*HUa?c|_uO+1G"
    "S{wDMYgNQbwo+*4Cu{TRrn`j*@)S8xeZ--RxkM+W2_<i)TN1dV)^u3S1kmY-"
    "^z;w1&&`9c=f~2<h)~_`cuVF>nWB#@#^lrh*Qfzx`80vbdC?qW#3&l2j=-k$Nvkl?~6d-AYEtes54fdYZ%*hDM(eAG|K^TrQ<|p-D-1V7n`y}$x-"
    "P*-{2=D!!<S@a4HR$3#6Gma-"
    "`W|NH#)9x|QrstK7^*LyBn@e(7}154w*0%uOHXRcf8@9^97!+5yn@y$64SN9Ny9dySc%Jp$Euju_hyYpOa0=$NodIU|7?t5=oyM#%(F^9>`TB@D{"
    "*fT%bXS?!!b$NJ(d(XlK-CDYfhULGj7lb7YuBL6uvb;NAFk6Z^RbO@Cacyf<sfyX51(lX1}0RV$Sh1Ucl?M-"
    "sRPiqA!)S>dC`{m{pk;+g58id+aD%=yW)}@Cdz&n`1F_I8#@5Pl_$n^|Ul`+};UM_p?iFYs1`0%zxiGp$v1$o#5uwe|;0pV@q2UV)F#Z-"
    "2M$2`cbbiq7Ra#ax{6(W&a4$07j9M{rK4hzg5h;VsNZBwEPq^ZjZGzA3I8QyIi^phPA3rrZ#NMlc*EXd$+#BI2;>hRgqBNF<R@>mCX~>0j#wDg6H"
    "liJwsO&fqovy(sqoBl~Y?zF*h`UTtyb32!X3X08#I5V@tY@(x@`9o3)Q_NxcdBhRE5Q?ICSP1}ol*G+RAE{hx26+aXuMr|Ixe{lP2(*LEQF)Oig4"
    "g2R@<`}Y8oQmL}rho@<MhY7}_><83JATb0Z13%Mn^e(s40$4q0piOhnD%_~n9wT%ZOlWf!l~<3n>#6Gf=pt~K5XF#Z6f|q{-"
    "Ud0_5dAEC#XDSTM;G;6F~3c$hMf&BlH$~kHkzDI0@(W#_K*=AE2X{-g~-"
    "Aq1D9FHUy|YI8K9WA_11KkZu*kdOZG1nD;wt}BUt+q=GJHRH2#S41v5^1qhfwPHif(+g_kUx_g3suCcGvA3ck85wemEXs)~7g3{-"
    "O9d6jgxkpwlsHan=4i;A(~Q!i1u6rI6`AH;p!6VdWky?p&AAH~XVzq<TK|Gm81pr>xd{ty!R%o}K%pxvuif?2BPG`5xu^`J%m0ZL+Yi;m!{Mgunu"
    ";j5DDXY}JF79nIrf5oX%i7QPv@)ZKE*F-U;lID$B1{}!M2CwxvLQR?a#A6eS?Qg?UmD!0%GTqeN+Gm<GjB^;Wp-fgzo1ffP1M$fdNFxsYz}C6Zs6"
    "(LlR~Ma3GI|HY<aZ2HPJ;*}R}IOrK2i_0DDz$jpa*O91jS_nO~7SA2?=G6?vK{yvMMzms$nxL70oCB<xwd}_QY!M&8yEyMeb1whAFNT#g(QMj8e="
    "WB39SOu<}@#z8I$R@3ZnSCu~Z=2+z&(@OH!(i(11&*b)FjorbmJ{%-8K6tk;pO<c@21Fb|?vyGy2uV<jXDiybb8icL!`U-"
    "{#J{+e3{riJ~MU!3^S?K9)hxt9f1KGV@T?W5fa7hOC5K3A((b=Gw)o3M66gUFbjc4%ETiphJr}Q~kR|SXL6P>N$L5lfE6f(ph>zy*rK>G!L=bl{v"
    "DP_0vZ(W)PR%L_OtqwR!)7&X&R?vhr-gB*Dj^O&IB`U>D-ekqxK-Dyb6BTnO3u@jYF7*(3X=T~jE<2mR3@nxlXHFD)26|t^)Dmc)6Y=cCF?oKH1B"
    "^o6{}6O9Ho?1CRUWAIJPRu3RY>#}rT8Gf^Ph;R7+K*2vbRckGXGW+|A$vdV`&i2ss##Y5`N9I$X6~WDyJF8U18H8lBs!{WamNT=6rR}znNg~v3jl"
    "(dU($ep(l~`&}+j&4dgduU4ueOo(vNNr$6d>N2Wnlq~z6oPqUtSD+7kmqk%lF!9w|7j;}y<tIU!RukG3H(L;dB3t9R)!_7tkzV<s<gUU~pz4@mNq"
    "uGngn0+<K^9bTRMW;Ams%iHnlLvY97a%Wgz((rL_%?FX)$J${%doK3p;mOz>LL<Y)B|w&-"
    "^`{7;+$vB1aFE|Y>~=Sg&v~^=wb+BZ>uX_@@nXVje``51poQ&Ta@B3@#{l=jbC4z+5|s4L!!gt$$>UgGns8i2Akp>h7L=%m(NrPCyQD@dvGSRlK@"
    "t-5DHYTg>bEpLsPEaVS1t{PXm0s4$vP&+_Qx0ps+K!t(H~hvEpEvL_DJqHlk@^WmWgqs|w%IiV*d8!Yo~#$94h4Z(N8?jjQ)e0a}VV-"
    ";p@P{<GPVgU0I#xx~T*;buJjAUn~(n-aDAQ38(W-3PJYt|jM=Q_NPtP5!<Nsg@(3h)PnhNtFzfoMD|Zg_%n+kLLci8Zv^^GPT!UjrpQ!h-"
    "?y+c8maOpkEqI9jc!7sSLMM-JI-5(>Eo|C}rC^u*!Ep(U=w}-#bk`4t!hYBBykO?B_IC-LMi;D^_PtW0gTI)26X4mXJI=S!Bz_XWy}<4%3E-"
    "w9XZWQ1ZhXwdiN4d_t(`%MKPGO&2P;0dUC=c=zV3xroaQ!e!2X!X-b3i+-q}FD?_l`<atuwY^3hFiSk6j`}ssox-"
    "}+(vY_oe8bs8LU)39*vcUpOTOWJ-3gxln<qhNTmmpL@GcBodXwh{ka#!1dV8(3!UQ&e^ap&W*XSU4bkiQH`-"
    "qF<xYsXUn%kT#{lPQ#8?f0;LVH4;KeT8noj2QJg2Z%rnaLgs|BfOf<?&c(*=bQ$cY|!0By`0sJh3iTQ*E;3!<vRiG%X?BREd5m)+m^8(B$g8*Xck"
    "P!UGprMQ7*59x+dy+np@Ef(50&;9F?t>4dG>o5=5}s(_Sm0t6NzfU{Gb&W_S9U`6=q_LTY82;~vu!hzyhd+1_w&G$D|H1qz8C{4>dYr+Y_*UKIhy"
    "VP4*xshVmFA%O#6NL6<>9W_#@BBl^%5fbZL1{*Sdard0M_2)XCqX>Z(ToaT<dJwVP$zkQ4BBc3&?bQQR4_Hq#)3*PBO3fHI64}v3r4155Xn{rM(*"
    "f6{a8jq(3KL8XTE2pV6E$dE`k$}s(1Ae(qhm?mDoeklXvrMvN=_xjiht@C}$_~t=mup`qrbhQnt$P6tN#8Ys3R1&k2_`ewBlSdBh0A@9pO{i;<bH"
    "U(`VPN|*Unx6_7>b<Nd&S)tPc<FF>^A~dD!NU&*lKWva9fkj$y`)<rxmwtT703dKJozw7M^H}&a0^1reQz?!Be%?qpAJcqL6-"
    "GOeba!4g68z4!h%p<GkzZC%G@;hP^KaG88w?yc1dDGbOeT5vg)JM^zvF3>eMKAeGtPPTM)WGK<9C{pDng$AeASpoGSefTAE9s@bQ=BWYs3b2R+#_"
    "$e*M6CZB2&-"
    "52RBvr6o4tSy@e|10FO49WV_^y}#uwntsJF1`s@2d+aF4e&${VA$YQ_v8_fwkM=q9=p>7IrviBq;bv}4PB67!8W+ez;sJAKt9TMpbhf8ww=c~Q8}"
    "=|l^z@mH#F9?c17h-"
    "2`Z=$qJ^|eo;h_$Q2XYPR=REyHr<y4q4u9;{3PEnH>3iNjSFBq@<OViUHt3Xt#c!>5fY5CWzOev^P_YiRu%3Qi>%+l+V1oY-"
    "l#u8x2JUR4!KD$J)K^YOL#*7lfZu?*&5MR>H-"
    "ThnDo>P5JKkOi*k!rR!56mO&J`kGFXg2nICX*%s673s_x4~20^!uaL`~>QT5v$mwJxOGM8D>33(5dN{Rlj)<q4OJAc;Qa0AOK)loA*RP2_-"
    "02PSQ<OYJ$?XOC!F{sv^&QlNFIa0@5qMfj?rVs>X>!sn$h-}qOK<3$)@sqs$Ue}ojRi17Vrbpu*5@e5IC{~f9;1PIfE(>Ho;W!nIeY3iRKF)$-"
    "Oe0yMqsk)e*(O-)vM_>X>838l%rm_JG5%Bi}m{d>{zCQh{`GZTv1fkw2)EW7zxOd3V=_nO$=c;G3DjuV$;`uemGoj8Bm^6Z&8!-"
    "#rcX<cnzHO=Sz+Il3AsZuMKE1)yQ7YQdR;n|Gn*n)B9}t*tEERr>2mkjO!~X^z*wD)Zp94kKO8s%L+~bPoHjYa_#82K2BMBnmFesP((hqnO0EufR"
    "0jqY!E#=EnpeOn2-%e;+QDHbS;4*Ab7l8aJt>;p?z$D{3_qf+*UesLTms8ZzuQhE=X}#e$+y-"
    "~j>(fhx+40=P%R*>0?Kfr`1DWxq;uO=>=iqR=Ot^f{vN++4q2`29N=}m2jx*4Z-h-af%lELRT*iXJrSa}L1taBkxjAb0RpSi2{d%tWSuQcAg!@5}"
    "KFkRcL+Fb4j1{^PJmZBfi+2#ebEOZtY*sb0b9$F&bg6JF7hG)`!by3Nd{M!(?M*OD9e9Jo9asH0Fj--EklR@8p^(LGs;<Bgma~V_Kb!9kj5#Y_lJ"
    "ZT#jDJ`;H%_c_3nz#4)4(M0$|If|wEJ__LiB2A#u-Ikd#SLfC)ayNsW7XD3*YKCid}e`)0L}U3mp``GZaqu^e?-"
    "Gc=6VD+$IC5b(N2G+C~)0AXFl2fwNyH3S7Jd%rN(8vh+{vzWS#wJf^2YntE>+J2v+Qx&goCgD6l%Z-jp<!V4>K>vWGmOKP^7-"
    "oRHZK&YN1zT#!{vR(#r3h%j`!V2yIb$ofx23*W5Zi8@jDP!W5-6ZdA#KcA^`&6lDePLpFU%-"
    ")6{TzZg+tpHn;r%;N4{^3vKLhFN6g_bZZQweR0<NY~p*xX(c{L)@b*J}(j+g05j{QQZFmC3ZUW21lGR+iJ7`m=R{uM0OCt+cnBOC!F3>OUhV1-"
    "Na+$NN(TrdkLxp*KX#0N(}u-"
    "dhd?!>tA)lb`Crf(>aoa#lHpX5}5V34}5ofgQX4FyG>tbpnI>V?#Yh@nf}e2J#(T{Q2OBqYs;nObKK#|d@u(3GM21*kf>BvyY3tKZOK4;e1=Rml#"
    "R+P3jXKs=u@6y|D1SS=N9<2wF?l1PX#u7#cF^nJV>Qa~J|msgT7n-"
    "<}kjs)Svvgn!$0!+;mx_JJTH2_xKwhVVRVY%f0u$<1jjF}0YApAj}{k?G6<$0#M9Le8IjN!SaY~@1SuqD#%%UAz?40$e`ghEFgQ{V{i0`)08HZa3"
    "nz21Y)<?DeG8(7)6z>EYW5e_q?`gB&q^RFP!IwtneVY!Wc=l(jO(^K!nO&N|hE$+34n9v)L0o;Q-5-WwSUwgwa9dS=$6&G->a;Xm=N2Fxu3Z-"
    "~OxL$Fth@J_WX4i0yUEb-#!=L^YcvQ4<3BCi1=)@zY;N>m8;wE61<(Eeyv%NAH`7oN7>P-|VYz&9RO%-"
    "$?5Tnquz$)__RGAOnhq}a7yH{b<@1c^v<-"
    "Dnq9}7H)XC)AlOW%#H2MP>cp#wc$ti^>gUlmUafM@9P%XdJEXMh73pj50V{u7=qZHEeqsRAj06{ZKU39l8!y5}D8s2B-"
    "9DpAJ*4;s>&=6?s)n&d~U)V~6ii|Ez@oy7lF$J2CUg|D&*mtuFp8pWfY{-"
    "yO5)CS1bT!Tn`+`u|49`3jkUB?e<%zm@CFj^iBte~@#_)b6WnIx2_a5{-9Hm#y#wHWcl%Ucn|ZP0cg*&Xc6oSZ$(rSBin*}0>-"
    "aTES9#ud7bDIO5^`b1}iVxC0zf6y@{WsZ_NL>Tf)4>{+h%rv&+B|2A2nIlA}Pbprd%`<8DfL-"
    ";XV;VC?qh9M)g*Fd`@)a<FUL)6Iz`0)NjxKO6bswNpI3pZCL4EBa^e5M3Z=`j{J#L1-"
    "nSW@%_&F?gVi#y*z)|RWpQ0{ojV^b1z((?8@(fz^018$;T=F(T5L?0paEgg}X36v$i<nJ9Uu)Y0&AUqNAxC$L1k9YhTFSLZ^OL2QtceZ%oIWV;O#"
    "oaM&I{YI2cCgt{~(+P0nRfE>{@u1P`;Y;B$O>#1e(-"
    "$Lb;FgOf1_2FyW&U)P@T&ZRUi6o98dtxIzF%T_z0r)v`gPt+>=W$Ss`dHp~p$rn%JDTYwQkvX!jo!f%uc<?A`mt>k6}bX?I6<X{JW>%b0t+Rn~@X"
    "?(^1qBACMz5l|ZYlNOT%Z3U)_jr@bzJx|{)EUr7c$WPFsNZvDNRCvY%djvnV5L1xp~t=~Nr)KqsN}4WOcp7K+CW(sl}?4yfZMf-"
    "?%=XVbpxguL^kB-sO?8dWSI$dcU;u3{Q{!;S`_=I2<H=D={zWu__$9(gE+3<xtgvO(_oU%*11~lzl%JlJ}B3Py&mI`DL?Rn!39VnLwmMgp|t{W&f"
    "0#3N{tcGazQhjfh(Jqu)UNK6I|-cN7;6^d8`<_D`b(!j}xQb+7Tk70My1R$&Y&YH#pEUgS|*|Xgjb@br^Mo-"
    "}#`$g&oxSJq@UHCsGG85?wj!K1k(vPD?5*tZ4QOq)d<pplE%dAj!6DUhoZWa1Kz+qY$Z0c(f~=6}4);{kQluSd-"
    "Lv9J7}EC}AhD4F{dDQ==&PzhsUSs>K~wKqSe6dPhcF(VlFZpn3k8EI+%7h)Pb!vkDs$nycP2p!x%jRPQXszlgm0N9gF-YMr2YzOsiu>m;}3YHFLR"
    "_{$MZ%hxlaKCa|6C{@<Hm>f4#9kSC$-"
    "mUg8bpJjZ_fLfSIHAW_@ARQn<r#wej~?2G97qjzoc`&m`*)~$S($v2?<84OeBK>DJ^cn5Sc!l2ugqh)EmIn^>C{S8qgTryId5o!T-i)sp1e-"
    "QdA{w0k{2l;pJb7DY}v(spVyd|5eb`tx9m=k7(?$a?M^gh680C45Dx{>p-"
    "85FoZ{?!go#BaWwvGJ%gzXGVi9Q~M|6hA6E+b%0CT?MQRHNH6fkP1;xS2~GtJ)&hOTFjd?y*YWbWb($zm%@!D};6XJ-UP0?)ie^C3-"
    "!w1ObFP1f*KjI*=lj1p>T#`}ql%t8k3mv=gCO5Q0E-"
    "VUph*RDA5>}Ou9vcK(XMO6+QKX>dX|MF+FAwC(ZuEz7yt+mR2rC3I<+!1vGwBn+JoJTb8DY{jrsy81ZqCDoALi;u4$*|Z5=qwaFGc7yY-"
    "E6NlR^)UOa47tPdUTj)TOpU7RZ`W@o3O^w;fEEcD$~Jk#q431{qmX==P6of*OvhqS2M>g)FanG-MW(!=&_5CN>-"
    "dr;W|2uqT>C?8pRpGb$VV3#!g~A3loKJ4W0pPvk9Qu@we>9ACQ-"
    "k*YJox`r}*m;~wbS?a#Uu!G_+_8**4>hfSGo{rR0Eu#v<=Lgz3r7eK+)olRi3`a@zJ^U8sO9(C?GRUFq0E9mG-"
    "@hNHC%V<IT`v=^yu}lM$MQ7{LlGZ6wUOOJ+QHflgYLHpNLEBg4UD#^_C9o1|?()p^w|K1BRmM=ood6Ey)OSzgK_bvvPRSWIwx`kB0kO6k#q0t|FF"
    "C@=zrH_gRQ5+5;drK|276sjBV_IM27$Tf9pi7ogzca7<M_%terJm`=1r~14!RGZpYKL3zQq}FF~n6PyL;P5K}G#ktWynPGHCjVO3?MMe%$n8t(`e"
    "Hr-PkVth)yL-svifL*4U@E1I?iC%WhlL2wN@K!B$A9f34qJPHV|ujCN@yYP1Qrp@>^7m)mY{|Y-"
    "0F*O#$jdGaHk7sE+5U`B%U7N);obD#3;q1n0K=y25pWg5zSTJc39{NB$;_Lmheqt*d3bnGI@Ib{JOo5u}{m)R|<5`|54BYJfO-"
    "%gTwyZLKONZ@(S*T~+rS~G}%Cm7^bFa&@J$M`D4`5Yr-bnCqh`R#RvP%tq2WrOjj*pX2=|+eL%((J;tZ(6uFnljo`oMkoBktG^`Q`B<#kSx}2$|C"
    "NEwuzDUU>_n5|K?%O%Iqcx@<r+!A#l0c&cr2f?lmo1b%&;{{sJ)P=)LnlfDBBEFI;J7ta<3xp!}8hqnjwRW>>T-"
    "JR;Sfst<HyorH{pzI??5>=Z{v|ctyrvvY=is!hFK?%4AjDuCt5<PXgng*3g(Z}I^wDFiCY~6;`Q8ul@Oe!FD2W{`%&K(V4jub#t1Dj;buKbW{n1v"
    "e>HOi*F_;rD%4S0<Kj}%vLM58pK4j@+bWbsw`@yx|#TKH?B`#$eLQgYY1)b`IcZ5=2_e87+OqO<FrPDm2=S;GBUT6!HAK>Nsp<oO{`dEpA)5R8Xv"
    "uT4KZe@Lka_N@^eOW&6YFZHB)`wL;CUQnLbiQW)~IP`_lQV0aE&~-?n{07gxI$L;#u+a|$8VFpKzXxrDm-"
    ">_Yk2#SIU7{aL+e3^%>AR8ovLE{o(uy&=SvkFQNNh&ob~hd_Vq0dg3bJE0SRzn)5KDi6Q-W<n<C>}-"
    "`I^lfR)e>QHR8z;cGCcP9s)Zkorc}>TNLuC^iupdB(ix9E`)3ch^!TPcp2NhVQsQQDS`b=H-"
    "_<g(uAh&Z(&g?G$Etxr4Av3lnT3L#t~RE@Ba#SJ}Dn}K0(5gOp#10m^vu>-"
    "zLgPo8G1&N{IvM3S65UFC0ikpWyz~^uwML;p9?bTs+JZqFGjrNCAJN*NjK8-"
    "xGFY)UfbbMqqXxiIMEXEBd)1y<x_6V_s9=`+`JeHL4wqShUmXHlU*eN({{+g)l!>MT$dRcu-e7I-"
    "ZE53#K^c{?|~X8C=>9oCA!Dn28iC+Au*KM@0jH(WrY>a%iTiscdUnXDZew-v2PnKm3eNoX}<D{pau|q-"
    "kT}>%vx~5O?v?M%uGUC&DcoCI#?UUoe2bQ(&C^V5$<3y@i1-"
    "9o_LB)U#2eSa^?cd4%V;l7Br!s{f3BlRte&%fp?e;;v$pZw^N3z?ka|5s~0@(pQZufZ9I^k950c_%+WhQh?wb2D@em!5A4h56GD%2IHNy4tIr(cC"
    "Bwi_V1WGC54<7RQB-)jHQyPAm#!y#Ii~yE|wam8@-6Wn*J@+whDyt#^CxzbWL_rtt(J*9}~=V2Q+Q1*oE$|daxE=`xgy!-"
    "%j*t4gG81$NEZcF+)UM^({%DmjaG>#-DmQVae#E`JTjp!_1Nc4>JFl(Ed}*MW*e*hSc!~(Bne9-7FDzPB&aIToij|@>SM+f1_uB&^-"
    "=aW_U<w0*awjjx8;W4TRl6S^-"
    "!53g(wo86*)i>!&CxYUB4b)sT<4DC68{j4ci90~yLDEQjYB*}1OZmEJ<U|DHIUxj~x$DY5*%^IzUdDKs@{Q(bS|f*0nPpqasx$UYK_D5LB@e)gEc"
    "zg!%L_juVoFr~4`ZJ0un5<zlf(^K0Kq?O{e7^T$<og`{B|2CopzRe(OE&%{V;`%II{Hqm^-ZAbHB2NcVLiOaq;X-"
    "*?(hvl!_pj1b0;LlDOH5e_JZw%6Fnt9bJxlw=R^5?JuAJyXe=B(etR07lx+JRkKkkJ{3)6Kf_Y&1SxFGh&#@fyRH6YengO{*FeQ3G_WoqTFJ}Ev*"
    "Au2bbKpxFr99Nii)j0{&?FM`bqkuXzy>yv7z5>UImLMkYb`e2CF|w*(?IpdxV<2AAr{Vqt^*;4S=+_#S@cKn<Zg;Z3QT)=oOnTK5UAdw@S&0~9Lw"
    "eg1n<%S)fpU|0|2p*W^@sSY825bpNci|V`bL4!mBhd5B~GRGpNIUl0Y5UG8uv}iiIdU*L3G}@)PW5&MLRO^sxs3=`JI0X@zK>mujsZu6;+>#Rdl#"
    "s(~5k15S%OY>JFiSQYDrgdDP#$tiSFUdKUo02{|s+-w1V5Hw(ygD2jH}-"
    "pE)}s>G$j9}4(UTJ!5`)ayVZ6n6ZD7LcYZc$*VXKX}a_(|IF9E}i3Ho*6<=7yZ%cg(qvL(Y@Dwv<gtYtXR_oD)zGi&xmaOQqB9=iZeEv^MV+isU1"
    "^j-"
    "O(ptV^PPO#8|yky~EZ=kcd_INuNGqq2ui3z8`a7djGndT(t+t<9@Da1E^xSUsjFZrrNkc{qqTSgUGysEdIzeTqMtu69)osI?x+Bx0VEj4N1}9Am|"
    "K$&Zip#zxj-A3`CDR((5b(S}ijA=oLlOTWa;2f<OD#gm`#)XL15E#+9z99pM|A1u_nb3WP%y@H-"
    "NAtwTR?hX;f5^ZR_yWD6Z(8X@e)I=ICXd++Jg`@1fqoDduV|M|<zW1{~Cu3SbVgF|9Mi)Gu<7*PMwLRP?xc$`~U9oba&3%IEqJ^2xcp8N>7E(qO*"
    "1;uFA4dHjby0~}m4!<bzK-hs>djoN6@9x+Mkn86U0MOVrUpNI~%dakYJe&k(9cLQC;;iV(jeo!jD$-yz^(`G^pko-G=rIhimM&pO-"
    "*kYrL?L}7h?h3ax}=Zwdg8V+h`RDYAmXoDeGvH+)B0Qzr=Ye2>ym4jXvY?ahx0<@#*-"
    "$3Rs0%>D=e&3p6^0Q{D#P`T~u~;#m;o;$61@`{O(qVwgW-cOSN>Eb7Hc75LVlPMesP=1cVDl;SSZt<_rQb^F`Q-"
    "VGy>b=<;TWow(Z64zZ4V40IktP?OLnc*BaOG*G<o=7#TN91#rcLKo33++PadFb93{L)hhC-j91Q9e*I{icKhfY(Z!@i2g_y3NK7N8o=-&^`b1a-"
    "y!-t5iLI=t8BuI7D`bnJG<D7-"
    "V8K}dKWiOAZMAJnacz`!mFoiaKXfy#j}j@luatUbKM5@A1BxeE&X_$AG;`T#a!K7cr8<57?|INc5<T!jw6(WH}_>fLgUcAT%#+z8g)b1jc*fQu?}"
    "@KYCo_ECy019SJI~>?ROUy;wEUg2Z&pSpsz&t0g1%?E29nUmb!TxV6gHPWbYM(0AmB3vvlMa&u0^vqP(el>mG$RB>@cx*1q0Z#sF7w4pygr5@Ov*"
    "jd9NTDCd;zUqsv+jKZ!XSbk3>q9Zn;9$Cxp47qaE?7ApnV?)CRhR&Po#itUpr&Rw5s`c&0It;<L7m;qL(1^>!@hW_j(WB=LUn7JMvq|_q5M>JU37"
    "JFD{UzMC7||<Ooz^M3U5>J~jV+;4C5}NLfFuc~5{rVxafvJre3LL!-#La$9D~FutuBF;b)6{FXC-NG?cZYU$fH8HW$8HF*dOV=PufTWc#;>o<2|<"
    "vsxiH8emuaB@SY3g8q;g%4@T$0tc6ziG0j?Frh@<=nx2*NL1!3w6zm2YUu6M{Au;`P?=)<q6L<2mrTk=w@KyI<?gfuE{fswVs5K(M_Xscw>mA`8&"
    "R4lG(ckR3PUs%#jrh^^4_T?+By5uN#03gW_(efk9*zgD@g(S`D{PRrXR7%paX*nbRPMh$wpTH47)!G^%l#+QnP+}Otxy|>r>bJ$9}+maHRtsgy5l"
    "@Um^zC`k8ynwx=mh7_&WX2Hgmkzup^yvE!gj%ean<H3F>ikA0h9!*1@PLplx6ax}qnWSBcCO+AE0BFMZ;wm5}^-"
    "03aTg$;0RZw($+h(r0#m{PKwUO?7NS=;t$YsmdTq6)wbQ(N{d)+f7GLC}$Vs;0Z5WXTj>!k9mo8<oo8GwdAxG_o*8dTnM1bL0PeK?4E>=HSMk@Y#"
    ";H?CPy+sQYL{T<3|sOS{VL_Ny*1BO#cBKw-$8gGe#Hb;P-"
    "#bZj)Zs!)eqpf=h|&PK~>C!GSsm60ohNudajsV`nRE7YV}~2GQpI@PmWs@)=)YH1wW?^bYK^XT-nq9h#y;K7?{xw!>>udJ{jfNz7{(N>or>&3mUz"
    ";iT;L^alRHnslei3-~drr;Cv*Iichfx4e!HxIPfa`*DNN_mbhJh0E-"
    "k?<M0+3m4*9|EvcLQg*BP`Wfk*WMX@W$^S>yjxe{Fly@p<n_|VoEufm`oq}J{*%@>}lGY@43ug_YGhz=(lPf#ZC-"
    "3fDmgqJVxQ#`8c5NVeK~IGZd+NV{j*}VTbzsYz#EW53bDk3FEJFFIfxQ0-yg=eqJM8RJ7+0Oqv0nfcOz2F>(H5GtU#r*D=+~62_C`FKgU4zl_&-"
    "lQtRDUzq$a<!d1RAVd+{hgsY$4@7{0_SvB!j-"
    "$M{$Of+rDwt<L!bPxW*{eQF^EPXYRcGwc_%F;!~I9{rm1EV?Fbk#M721uD42h`muLkvSn^z%P?z`O%Fp0SbAo|E1|X8QX3Z%H_wF4n)ZER?+lN$="
    "NQB6T(BH6cOv=n)laf&<W9Dy80fg(CHGLP0SmfCrjhe1ui;|NX{myz|?!Jb=qOj6P@j_wm9mYDy(ks(+T_sKasq=FEWuMhvQTfok6AeLyFRUyyAn"
    "Xh#ti4tW$k7TMKEn%st)$OI+E__oQfLqaPlHqRj*V2g|S#T+AHm_dChhb0<v~i(3QE_7-"
    "PrKG}|6qLb!=P?sz^8v?iy(%Rx|z?}160J<i;_?A>gFIH(QRZ7!n!%pT|y!@Q^U7`F4=ZP0eLR{F{>ni`T_jK^7-"
    "qXQK@9E&rKBm*bhy9^Nb=qM(v-"
    "l?4qzV1M9R6*^gFvmga|A<6aL^k_)|!GGM3mwNDAz1M+wjYx4Nx?%fi@H86aW`E8?d*<4Y*;|%08_rln23z*~|Rd-UQr=+Z(nVQ{)l^6v{)K=Ml}"
    "j7igs(I)aM_H0*6qKZS51RkAPvO!H#GuWZDZ+6eag1@#Jc5cTXWbL*0zA8br$-"
    "}6PNN|fE^*9$LR0>o<M8vFoY$T1x6jhJC9W{D=+A2(&;7`AovRvNcMACi9FZT1V2Q<hS;10QN*wyVh?^or8!yu2PCy$gNi;dllFOYBgzbdc5ZKE&"
    "?_wBnZpcH!-#y^QLLxq$+^s`11u82JBlST_Pi=k|5#di)lPce_jP=`KPFdaOSGAuYB()QK8FMQN3tyLwd=9h>_}I~o!F;=%-Wl3=LA-"
    "lCVXFke*8RRv!#sW($W8xRpcDO<bL?4DCJvK9ym)N~<3164*I#_zopDCW_$MR5e)o?Deh{qO`5E+=-YRdrSCJM`h(V<2vhtl2-l6my2--ISfW2Ic"
    "^A^Zpm<wxIe@ZOjEGI^Qqy4A|02;-J+ZTAUU(3E8b0&K2ID3+o8^VqsBPaXA_ZUne<R|HCx}JQyuH57Gf;Df^(-"
    "v=QI}GcR6js!?yM2ze|JO|Ro0lOa>zT}YRg_UnzU3pf(fyZA@D#PV(F#oPEl;&Dh(jy45=F}sxRB77J-sUO`p-33El|20bD?GPINIY{`8sGqk$-"
    "1)XWlwRD5n-=9CTD+rNxMM0y<-4>oK}IpDe0#t|A9}3m8fNH%23njS0vW@<k;(z-"
    "T~hL^;u)#@L*YlG@ZC?IejvrmKTP7+*BBaIIg)d`RQ~ozy;N)nq`X})!VYzKJM$Bz(HEzWOcJ_G{44*1%VYKtu{#)f4>xLndPwOtEIH@`s=z|l1m"
    "O)qACX8ZJ_x-`Z(DXfSk1AGR@VK%k_3aGB`!^H*e}?%aONZ7uY?{8|0<mv{Ux*~-"
    "XQcOdFI+f;?eZtgOKWQN!c<Ajj5owCDs?D7w;<H9ex;iA>Lzx8Z&BsG}<pP5B|Por^Pe9p8H#v=l(iaF7onf9Z-pQ)(xGIRm%yweQ(-"
    "0G5je?CU&DpmrnOKk#stU(&_dlJjBp|@_f&t=;;d#(rlHT2X$}FN(al6pFN1Sy86%UFb_d~=`RG<0h|r_KQGciBFML$R+=qkwI7kbgaRVAh4=-"
    "Xduozym;<?z3%?SdfnEdL^FOsA`i+N!Zlh{|HNOBq8{r`dW!mlnbr}^nXfh1);2`_-"
    "9K`<S0Bou0FaDuvTV_GcFni7OGw<O1ExMir8o3z#;MhS_x8tIwS_Bu!47}Bj+xrLA5B{OgYH0ZmW=ZxQvTAU|OvqLTLNAL#Yu@+ONB3wnw`X{4Fd"
    "Oxm$*uwm<*nSJQGKR1%`TkZD`|e~e#YL(7KBcJbaWA(RSkl8#+&C{Z~|x%-"
    "t#a6k52jM<RX%Spu?$8oJT|DBeYj>(A>rX^|ABhn`S(Lw~JlXcsK}hgE;Ey=jZUFEa<5U;=s}wj&s<Rf}(IS4iLw#QBkW%f15p|cH;+1Auq$E-"
    "?4&pm&qO?PB{jder-m9C&g85)SIF&Ld>Chi=sD-ulk;(UCZB)8*B#^0Po!#7PC8Hp2h{YGnL6<((ew54vVf1=nH&AYm%Rh{Bn6`htRPZ9X<*&zuz"
    "&r-jPg~Nrv==c1A=;vOl!+q~u5j`QotJ@m}PcA<<#ebr-"
    "i`ZGpep%g6K=I_&`fX{5${qU(2#5t6f0bc~YXK~2@ZlJX*IX``mCh5DMk*GLmhvE;`f`J#Mn2&`7oktz+{Qa1M;PEBt_4>>IJLVK$D1-"
    ";H;Qof00U-zG~Q}nM&tqv?-"
    "Rezl}UV8wK`>tajgQLSR_Qo8=%*}g8|9JV;l*%Sb;YSP!!hGfT?{IA$zocj}!MT%X+M6$4l!m&WTz(QSyNN(I{Boh&kba1N^iZL{+5IH^u2_wJ`l"
    "9s1{9{K~yoTO)_H|FPA?ZtVy3(A6GMQ93_DMQWnf-V?hp%Wtw_CXkth)~#InGw~$+MuQ=AFXeD&QyG{z9Y6zZg03K0Lc&Z<hM|;8(h#6W`-"
    "M#Pb{%`1Q5okX>Y%?S%xfyveRT4C+oI{w)<7bgxSszn(5r`<wYmUoO8i>&iErI0P?7cm}wQ%P*xuya;Sv{Bs&_p}lKw7RsB9{06A^!)P=Pni2Zr("
    "OXRz{sx`)9R4=@*-SrRJP!$S(F;iUtsV(+%Cw-"
    "2^s%6nVWmrc6jCxwin&#!@6OYv*+P<D?IL}hL~c|ZBii<Zjis1RLDHnRux<GSUAk69JRCF1*(BGtop_7BD_Yz{35vOsoEC2(iuMqF8Gc>pEkx1He"
    "cXgMJEj-"
    "G%Ay@sie)SzzqO6>DEUaA<o9VR(cu`asT!%Z21n;M+>Zn?x0=q#o>G$zqgF(JilmRvej4#XU`d)qI2F+rUWuM9T7o)BU{wzu{}BBaJlef4${l_yM"
    "(cvx?L1CH99N*?`WnlAuL-Xc+Cv>%EO?n3ml~Ytl537Q1dXzXCEqUkZnpU?G|d)%5umE~q^#sPH8FxtuwnEm5lmG_oq^zP{J4kPQW&VD@3d?U_!|"
    "JJ9Bl{U=2BM$@jE0SIMq9Tf+dH}JZ;6#h5;wCLs5GHj?P4}4L$LUJUl`!^S7yU=muS8c5BnaV}zb~@AVQD__%%R?aUbZW=*i2mjCczsS>jS0TUf`"
    "SJyOv+Ai(Jm|Nd1EC7j>Rp)Pc3pLHfU^S+Y7fK!;(j6YGXRMd%B>alCR=`)Z$8&wK!!lcFnoxV9e;4)uRVQWB`}%-j#+vA%y1-"
    "t#rl~Jj{x=ZZ*C#8wlX+gGLt>bXny9iV*h2?`deGxZhe|6q6L^<?`sYJxja9Nvzmdmc8}yTV%BJl-xc4&3znxIUH=`i!qe;6lfmYg)_2TYr2qQa~"
    "KAqmSbU>e5Qx?xR`UO8~phg`)xBEo@iYUJNZNRIw@hDV9Pv5<!9oQ$f-LwOTS#`eKONJ}7q5E1N!f-"
    "1w1<NRnW$&`1yK5c2_QhcIp%7hhkK_#+!)RI4N>ttvs`ymY;T>~zf7tUgS2t2zJ@O81l2q=Z3R87@)$WUZJ|tGKch`gp{+SB0`@nlsgss>$E}e>d"
    "he^aI{b+ontbhQFo<ZAw(6TQ?$1lMCn8~K~`sl5v(OXYbg-"
    "%n7ew!8>%DH=yPY@^lCWJqkK9I7SXgEvXr}1GOgt_9!oTC8@OS^X1=qrG9+C%me&k<+2a@9BA!x>OmusEf(o<1LRCx?Kpfd66o+|ttb*hRGe;?2i"
    "e)R(vQerLdsILIel_RwQM0vHrSNZ(9BP(y_6ooHkHM^++-lRKaE)y!@BepJ-##ZPXz$4NvIys9i#>L`cbjo!t;n;4ilQ@@F!_1-"
    "_kD;T|4f2d<k7W8+~!TjuRSMLGg)RWB?K+M&<;}GRC+)^$JG0s#SF1GQo>TihjN*ZP0hcv?q!bg;G3+pa_i%7%{j#`WdA&Bl~>q>Hc)6DlgOeYx>"
    "vyBodg2snzPF{)MeZm<sjrOx}W~leP&CY;lEXG3?#Cp|Z7vqP9YT51YUSBWmm17fn(XaoCh^~+cN#AZnlJkrQTRD9TE{W23`U_!x6c1bQ!f0Tcf&"
    "Y6G`=Hd^=5fCof?9#wP^kXTr(k7uY-"
    "8su0XorJ3bj1JrjpLAFV=ys7o4;heZ?;hnB=+Vs@%ux@O;gp0b{%g!6JYO55DTka5(tPVmd)OiTLljzoAuE6uuqImr4{w9$q3*Bke}U2qceXkfNd"
    "{AZq>=?*M^h9=Ghlj*sa)6!r@2;3pP7&2Tn&u3zvg7K~ePi$wF4+}6eg$zi8HTccL2(R*)M>tej&`|4lm=(1Fa_3>Gi*hrxiK%tZqsHF9B*ry0G("
    "=+jBmBf3;lzqDxKLO5qmG#%CRM<#|mbE6=G<7h{fU<7vyqfk`8fpCC5@X8PUZ+kN#+?m1ce>=^!-"
    "!#U#A!C2dpl;idDF#n9d7y~0*mfq@UYAVmn=rE#+9ym0|fK=tfqDB*bxrWKab;eBV7v^0D4Q=buR(~#H)k0<3O&WuG8O5n+{sqXlb=C2|thPxlPJ"
    "3;r9KFl5a9BsbyncM0Jl;^*AA9b*asNM|q<DrHWJ`T@4C6)itwj8f_x~Tn`ctEbnYZO|nV<gG~GMO=gk4PJ;>~UP;B{mUyyj3vM_Bz)b9qn+^}9*"
    "YFc-Hg3TWXW*%UU#%R1`ws4b1r^Pn1br7m>>gPwbek3qz%K%?q>t*wxxz!$RlCT_5W9pXJPFO0efT0?>kxsmGiHYE>NAjE?PL98EqsNI1lPY9y#_"
    "ktZMwnqz+d&h?t=KMTk*rQ^ucyLq2W82b1#6Q9;ieC@D}P!TgF0MIn8u6CC{f6R|vz&Z6IuY230FzE8bP%NQVnJgCe`5<R3;K&BJOYzlaCAUVsqZ"
    "uCJ#nHK+;Z<hs<O{|n8I{1+}s<eU!VtyrTYGanVc>=i7=&{T69qQR&vBwZ>H`#!u;g&r(IjP-nSPUck0FX~%$dU8bn)=B=cSm*!Q1gzDGtd*!%eE"
    "`*PV3y#{Fk<Zw1vkG);?3pmufFy{FBh)DFoL)fR9`Hdq<TJ}^_)cwY6(QuF+1?|$<=x{F&yaLfeDvj^cExpBN?Dbx8s*lR(H(*iM}b+C;wWZJJH)"
    "87?OMm099Pqrv$)peg4Z{{OH8V@OI3eS5h($0<LFfFNVPEISXb#_hbq8d}%4fN}qmi_A^hvSi;SJ`l;vceEK<V{*%vpJ)CFuyr)V$^SOB?PkEo2J"
    "uh{B$?W;hKL=&!q~4ucGUsUz_w4g?o-SR?J^h^9JFjF;>b#QqCG!@PK!MqF7ISk-"
    "o`k@BsI}yok|#aflg~frdHOkT34rSv&y>twPy%($0RRsm^MdDTsQ(2*G4;vW^X716CC|J7@ON>kvpuO?YU%UyQn}fw&pbbWe(Lk3kgynmQs+MX<X"
    "q@UDj<!?Pdx8^Zq9sw<ED7#aidbXQk^E&Ec|jGegcZ)9(CaNpjh~YtY^6Axu@Wn$;}72-"
    "WbPC<Z`%d?ji0`csOn{_ZXMSWl{V=iaiKV?p0;xbN6y~_{EQJO@iEP&WV5AiJJybVIN42;QE&AEtkqofKpihG>T<H{4p+{YMKBs2loionFVQ?fQy"
    "52a^d|bq@@DvMEK_f+_47?`&@1k!8`;wKMF9Iig5=(=W$aZJQeE7fm|nqaw(6cOa*AHI}_fIQ7LR0+qoMaC(#4Ty8z=%!X=g9unoi@hstJA?<Yez"
    "SFhbkF$a~+h7vi{i^&9?PqkqESvuTQ%6$x4nF{q{{kgF=3#qTEP#5BxMU=-"
    "<F1`O4MtmQn@taJoXA*^`5>|cbhESRMs69lza6z3o(m65QuZAB3wM?RMx{XWKOF0OGT*4UpcNcdbL6pKs&x2na_4)8G6@E*pRBvA2@a+EryBKoja"
    "dWN;&!^a2?rH8xcq42nHwscb5cWb^8TSN0VqTOh7%iM!0pOSeG3@JOlrvT5w8`)f`44#j=RsB<diI52;|=o)La91eF?yxa=uFk~rcxWxG0XZ{ZmQ"
    "1ZIW)#>3~=5&L~)#RsnGsoG}cpz!l^J59-{fcc%Gvk-"
    ">Ls{P<xakqM_VaTTwjv;^?BW#a=Pa$bq@>D5YoWV?U9&I+uEqMKcuhvmosuoojOm`cbNP3Y2Ga$VsL8&MJn-"
    "v=~2e+&wy9jplv>4@v^YTYXa)4SVBJT1V*<?G;BQA0jONQ(7;^NaKg}cA`{`jw}}&eKwD$LVt3gB{p^(Q7%f?-m%G~niz-VP#<%t)?SKpG($28XO"
    "@#mA*9Jf;;85>bP(mI_L=L5UEx)|a_PL*E2C1OO(*<&MCVGz<9*9a>chJe33t|BZ%K||bAMJ2G0mg47~Pm;>6JWLMAe5#(mocOW30E?P&z8Ra2#A"
    "TetE=oIn*zt)nvU#k6o2A6)=iQF64J6{qkt8<`S+*OXSZ7NkUK6X_iT4QN|+<y&M}Yi*4XagLOKo2hkbz%bbZ&CYw@`PLpZvo2pAZ#^EUadnGidk"
    "43cAzBqFvPjZQpS$*d5&!sCHr-@hL)t3{aoaUf-4wc5*?K*Dv=yU5{eSEH-FC3R(uviE5=LgzM=6=Sw_{1dCq2l}XvvKAD+>PABKNbCZ&TAlA--P"
    "FH@QnNQXzf?G-=bZ6O|q6e$VR{S+&MzK@%mxf8F>}=vSGCG@wl<33nu<{Fhsab9$4eO9G3{;?NEM!9u7kIWj(wH!f)u|dI-"
    "O(hd+mKwI2Qg!u#~_F$jMNVf_2qoe+-"
    "b;j<9FqK7Z`3HLxaegO*)0DNxL!^sf7Ll55o;W2tRO%LN=|GpE#6ZG)?5T2}ue+%Kq^{^Ad?gdQCnhfC=^>6`%*JAj#2Opn9y6NUj{Fo)j`S82t8"
    "TbWJj+>Q<_st=if%@1JsoeLVyM1q2QNdLt`b{uYLma8x{#)U(Kzv1#-"
    "(;I&7{YNQxK#!SPv8bV$#LJ?25|%N>*p)_RhW>=RwXXyI8!S7f~UzszpE0>CR+}d{A4PpzSeK~K=?fgadRBh4dHj;aWBi)v^iP(@l2JrXwf3A@VA"
    ";aanu0~PZ?Fb1g6e|&uESJ=4jWx->%*8tO)w~2(4-AV69+uk2dkPMos(Yt=d6xXbk@Tr!?*Q$tShbtMav7&u3}Bc5B-"
    "0`5m$PPtChc`=EHBwr;&o^LR_N_C@z<AIwVCZhpK&yY8W&c5>5=+CP?D6RWS-cbE21Nt!ljr>0#u_mA4Q^KRF6%;*=(|8my|ZR0CLv{CQ0Ya^ans"
    "m&g*X%CO=h{1pSe}-"
    "!7q=B*ewZgZxeG^{P?%t<qw>`T;JGB7u85HZ!+hI+cw`C_iMax!eKTfx6pFVP<HZ${r_Q<`p+EcHlXj6VaG}fQ!ZxkP40jE7x%*Eo_N3YJ;p1WH+"
    "l0Qh}4rv<yykFD)_hxP1%R{sQwVHO#vn#bRqckmLaFgcwq+NUHd7pMMaEn&^{Po(>qocJs@871)%zz>J)q&o2H|1+vUvg-7-KA-"
    "1X^q;1j4!o&?tUlM|KZa$?S@IsF?jC(@_!TW*0f&_KdpWB`Y7$)#kc-nZ}0!_|2!@CY7>0d$NJT>;TFx8Z|jX0-"
    ">>=ZP3evA+M@ZMEsn+W*0*SPPxbZY&zz?D?i;QBxB5q|YSD(edg1SDc}Yw0O^n40#<ytpoBPx^`he!Uc0q4^{2iJvbx3dgk0qLK%Gg-"
    "^7AS8^?Nk29-J0*EVZHG!lQduP?Y;50@6miSu8YNQn%1HX7~QA*^Y?1L-}UC-`iB;6;KRN7qeel0hWh?1U$hh#XudJ_SbiqJ-"
    "`WShrKUpjz3@nHd{MsU%ep%jPfu^rZoIJ<{*{(2E!#J|7ruOo=6i5dEMC|$O0)Z}>CJyJOY=GVz_0gezPt&&{i%ZfxclIf(WLoqSsaUxuV~S3exx"
    "`54%2yq*>sHSjAswV@kvZLZ@~Cu_<bqi#4nyV6ZTSmb;6s5ri9X8JYOXYr~J<n*t09HE%xk-"
    "yUuVc{MN?h8>-@7zUsmBzr^h{EQo9U#p8@SNBQ4gId3?ArH$KmrNuD+N)<gfUAdl~yRH;a-sCH*evx-Aq#xHG+m$m~^ttuQXWAQAJlyZDY}aOA*+"
    "fq?FX75{9OhZBJjnHjUwoo4_+Z|OD{C~h$HP6-"
    "vql@P{hoVVd*T<*Qtd&?e@z?3y{9Gp;`xVmT*Lew+8XUW?FM=<9(^$WM9&S{TbkU1&sy!x*n@G*!zY^dd(BO0PA#KnpqBcJr@3b^<sZ5{xaaKU8#"
    "H_xF8`jx$J6zDZsR3M8`)*;5ii}Km0z~@yaxIBV0!e~c3Fy*DU92qMV~*!?br4j|DX2GAS8+?jN{+7rQ0%?sMJ<cf(Bx?Y^`<J#+})j$sj9Yi?Aq"
    "Bk|{{c6+&x+mfFh0f{>!@VzH5xkfaAM!DcIX3Cm-"
    "i5>F8w%!8OD?Cbx{YIf<^Z4W=b_rCe&&70k2_WRzO_q{e6w6BWS_JhQ5eI2fk+uJNuTaQ?0bW@LYUYWh;Pg{SV=b{aJF0V5!qzvn}*`y3pmbbypy"
    "bxW_mogLiA!3$Smu$@E)j3M8EZOd^%n|d#E@hZs_7E*@mNNR55GmyY!n5<0h*kQ<uu9^oNg`NTBqTW{qCTf^_){VYogCaFqJ9!xS4p_HPl>J$65U"
    "ln(c~!*)#?cm^*DrfsYujmsyKI&#36UJ==YHr!nu-TSe$nk3b$)Y^fgw9iqcl$sG0cZ^QWq0OdKvw`+qDf_&<G=6x00bcg~i}@ZogJ?WRb;8e5|#"
    "jpyW^6@2&cINRjb(xdRhG=2{nHvWgrF82A9TIVdcqgp|V<pZYG>^NK!<$2%<+$g&5gBN+MefpGA@}NwC8Em@)v3>95M7&DvoY-"
    "5N^(E7RMErunV|eJPPLW1~GamqhB4-WW6{M!uG-`_549*zENyA9}fbv`DuNYZhbd38L;H+)DZ3OQi!Anqhq845{xTa<O)MmCvIR;!BsTU1Ow-"
    "}Z$tG<Ig1Dit7j^p=qEBK`dXkaOGQUT7vg?1--QVdUi*z}=4S{<jPf+wwW<|NAxCKWca=JnQV{I)I8Zrlr?MbukS9|0Y>-"
    "%{v?pnHS<3>duNh*t)}YX>rz=g(-"
    "8CrEjAljt&N(Y@YY{vMUA@9oie83*q@!mp(BYrRC1XxjnZBfay0R|cs>yk0X+Q%S^+Ydot!kx|$@hiyuu$X3`op?iY54dtIWwv6%@ok#zz(bvwk9"
    "~39dyuI=J>c4~73cLg>&`V+b2Ll-dK}(opINWtOyVKAN+Sviwh5CNTXqc=RKL*L$eLW6m_q|{}?^Kk4Y*@Qi66J9)1HJ*mHFtq(a0HwNoP5}XtVC"
    "aU9a!uZ+JKBg*9Qi{5Xiue)0>Q-oQoN9F+(n9$i)n~nBo7#48H+lZ=+x"
)
FIXES = (
    "c-j@!e^AqP9LMq3$L6onoHmnkc2JtrK&Rn_rZqiGEX<W;sHmfpJ2LcUp<-"
    "cSVPc};9hxNCw4s=&%TUp<W}%^?H##Wnuv?wp;icEgsZeM={o`@4?>?XR=ly<v-"
    "d`AJq?uTTPjLs6x=Q`JNu#kJ{kluz@FN!Ykj~>K9_}eUkCnZp1@}u4jPD~=_LH{Qq-"
    "I$9OG#)SAh}{NP)bLPo!<vZ#j#QqY;jTwJjg=>E@Awm#75;~l4FR}f(Y!7OF?L;<U{;$V#Q0fC`gdJBiJ*Nb5Y>LXueOBQpZTEr?3}&r%E{pzCi3"
    "3r5@9z3{=75X6?(8AJ!S1nI;W-g=Z*$AC{R?3EJRzRdS;S(R3+s7O{|vCfH_6V~`3D8epFzm7-"
    "=YYtV+&c~TKHpB}zOPFd81!fc+sPT$~INUxBSLyc%yBsmuo?@cKib#F<%bEV{^(%@y(y`1mz=;u4qj(qBcV<peghU9nI^B#GlWtFt_ed+WEQU~@G"
    "N+)1eO9{xtHgsJ>OcdcL+KRZ(wfscdM^Y<n>o~KR+}HCN^&6=7W6m$7woUXIZHU{<j35=cxPT~ppRjHV%BXWIcU(^IQMpa(MErJo4$EikgM7q5E@"
    "~0Qo*hycmYwthDd<4b=iCn}5r)N2EVLoEf;h13lI9{0e$=BKb-S6bO7cPtTK7l~?d5&JRAk~ZO7}50Xx-1*2Z#xKfZXo-"
    "l3WgQhhGs7j%w0J8<GwY8=Xi$EQJtrL|T7L$~rFf3Npi(_C4pHB=#xts^?uf&0U_60%(HcEH$DEA;h1fe`vtq^V~I38+pH)nFUlM?I-s9EM2`o-"
    "M_E~g{{Oy9f~e8Yrk?1n!@Dr8{fh9JM~;)2L2#t)FO11n*O8?I3t{c09xVwn_0as-"
    "H3AD4c?cV<ORzu@<eP0x&Fi1|B_>;l#iC%^b>J+*o!g*5dR<jkx_;*%7q_Mc<wREw;1*6YE%qAdUP`ibT?{&?_ML@eMTwpqOrHpg!_%wqXI#+Ahw"
    "TDIx?(A<$aBg!`_e2xQGt)eZVLISy+KX_zR<KMpLl}75!O{<Oj(U#mFCE)QSZ$M%M<CpWWyN>IWIM!}<u%;*6??ki$@;5{FSGE)AoO;YJ}?6Q}|8"
    "Xoq!#Q5k9wLdr;^jZUMh7&D4<5gKiD1wEeRdw5WSN(2&(@}8n!=s^D@>P91?aE+ygr`bE6zM&RT<V;}SGe*v5jp{IXA~7d%?qnm!bF4$o6l#HMDt"
    "W+?$~n`FBB+{f6yv6^sD6n$X0Q(VP#Wvdna<}~hQFysNwbX#;YSN1u+Cu*($NZQ2Du|+E;+$Jk6P#R40aFe&<<Co(K%eh(k#|w^K&76M9~}Ug}l^"
    ")>Lr}Flw9Ck&VJbP_<jZXqZ1Wx8#QC_YNJxbd`L`OLE#$K;A#>3*3y@CM)AeW1R_XUPktMWvP+n~jnuG-JHf=w<b%_=yu~Q9%xE8a@{fBmR$&{Cq"
    "8YbQx0U%Xr%o(EIhxUHo6#_2q7ez(nO*F`CLd>@>ke|k+?~u1nh-^b-)JSuQH#_H?iH(0vy0h6@^0!u(-"
    "+hU`(C3&WTRIVeZi#z)EzJiAEY1f9O8aZix8>~bBAyqAr{&YQ)3i&)MzY@qTm?)`I`3!RmXW}zoFJ|xg*$v<d0T#!ghi=L@i3cGjgA#Kd_zRY-Ij"
    "mbQ1mRnPd3SbejB;c7_^JgaGQ{ILkVeq6wA;YJ?XB*O`6z;EnPbJ_Ha#7`j33aKZ%-yeNSWL4**2ZZZpS!VM1!P=Wx02qOaPE!M&XH@ql-"
    "4*`S_hT2&RCtUErdzYgNe`mTVhzK;Si>!!+6E3*nffpqRAcV->wZmBlH@xs6fFME$BLY3aTExN$7u@i`ivpCuhX8^IA&dzA2W3^DuK"
)
# </made>
