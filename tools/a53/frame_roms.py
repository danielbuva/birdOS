#!/usr/bin/env python3
"""Seven authored test cartridges, one per console, for the frame tools.

Each one scrolls, changes colors, bends the picture in the middle of a frame, plays
several channels, moves a sprite with the pad and writes battery RAM when the pad
changes. No third-party code or data. The sources are in frame-roms/, and
frame-roms/build.sh writes DATA after an edit. `frame_roms.py DIR` writes the files.
"""
import base64
from pathlib import Path
import struct
import sys
import zlib

DATA = {
    "gb": (
        "c-muNpbQ*7!U&=FFft5Da5#WuhdX%&xwr*6`nn>7m>HNL#(XyXaNmyW6$8Tumwyv2eyxAtpvcfryN179x#r&-g>Q-s|JIl5)c#vw"
        "$Dr_Ck>LQFK)DX9!f(5V2WocZ4^-^_KTuUP_+Q)J-U?FXpzzhs<AJN4!vjY<<_G`RKj62U{J`ON8G|Cn0TYQIUw<(ic;Ni;=GUW7"
        "*FSIunr2e>!0DO&w*wE{?VddFuv2)z@Bs+*pYglf2|(Cj-f8m<?!Ooh>`-8>d&aN8Rq=}PfFi>J6P@y3Oa~fXF#$RM%mQ@EbqYY{"
        "OZWrTSlh`y5CA$-(C+gCp~?rscC8OYfUXj=TlzrUuI+&&P)Z7DolM08Ss+)=?&AZ+%4gvZlz`&O4-bC42>_E+hhq"
    ),
    "nes": (
        "c-rmHy-EW?5C`zxy~I1?M-o4Rm2M>jEPR7Zqr@QSBcu^irV`5w7?9vZ8$pzS92_`;y)R&s>Pnv=1Pcp6O|;N8L2P`4|Bqo|cW3#}"
        "9zI52m;JV~ZEf2*YMrZ&^7_d@1|4Pk$;X<pxzEueiYKhA>-9*rj)IMVecMl7kCPWEx#Q7wWLueH$z61lHz8I=G;1Rvdq#FRNA4_7"
        "u5*qg#q%U9yhw7!%E~fp+w)z}?l4xIwys9o`f&RsEVs%R<(?A53-lKjt5MYNT;oSBu<(;mpeVR2P-RtjllNFZm?Uuh*<>cxP4ld("
        "tgCL6*jw7uO^<yebxxUBbK1CgL#}gE?pcvsu_oDKkK}+;6zfTsMUrQqq`?8X?hHwer%2K~?Y5QTDbJEv&W^uVyQ$sQh@Jod00000"
        "0000000000000000000000000000000R9z+D%@{;1N6MKZv"
    ),
    "snes": (
        "c-rmV&1(}u7zXfnW)qv*uWj1ev<S`A4-8Zq(WAx9Zd<Ha3_VFv%%MUL6-AVaAWgu95<1zt1d%`vql6wjdJsyyS=qCvP--YzwDtqE"
        "t;7jc=*^p_=eN7F^FHq$-uVmmQDkq)T!|KHeb1C9Nfd~lGokOb%6am)b@_nSDirX4sI=^=w{yotRz}2^B2_8YCwugll=j#2qTbBP"
        "ela!~o6|2HGyj`vltG~^*&t*{$VQ>M<$zFJnvQCb?M}g>T-eEXIx6W}uA?k>wD9uHx+VO*0`Z(J6q5;|-b+g?AB6N)W=Ln*ztLKy"
        "hxwmh5MQuGJ|TL0bwjo3qo|A|`+7B$-d~De{y4c3Etz(eiX>Y_zE!x1qwesOJvE{S*IB=~qM!QlxX6*C0+KoP3AmFFIE5(B1sy#~"
        "ldVT@wo73<#{8e99(z1uyX+nJLq&?U`5i^(@<pP1y`El*%wu{rBDa}qNa89b880%)xr$4J7iom)QA-Ko2A1NFcc(3DnRYJl>Doq9"
        "d2>kb%3DK&U%lwA$G)%r+Sq?(dVF(r`>9#pD(`sV%~ib_tj<K6Q^!*S@r!3#tUKu^eB8KcoaIA-8`PHS3k{l==vv?w-K9CAB(pdf"
        "p#TLJkK8xo?a4581UspVy62)15$UHB=1Dr0Jzbe;x!O>p|Iai`<8b|YcJ|@9`T6Vz0ssI2000000000000000000000000000000"
        "0000000000000000000000000000000000000000008(Wdu(EObRsc65<QFu4MtS^^AGohO#S+luI~=&gN)J(ncqrj(K`"
    ),
    "md": (
        "c-rmKPe>F|90&04jIM6>Xa9-oLD*>xT`6PQ9n1x3XVzW+k&A7A@DQjFn?Z*a4HXvLm7oqCBs>^&a6vj(bP1NQ4$&!sE?puav`(=a"
        "EV>L%@9pejMu+Mk9e$r--kbToH}C!4kAblZKxB87{eW&~x$iu{J%4kXE=GGbX^=OOc>k5C<m+w=_s1iWU-oyLjzqipOHW)Ij7opz"
        "Z|C<8N^)7dECU0-jGI}83>d643?r^>OOPNy3K{qZ1DE$_)}yz=9z+%b`v+{->zZ|55oA?pJABWiC%kmwjiGn%U=`I--a;#ir~F-M"
        "B%RJif2Kwgz-AP@IhCz1cg-1oZ1g|TMD47hWZ1}-H^)9gGUUfAU1%xA3N9Tg+x1YnuL|e_kafW9ov;Q`dQTMCZcV*ASmtY^t>FXD"
        "Mk@+0cuYm|#2651SYqut_b>!Dnh)qGtr45pf0^;UJ$iHr@#pN6_R(#t3$=-2>{e_tgl3)R%g-wZc@5spvS+KP9{Uzp<>!|@vB|zK"
        "Yk9LmKUXF`B-=}Muq)|^s-(TS6#Lnfw6ah+C(pyl>s{q4Wn)I_E0NM1QA0=!LtY=457!AWp86mrtg>BHVM|C34I-N<AS-XigZy7`"
        "y<}~9J$du}II0yNs@V!gO&AN_+zihlhczW<fs#??E4ALMv02M8>=qkxSYiE^I|VNU_VkrSmRY~%9%p+Br7S#&CKh?iMtrP)&E}#s"
        "H^-jx5Gr*(|H)Pxo2;LbmD&_6fE$?*M7B4)hg;#pNyrn*(au1Zpf*R^`&!OpXynp^;gPG0qn2xyam&p+NpVV?5mRE?aocg%aqrOr"
        "7O{kfc<g`ndBwYY!<YYlChs}!m^(7NVJoDkXKl8P&~(TBj&=T?pRR#@*Ss1(f)GLoA%qY@2qA<JLI@#*5JCtcgb+dqA%qY@2qA<J"
        "LI@#*kpJEfS<4V<"
    ),
    "pce": (
        "c-rmIJ4*vW5CGu0ojtROk2~2Eb{V+p{>7CFTBQ+xfsK`o*qAa18!UrtA?dETKOzcOScoW?E>(Qt11;j*Mg0*nU$N}WK4x|guCDW0"
        "H^@J_Du3_l(d^U%?E?h_aUMF=_Q4W{781awjd^TYl_*@aodj`-=MgU32hOip&0|#WY1I2oHG0qpb*Rp=5eyUzQ)~tfVNyQ#%LlKt"
        "M?He$mebmYdQ!e}D(4OQ_&4*G&s<<e;Q)-+=8T4eh_)h1J8r@B%O_q9O+IwmoX5A`7~eF=bqOukJ;DWh!qr22k-+xUQ15H~W~Tsf"
        "4NCRnA~p&jr@$i=oS_mo@5WO;{PTvt)p?^;Sa-!8@&{oxRI~Nn0^$~P0r{UWjg|x2;MVC<QQ6|7X;ik0fG?!H=NfC%IIE)7Y^^}r"
        ";~7%@S4XI-o;f)$Z7BiUOIGI(@-T18cr;aQQ{PxkIo7UTO*>64U=BZbvuq}W5JCtcgb+dqA%qY@2qA<J;@=vNU+%{Y?!N(9KzF?"
    ),
    "sms": (
        "c-rmHze>YU6vy!!(Y6lSf*_8`ss*uhkPcCY(#4{vIEs(pq!nxv|F$~$2#yXy2Nj%>i1-9|tY96?R#3zgX(8UU&VrN6_X7vc?{Yc!"
        "o{!f0%-i$Bh$jB#v*E^PCv(D+u33}rd#6?W<#sFo_*(DZG=!I}_?8N%sx(z<M8%(zPUC61kkh<7eW>Cm^|4Y$^UOr18ydpSrnl;<"
        "%MEyTX24sDMnw}grDNLtepfmr>8Sts$-tIY$)5`brKNH*sZP#&t!gf$We%&l=^w;{rV4?yUhbm}>b=*zSZXJo>KYqbY<$#hT}Q9Y"
        "M<1UpUrA?b?^bUcB3_nGT|^-;MSqEyUaDS3i=^6}Z6o1jC%(q*=6-k(9)?HZapy!-MNOP8p9uf}0000000000000000000000000"
        "000000000000000000000000000000z`t87uIQ`z!op8n{05USoJa"
    ),
    "gba": (
        "c-rli*-vBF9mmi04&JV@jq!$UY<91hee-TGVDJJMFkrLqU{+%=n4~k4KK3E$>sXQcK0;A6ic%?)jM6^zp{lApV_d6?`jDzGRXP&="
        "ousMM|DdXlCF^(3z2}~L@A-W7`&beB3;G}ac|$ROFy;vd;Mn602JH5q|JQX5^|FF~TP#t&Vp%46S&`u}dauHqE|w80mfdu*%tFuq"
        "K+)01cTZ0$e4fK9mKjR8t}m89?r3<pw}0^<(ZBzQ=X?iqeve*OD0Q)XPk-_7<9%#=kEU3rjPE_%>wh@^PdLwo^LOwJhPhbg>F@sY"
        "oDX4*59ybcSLjViCn%O*qqn7>!nx0&-obl4L(eLC7~esCm45cfVBz<DQK8YZM;6p|xF&#FgfR_u4#qO5)c&)_2*Tg^qQZl9K7sWZ"
        "aE^lGSLo}~YxswS`1ozf4D;wGTL~2q^Bw$648%i-;wXFwu^5QO(jk<6;_!dQL_8L9e~RASAvw%pgm~MOotJj|zWbvdA?CL}%b)T7"
        ";=RMqx<}uX?%_Etk{`Ygp^qvQx_d<EdF7sZTVl)b^WT&hP>Xnv9e1$DZyqRp?E5{#-}{;V>(XECFDrNsqTyTYKYW`D(PcJ5s#lq3"
        "kDnTTRr(F=p@9CN@@uFvsIR2olqmY4^h8sSEd56n28xy_m@oeKeJuKUMP!0C?Z2x~_Mbc=`<E4p{<6Y@xs?9>2cG_Uh1*#yM>6n^"
        "nXgJu8O9@(`=ERe$Dhz&m8i_!!&8R)$j*OI{`}%?39l=Hb+vdtjQyFHm3yeq^LLM*K<$O`Yp5^s#qa0;4eIOc+fpKf9vQIi=WzV3"
        "@0Wk72M+%L1{89C{NsM#{T(6qFA$1DzEiUfhZ6^yE0SxBZH``7Fg%@H-8sG}u!J>geXF%+FfbOMTiw{t-cmfNN^7!p_qoU8(@UF2"
        "nH+;Jkk>c2IQsp*vFO~^;d%a=QAO*TEL|M~?$B&%{b2X>k`gI2O@<a{e_$f9JfGe>xnYSFw6dYSb0|198eLf1KfmRPIa*nJL!Z58"
        "GO!rmUCG^M1#FeH#n9yH411H2-GlYQMHN!l$j!~ej!|E7aprLA^0=DG($?DaeH|0y-ucMU=FQn@HC3muHV*YWM?K4l{f*V@Och5b"
        "v$pC7I>P?cY;=3=>RiCp)k)fngI$v&?)li>`ppHcsAmhD{e~9X?2>={B)778B-1kZ_P*g}^UQ*8^yEChbttK0Rtq~_O|6ln&mX=h"
        "q<3o68n&pX*U&Z{U+|1(Z#VY$YLrOaJ=ECH9+?kLo!wlmZA<F8f^J8zv2A8?WHOYwUOkZMxTvaQz+{<C&3VR7^BaeCx>_M?prcja"
        "ygW1EyE@)E+|tOanZ1r~n`tRF?!LM?JK9vzd<J{4$7-01k52?{v)d~wsZ7Xm*;^YHld+JyaB;A{rjqcu!(Em(<6LxdB!7OgmsZw_"
        "S;Kwy_J*bDsi5cbbaz9e5c8;hr@3)C5ea#(&ki>A&DO3#X0@bFw|Q`O?F~g|QzlEt0IC9Z8^F+u*<pr5EOD(ey?1(c6P$|7H?*6("
        "hPgb6YJF|@_;O@&W--~&YIkvj@)~t|=c3>bLv{?1Ar8(C&QQ)h9$PZmdhC4+zD&D$w0(T#o0wT{u{8~K@)=56ak!B`9rMgDC(Mog"
        "P96p94uIhpW``Me3Apu=?X~Ot`Q*r4w9RN5>J}qq&HmnME;AKenvS;_dV54{txCGRa+{q9Kz3RoLn53VoT1}U-@=T!+12Z)W@_Yz"
        "Tj|`%xPNKZ-ZR{2mZ~V8_~K@LFE;N9PIV47w9`spcMc3=m>p(lk?A;9nd`OngV~fj)G;vFXjRlv)n}(yE8B_Xz{Ge*pWarhWi$Ah"
        "+~(2r5@g2#8LGwE!5P|#B)#EISF^sgM$Hml6fReG<BNgGURSrpq^_w#+}rd0wS{PCa%8Zp%~&S^b~nIq0kgvl8#M|Mb$PnCzp<Pc"
        "_4GSCEloPQijluQ*-58n!+u}CqouiCF05u=9v^Nk&OmnhAVc*yJ2*otbMdjjV2`cEpppvMx7p0jYH~UpbYpgyVSyu*sT*1y-7bGP"
        "mQ3#)X7lW7X<b93xo6lj8edpiKf1^vzEq}dvf2B*<G^kU7_xA7aE1oFp-5`;;QZtoRn_WDmNsXvXEL$4xw3tF#TF>)mHPIMA^%h&"
        "GQYZacEb@vc8rjrQOpiA%!=3=X`7*MxMw1;5Z_+eESw1$YP!v0a&?E?$=J;P*6lHmsn*D?&ApB>AFw+Dh60=&oFV6!XD)HLadUOb"
        "qv{pr#)biVD43c)+(}=b2wA#XNsF<+Yhold7u{XUpNqJVop#7j1hc~ok7~6nen+37$u_;@9na)$xAx^KCa<Gwu-O`&^Noei3Y$B$"
        "n#mG&yY#KGB(Tc@LmAEv&QN=7-aU13v$48ID>>rMp?+gaba`ar;`nlHSFYiTs_X*|mg&@pJ9Kireo(7}>^LDqbC?}wxK%F~F#8>?"
        "*5<{TG2i9!#nHO9hL8G(I&Dq!k#TPzpFLculkx@Z;hq-5LLAr?fT0Fw2WQB*5FH)4JwMo8tCNVhgIyi%`uW)@|7|X_x2lziIaIH+"
        "t#L6iHR`!K-QTEJKz0ToLuuT*aSu;5Svm(8RgzlW`oYPyI|S?+fguC4!whfyQ?v8>c4y}hM@%bM_n>!=Ko2)zcVLI8S9danV0b2$"
        ")VFrKSVG9o3S=mVvx76#hxj$x^`mSi=N+G3YO;YlnBb6Y+`DlPPgolVoz;}GUa`M%bvo(+b{1e*joD#_=My8#(H7&tV3&wnC)r(t"
        "-aQ39+>G6U9U|Rbxy()mmKNeIhT$Fo8?v(l8Jfh|!5MP!m@4`HR^jq^%(pmWZ3cJn!66ykyKxVn>K-z+*C;8D`0QqNFES78x`1H~"
        "W``LbOs9e&`+(78snwyXlWXYR3FzUS*d5p*{F7YzXm%;!9k=&2*<@PC&M{<Y7H0=%sFhYTglC1V^iC}44|lu39a3<}CGOq0hmQ<*"
        "nT;w*m57@^-(8!F0=pq#sKV?p!;Qtnq^H-}Zf>ks@TjX(=-nyk;e*&6*dffT<L#~Gnedpe*I{ke$RRs9$j~y*4$hFFPFl^*XOFg5"
        "7UC0u;T~{@8XQ9WPyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2("
        "PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(PyA2(|NrU#e*vonxdi"
    ),
}  # end of DATA


