# Falling rain, snow and splashes, one triangle a drop.  v0 = place in the box (-1..1), v3 = four random numbers of the drop (0..1),
# v6 = corner of the triangle around the round dot, halved: (-0.87,-0.5) (0.87,-0.5) (0,1); v6.z = 0
# c27 = O.xyz (drift, in boxes), box width   c28 = box corner xyz, box height   c29 = the streak on the screen, before the division
# c7 = drift time, width in pixels at distance 1, sway in cm, smallest width in pixels   c8 = 2, 23/64, 39/64, 1/near   c6 = colour
ADD r6.x, v3.y, c7.x                      # snow only (rain starts four lines down): sway
EXP r1.y, r6.x
MAD r7.x, r1.y, c8.x, -v0.w
MUL r7.x, r7.x, r7.x
ADD r0.xyz, v0, c27                       # place + drift, in boxes
EXP r2.y, r0.y
ADD r3.x, r0.y, -r2.y                     # which round of the fall
MAD r0.xz, r3.xxxx, c8.yyzz, r0
EXP r1.y, r0.x
MOV r2.x, r1.y ; EXP r1.y, r0.z
MOV r2.z, r1.y                            # r2 = place in the box, 0..1
MAD r4.xyz, r2, c8.x, -v0.w
MUL r4.xyz, r4, r4
DP3 r4.w, r4, r4
ADD r4.w, v0.w, -r4.w                     # fades to nothing at the faces of the box
MUL r5.xz, r2, c27.w
MUL r5.y, r2.y, c28.w
ADD r5.xyz, r5, c28
MAD r5.x, r7.x, c7.z, r5.x
DPH r9.w, r5, c3
DPH r9.x, r5, c0
DPH r9.y, r5, c1
DPH r9.z, r5, c2
MAD r9, c29, v6.y, r9                     # this end of the streak
MUL r11.xy, c29, r9.w ; RCC r1.x, r9.w
MAD r11.xy, -r9, c29.w, r11               # direction of the streak on the screen
MUL r10.z, r1.x, c7.y
MUL r10.z, r10.z, v3.x                    # width in pixels
MUL r9.xyz, r9, r1.x
MUL r10.xy, r11, r11
ADD r10.x, r10.x, r10.y
MAX r10.w, r10.z, c7.w ; RSQ r1.x, r10.x
MUL r11.xy, r11, r1.x ; RCP r1.x, r10.w
MUL r4.w, r4.w, r1.x                      # thinner than a pixel: paler, not broken
MUL r4.w, r4.w, r10.z ; MOV oT0.zw, v6.zzzw
MAD r2.y, r9.w, c8.w, -v0.w
MIN r2.y, r2.y, v0.w
MAX r2.y, r2.y, v6.z                      # nothing right at the lens
MUL r4.w, r4.w, r2.y ; MOV oFog.x, v6.z
MUL r10.w, r10.w, r2.y
MUL r6.xy, r11, v6.y ; RCP r1.x, c8.x
MAD r6.x, -r11.y, v6.x, r6.x
MAD r6.y, r11.x, v6.x, r6.y
MAD r9.xy, r6, r10.w, r9
MOV oPos.xyzw, r9
MUL r4.w, r4.w, v3.w
MOV oD0.xyz, c6
MUL oD0.w, r4.w, c6.w
ADD oT0.xy, v6, r1.x
