"""The coin toss card of v0.10 and v0.10.1, known so that such a disc is brought up to date in place.
Written by tools/espn_popups/previous.py."""
import base64
import hashlib
import zlib

# {the released scene: (this version's, what changes, as a mask)}
SCENES = {
    "adaeb596430811213753c1df36795ecafd48d4e264463dc4e4ba865d3b88fb5a": (       # 16:9
        "93e16a91d6ae4921bbf9e71e26b458f8277ea1f00313372e916a5f9ebe700749",
        "c-rk)eQXp(6o0dOx7#bUy$dZ@LOqIrk>JNss9^ZGYfG=1lpumsFs*#FKuLiL1>_I9+pE@yMi4NDe@KmBRQ^E|jg6%(@{!0#{HP`-m_VT^hpDBC-f_0K<D1*P"
        "Eq7f=<;a2B_cAlTnb|kL_ukBIrw8!Q#F{>M%mn{7$<ozGOfWL4s2V+LB(pU&X*yu3Dw{Ksa$T!*HIgJ<XX<Jc+cU5b7GZhcUJff@C9Fd2x2rz0R$w4A$^8gC"
        "3Xj3#`kawCWA^)Dt#u30ZK6ehOw6nRW+;Se*n~I@GfW@_3ZNA8mx?nfAVLik!*iH}6tJN>VLtYkU_UF|cfq`HwpPM^`!-yq7^Y^XyPt+<VKL-E5$?!Hcmigi"
        "-YQ4cS!(&OiU7m%f0W(gz2*0jd&@ub9-sfUcWE7G`u%yn+PK8>oiO)`&B}W_S-sQbwKgl4-(WSsdTTYz>Sgtom80y{@a17v1ALwdhV`K|qxw@a!K%=#R92s<"
        "SYcP_@<l%)9zpZ*O$tyyK4%XyeEtT*W#nxuz#f=nAHb#dfoI;rXCk%?Pv>Vt4w<>RSIi+>O`GgFq@jk@!(Xa9lU1-0Dq#aGfEscMHiIKT=@h&NR3K(|hRFaV"
        "9sAP*Z_<g_il{ccFD-_t*jn)p=D_>LCfGil%3+B^tlg9*lFyl7zC_1Yo#^=fNbvq8m~U8yWmxVXDXVb~zRT>LKV*A_O5~%DFAW+W)#B0+-h5yZmI;RT;}Y)A"
        "?Zp<;Pc3pEE6Gi5M<_?edXMfrMrq``DZ2(rtjMl&-EeH$D02a1e~=H^0(TMbg*LopTfSX3&qicd60BRpgSQ#D9i?~$beKdFSHSbUsIguDlTya-oU&RzQo06S"
        "_@s5NBuVsU{#{>fAx7NcCfmd@UbQsL`T3mb_=7ooo{coRnIDyY-+3M=&1_$`3>@-!UVNp1<LmPUS<YkTJ^1%;H1ZQIe*BjL82>jv?5E5h^T{+48+-S{FXrkU"
        "oxfoYYZ>Q2kzKQ<RdqS1^|t`mSjOW2{`bBRhw-OetC+{ueYN{=b4l)!-FPyNv*p;&2$%q>Xz?d&xySr~>d&sZQE5Q_?w49-M{;m8H*1r?K9R)_9AlTqJEu!+"
        "Q=NeEH@cbm;xPa$|06b5oY3|;59wPdm0DDPWLF-R$Oc4y=7{(cYVQk`WF&ou+};TPhFXdCDC#*#f_KOAAhoId;NWrpS^R>w|A)@RXI~koeQuogW8#ee<mveA"
        "C&y_Y{r(7CNs)(I>xi65Jf0GT$QIc#vCz{5#7hoX9G>S3Z<xJ&eKPMp<)K6-@{y}eO}5i%i`bJMk2<zhda|hr6bZ*5J$+vrk?UF+N)OM*pbKU%X-wmUhaf~6"
        "MQ<h%1UvFt>nvaw1!|E;A54Z|PzaF&%!B?LeIdS{t51{h1!*PnQ<Z-D;pyM@;(A~K_R<i!mTqP5j$7rB+UU}{R)%nPoI0jH7e*KQjxt_Lb}&S%L@(pT+<}?{"
        "N&_(ZASe5&ud8D@^B`I5?z+5#s~3^Y*V%FQr?rYymfJO><17KT9viErwUVFO$Kn`ryzcUKuE<l_aJE)Q6=9U!-PKVjhI8OMaiv`4^>y~HQFCyy)1S}Die%w@"
        "e|5Y}4sfrfaKBu+v|7~Is@_qgC7+4y7!l^1N-Q=R1<+?EYVI)y;du+duT;yuh8j~iI2R15IS{V(Xt}rHcaix*!2WeV#l7@e9B`d>aIcxYBY3_iD5<MN_B?`$"
        "PA#BCr;4PcJ46}#GNMq%z6T7E*dRtB1v4%-1Z5Qkw?`0JuV}M$4?|)@nl^TO6lL40Blp$vi^X9CI%?I?QXP%+Z}Y1bprckD6&uWI=xVvI)&QLyA~LeAFhHyI"
        "Q+Rt+5sL<$pEyzM`H2_Z;wv)<34$;rbhqPW--n@~Kp;TxXB7E8@I|OWv>6p(9hScVV)Hz?"
    ),
    "6b78ae6ab4d883972b8d37642155b2d4a94ebc19887a99003cb22257d102c1ae": (       # 4:3
        "3ebc0241e9b764dba9625f60f7562541edc19f7f5b1fc8d3083fe66b291b011e",
        "c-rk)eQXp(6o0dO-R)J%-G!DdA6|=qk>JNstY8B4+S02eMMMe}O;MmNl<-lZe8sf8y=oCPf`Bpor)eS(KmHI+Fg7W@BG5#H7)28kHPG6W1J7CouGIE!d~>_E"
        "<=TZ*&K#(HFEjI-nSJw{_hxo(ZUO$DSd)gfnc&|h6LmEb6O4*Tsz$aN$sA2hnhsd1%KD6?Sl9Ks8cDpavvoD{?I~CcOEA4F6~jtc1*=i}C3ViM6c|W}cRmOY"
        "!Nc%~-e)9^LF@g1Ryu{qGS(tM3Px6dILL)^*o@eM5hjobIZ%Z08;w1QAVLM?!%~bvBG^zJun_CZus$(V&xHA*Xsv=eX*-UR4>MAdoD1M-D1a=;!xb3?kHIX|"
        "o5iSnqMH7zBEX3JA7!t2XZgM4&hpQ`!~1{jKQxXb>F(TLEnIB*PMNyJreM)!mhTeX)~4W?Usw*X!CDRr+F71ZI!40$6P5#fngWLTA&XJ&hso9;-IU7m9i=O!"
        "AhkaE9pdc%Y<!da)Q``#hVb})hO_y%tN``=RA~SgNdwQk$)3?{8NMdYfplV)y2W%d)3jMiCof4XA33RRPgcVwD1(i#2r5WBYyo=@rPJ{qP=c7<8Kwb{B&<K$"
        "^9G%QrHE?7`%(eSz|x9$FgxBiHp9-5P>x6xV)aoPOFl=8`C{!~d93}r8sqhgG2e)c$cWrMvZBH<^e(f1;jrxsmwrUv|Db(H`<{ZU8p4|oOvN<W&^|Th^SQOy"
        "2GvLBIgb}+j6R1@3Ac40d+j)-;d4{T97uyj$vo>De|+YcxEx43oDFFLcLDE(HoRs3`fBBT8&NXjVci-Y+)cn$7U31pZW2vg4$t$V#&+czrHtP(y;M0;v<9C0"
        "*fUR-WqKq3p3k=uBkoX<X5tvHnri3%c-DU6zH~mzMjD)K9%X*-4?IxX|9a)KU{@yb;>$T4Uz05;N)|Kk!r#BK$WJu?@h=51{;$5RqijBLrz~W!@4m&K&C@G7"
        "f9+gWGR}ddWbUgw-07Iv-wa&C3g-VefAj@7^nYv7?)hxoS9~8f6=p2ki#y{48;*TOzyQ#o=6`|~dyEgL^Vu^mA`Hmyd$D;=I0iRzvoao}Da?Q17`rm5uKsAt"
        "3<se94NhiWFb?+=`oHC;-6yqm&O-WTO66vCK1ya5rtkuUKXZiV6FAowC`^w38oAwJ{*6^K?Fy><ARgYCz=PbP@`Ihn^=JMI+WH^*GCKRRDD5+%v>z9x|EEqz"
        "XFn}U`^fi4;0p6x)LKoH6ykCf28m);>{D`GjX>O_-fVY0lY2eR&DSLG&Q=#C3Q>++YHYNfwk%;!x?F18Hu>?!MhME-21!W=T8L8ZVJIooI|!YRbCU)OC)^JK"
        "(jdB1h#*MFYppheBns55j6IkDy}d$!)Uz4%U+)X>HC&BF!573slqbsk^u5!+@5k}L4D6*LN)_G4-W{jPA-B-w)gFehH&ty@p9`V$ea9HDIjuK9*Nbk(i?IVW"
        "29)-|*n^znr{2!C7uXCEL|^C6m0XR8Y~GHxGvBWb$}2KDXSJOnz{X>3RkTX>Q)vRWA;<1aZ^z0kl?{8VbW{>TX}-?3Trm^_@5zhBDzCSrdyN`{3myJ!P6^6p"
        "&iiNE4pPtUO5`qIY%dixw)JlZ<z+|3bLbJqo65{L1qE=<Ow`z83_|^8Jea8#dkr-ta&WdcpvFM>txJo&4bMe37Xs23{S?>IZMMS|+Q#jQbKk@BUA?k8N_fq~"
        "D6e%9&1=n*<8KosA4rZs$p`K=L}INNfr1!uv9?!HQSZ($A{&BQFWtwGSZmSRZjB;rJvwq;D!z~(LZBm$j+W~v)xX`ZT7Zr`I?6Zb)zGD4Z<PT$GfZS;TVjAp"
        "^<8*tR5BP1**{UD!TTp#bdytN2oeNgSm>Yjmz@v8K|MV^^lnDs?}5)l1)?pe0P8UQ1?yoy4*"
    ),
}
# the released bytes of the program's parts that changed
PROGRAM = {
    "texts": "52b6d61e01cb8ff6f47e9b352062311f858cfaee401b89316608a937ccf0a776",
}


def renewed(scene):
    """A released coin toss scene as this version draws it."""
    change = zlib.decompress(base64.b85decode(SCENES[hashlib.sha256(scene).hexdigest()][1]))
    return bytes(a ^ b for a, b in zip(scene, change))