def rom(name, raw=None):
    data = bytearray(zlib.decompress(base64.b85decode(DATA[name])) if raw is None else raw)
    if name == "gb":
        data = data.ljust(32768, b"\xff")
        data[0x14d] = -sum(data[0x134:0x14d]) - 25 & 255
    elif name == "nes":
        data = bytearray(b"NES\x1a\x01\x00\x02" + bytes(9)) + data
    elif name == "snes":
        total = sum(data) & 0xffff
        struct.pack_into("<HH", data, 0x7fdc, total ^ 0xffff, total)
    elif name == "md":
        struct.pack_into(">H", data, 0x18e, sum(struct.unpack(f">{(len(data) - 512) // 2}H", data[512:])) & 0xffff)
    elif name in ("sms", "gba"):    # above 48 KiB a Master System cartridge has a mapper
        data = data.ljust(65536, b"\xff")
    return bytes(data)


FILES = {"gb": "Frame.gb", "nes": "Frame.nes", "snes": "Frame.sfc", "md": "Frame.md",
         "pce": "Frame.pce", "sms": "Frame.sms", "gba": "Frame.gba"}


def write(folder):
    paths = {}
    for name, file in FILES.items():
        paths[name] = Path(folder) / file
        paths[name].write_bytes(rom(name))
    return paths


if __name__ == "__main__":
    Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
    for path in write(sys.argv[1]).values():
        print(path)
