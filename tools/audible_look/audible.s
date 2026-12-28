.intel_syntax noprefix
.text
.global first
first:
# Template slots populated from the input XBE, including all native branches.
loop_start: .space 0xff52d-0xff360
loop_end: .space 0xff651-0xff610
pane: .space 0x1452b2-0x145230
# ESI points into a live record (+20). Footer and header share the club's colour.
mov eax,[esi+0x34]
mov ecx,[esi+0x20]
mov edx,[eax+24]
mov [ecx+24],edx
xor edx,edx
mov [ecx+48],edx
mov [eax+48],edx
# The club's mark in the header, by the pop-ups' own rule. Each side has a material of its own for it.
xor ecx,ecx
cmp esi,0xba318c
setne cl
lea ebx,[eax+512]
jecxz marked
lea ebx,[eax+256]
marked:
mov eax,[0xe60280+ecx*4]
test eax,eax
jz unmarked
mov eax,[eax+28]
unmarked:
sub esp,0x44
mov ecx,esp
mov dword ptr [ecx+16],2
mov [ecx+20],eax
test eax,eax
setnz dl
mov [ecx+64],edx
xor edx,edx
push ebx
call 0x1c0f20
add esp,0x44
mov ecx,[esi]
# While the league strip is up the scorebar stands higher (byte 0xBD7FF1, HUD units). The lower panel makes room.
push -1
call lift
# SCNE 85 joints 1=icon 2=title 3=receiver (O) then UL and LR.
# The viewport clipper changes the two corners in place. Give it private copies.
mov edi,[ecx+20]
lea eax,[edi+0xf0]
xor edx,edx
cmp esi,0xba318c
jne corners
mov edx,eax
add eax,64
corners:
movups xmm0,[eax]
movaps [esp+48],xmm0
movups xmm0,[eax+64]
movaps [esp+96],xmm0
mov [esp+64],edx
call 0x21860
mov edi,[esi]
mov edi,[edi+20]
lea eax,[esp+48]
lea ebx,[esp+96]
lea ecx,[esp+0x74]
mov edx,[esp+64]
push dword ptr [esi+36]
lea esi,[esi+40]
push esi
sub esi,40
push dword ptr [esi+8]
push edx
push dword ptr [ebp+40]
push dword ptr [ebp+36]
push dword ptr [ebp+32]
push dword ptr [ebp+28]
push dword ptr [ebp+24]
push ecx
push dword ptr [ebp+20]
push dword ptr [ebp+12]
push dword ptr [ebp+8]
push dword ptr [esp+80]
lea ecx,[edi+112]
push ecx
push ebx
push eax
lea eax,[edi+176]
call card
mov ecx,[esi]
push 1
call lift
pop edi
pop esi
pop ebx
leave
ret 44

# ECX = the pane's joints. Moves all seven of the lower panel up (-1) and back (+1).
lift:
cmp esi,0xba318c
jne lifted
# Only the new messages on the field (nfl2k5_caption_look) leave the byte to the strip, the same question as in game_ticker.c.
# With the game's own messages it is part of a letter colour, always 255.
cmp dword ptr [0x14f5d0],0xde8
jne lifted
push eax
push edx
mov eax,[ecx+20]
movzx edx,byte ptr [0xbd7ff1]
imul edx,[esp+12]
cvtsi2ss xmm0,edx
mov edx,8
lift_one:
movss xmm1,[eax+52]
addss xmm1,xmm0
movss [eax+52],xmm1
add eax,64
dec edx
jnz lift_one
pop edx
pop eax
lifted:
ret 4

# 144BA0 stack layout. EAX points to the play-name joint, ESI to the pane.
card:
push ebp
mov ebp,esp
and esp,-16
sub esp,0x424
push ebx
push esi
push edi
mov ebx,[ebp+8]
mov edi,eax
# Game camera for at-line contexts 0 and 1
mov eax,[0xe602ec]
movaps xmm0,[eax+16]
movaps [esp+32],xmm0
call 0x144310
fstp dword ptr [esp+28]
# Joint 2 stands at (left + 36, top + 12.5). Rim and tag go under the letters.
call picture_begin
xor eax,eax
cmp dword ptr [ebp+60],0
sete al
fld dword ptr [edi+4]
fadd dword ptr [frame_low+eax*4]
fld dword ptr [edi]
fadd dword ptr [frame_right]
fld dword ptr [edi+4]
fsub dword ptr [frame_up]
fld dword ptr [edi]
fsub dword ptr [frame_left]
sub esp,16
fstp dword ptr [esp]
fstp dword ptr [esp+4]
fstp dword ptr [esp+8]
fstp dword ptr [esp+12]
call rim
add esp,16
# Only explicit flags. Neutral and non-scrimmage plays get no tag.
# At a kickoff the list has no play in any place: the panel stays empty then, as the game's own does.
mov eax,[ebp+32]
xor ebx,ebx
test eax,eax
jz tagged
mov eax,[eax+4]
test eax,0x1000
jnz tagged
mov edx,eax
and edx,0x1c0
jnz defense
mov ebx,offset run_tag
test eax,0x2000
jz tagged
mov ebx,offset pass_tag
jmp tagged
defense:
# The call screen counts what the eleven do, the same words here.
cmp edx,0x40
jne tagged
push [ebp+24]
push [ebp+32]
call coverage
add esp,8
test eax,eax
jz tagged
mov ebx,[tags+eax*4-4]
tagged:
mov [esp+24],ebx
test ebx,ebx
jz no_plate
push [ebx]
push [ebx+4]
sub esp,8
movss xmm0,[edi]
movss xmm1,[edi+4]
cmp dword ptr [ebp+60],0
je tag_right
addss xmm1,[tag_down]
subss xmm0,[tag_back]
jmp tag_set
tag_right:
addss xmm0,[tag_end]
subss xmm0,[ebx+4]
tag_set:
movss [esp],xmm0
movss [esp+4],xmm1
mov eax,[esp]
mov [esp+16+96],eax
mov eax,[esp+4]
mov [esp+16+100],eax
call plate_of
add esp,16
no_plate:
call 0x2ca00
mov edx,0xe6cbc0
cmp dword ptr [esi-12],0
je normal
mov edx,0xe6cbd0
normal:
mov eax,offset heading
call label
xor ebx,ebx
dashes:
mov ecx,0xff5c5f66
cmp bl,[esi-15]
jne dim
mov ecx,0xffffed00
dim:
push 0x40600000
push 0x40b80000
push 0x41a00000
fld dword ptr [edi+4]
fsub dword ptr [half]
push eax
fstp dword ptr [esp]
imul eax,ebx,7
add eax,88
cmp dword ptr [esi-12],0
je short_title
add eax,27
short_title:
push eax
fild dword ptr [esp]
fadd dword ptr [edi]
fstp dword ptr [esp]
call 0x6bbe0
inc ebx
cmp bl,[esi-14]
jb dashes
mov ebx,[esp+24]
test ebx,ebx
jz player
push edi
lea edi,[esp+4+96]
mov eax,[ebx+8]
lea edx,[ebx+12]
call label
pop edi
player:
cmp dword ptr [ebp+60],0
je footer
# Mirror 144C9D, taking the player from the resolved preview including flip.
mov esi,[ebp+32]
test esi,esi
jz footer
mov ecx,esi
call 0x1a8de0
mov edx,[ebp+28]
push eax
push dword ptr [ebp+48]
mov ecx,esi
call 0x163c00
mov ecx,[ebp+36]
mov edx,[ecx+eax*4]
mov eax,[edx+32]
shr eax,3
and eax,127
mov [esp+92],eax
mov ecx,[edx+20]
mov [esp+88],ecx
lea edx,[esp+88]
push edx
mov edx,offset player_format
lea ecx,[esp+0x104]
call 0x4a400
lea edx,[esp+0x100]
mov eax,offset player_plain
test ebx,ebx
jz have_tag
mov eax,offset player_run
cmp ebx,offset run_tag
je have_tag
mov eax,offset player_pass
have_tag:
call label
footer:
# Retain a common typographic baseline in both footer strips.
movups xmm0,[edi]
lea edi,[esp+0x50]
movaps [edi],xmm0
cmp dword ptr [ebp+60],0
jne offense_foot
fld dword ptr [edi+4]
fsub dword ptr [difference]
fstp dword ptr [edi+4]
offense_foot:
mov eax,[ebp+32]
test eax,eax
jz nameless
mov edx,[eax]
mov eax,offset play_name
call label
nameless:
mov eax,[ebp+56]
mov edx,[0xaa2484+eax*4]
mov eax,offset button
call label
mov ebx,[ebp+8]
diagram: .space 0x145202-0x144f00

init:
call 0xff130
mov ecx,[0xba318c]
mov edx,[0xba31d8]
mov dword ptr [ecx+84],0x433a0000
mov dword ptr [edx+84],0x433a0000
ret

# The call screen's rule for the club's band, also for made teams.
plate:
push ecx
call band_color
pop ecx
test eax,eax
jnz colored
call 0x6b5b0
or eax,0xff000000
colored:
ret

# Stack-local text object + transform. Measure original FONT advances before fit.
label:
pushad
mov ebp,esp
and esp,-16
sub esp,0x300
mov ebx,eax
mov esi,edi
lea edi,[esp+0x100]
mov ecx,255
copy:
mov ax,[edx]
test ax,ax
jz done
stosw
add edx,2
loop copy
done:
xor eax,eax
stosw
lea edi,[esp+0x100]
mov ecx,edi
call 0x30f20
mov ecx,esp
call 0x46920
mov ecx,[ebx+16]
call 0xef850
mov edx,eax
mov ecx,esp
call 0x469b0
mov eax,[ebx+8]
mov [esp+32],eax
mov eax,[ebx+12]
mov [esp+100],eax
mov ecx,esp
mov edx,edi
push 0
call 0xf1c90
fstp dword ptr [esp+0xc0]
movss xmm0,[esp+0xc0]
movss xmm1,[ebx]
movss xmm2,[ebx+20]
mulss xmm2,xmm1
movss xmm3,xmm0
mulss xmm3,xmm2
comiss xmm3,[ebx+4]
jbe fit
movss xmm2,[ebx+4]
divss xmm2,xmm0
fit:
lea eax,[esp+128]
mov [esp+96],eax
xorps xmm0,xmm0
movaps [eax],xmm0
movaps [eax+16],xmm0
movaps [eax+32],xmm0
movaps [eax+48],xmm0
movss [eax],xmm2
movss [eax+20],xmm1
mov dword ptr [eax+40],0x3f800000
mov dword ptr [eax+60],0x3f800000
movss xmm0,[esi]
addss xmm0,[ebx+24]
movss [eax+48],xmm0
movss xmm0,[esi+4]
addss xmm0,[ebx+28]
movss [eax+52],xmm0
mov dword ptr [eax+56],0x41800000
mov ecx,esp
mov edx,edi
call 0xf1c70
mov esp,ebp
popad
ret

# Same native primitive path as the play screen, inside the diagram clip only.
field:
pushad
mov ebp,esp
and esp,-16
sub esp,160
mov ecx,esp
call 0x306a0
or dword ptr [esp+112],2
mov dword ptr [esp+116],0x3030302
and dword ptr [esp+120],0xffff8006
or dword ptr [esp+120],0x8006
and dword ptr [esp+96],0xf0efffff
mov eax,esp
push 0
push eax
push 8
xor ecx,ecx
xor edx,edx
call 0x2d2a0
lea edi,[esp+128]
mov esi,-24
yard:
cvtsi2ss xmm0,esi
mulss xmm0,[unit]
addss xmm0,[0xbdfbf8]
movss [edi+8],xmm0
mov eax,esi
cdq
mov ecx,5
idiv ecx
mov ecx,0x5096a6a2
test edx,edx
jne hashes
movss xmm3,[thin]
call line
jmp advance
hashes:
movss xmm2,[left]
call hash
mov ecx,0x5096a6a2
movss xmm2,[right]
call hash
advance:
inc esi
cmp esi,24
jle yard
# A kickoff (0x80 and 0x100, punts and field goals have one of them) has no first down: after a score the game still holds the old mark.
mov ecx,[ebp+8]
mov ecx,[ecx+32]
jecxz downs
mov ecx,[ecx+4]
and ecx,0x180
cmp ecx,0x180
je scrimmage
downs:
mov eax,[0xe602ec]
mov ecx,[eax+4]
dec ecx
cmp ecx,3
ja scrimmage
mov edx,[eax+40]
mov [edi+8],edx
mov ecx,0xebffed00
movss xmm3,[thick]
call line
scrimmage:
mov edx,[0xbdfbf8]
mov [edi+8],edx
mov ecx,0xeb3a8cff
movss xmm3,[thick]
call line
call 0x2ca00
mov esp,ebp
popad
ret
hash:
movss xmm1,[shortline]
movss xmm3,[thin]
jmp quad
line:
movss xmm1,[span]
xorps xmm2,xmm2
quad:
addss xmm2,[0xbdfbf0]
movss xmm0,[edi+8]
subss xmm0,xmm3
movss [edi+12],xmm0
addss xmm0,xmm3
addss xmm0,xmm3
movss [edi+16],xmm0
subss xmm2,xmm1
movss [edi],xmm2
addss xmm2,xmm1
addss xmm2,xmm1
movss [edi+4],xmm2
call 0x2cbe0
.irp pair,0,1,2,3
.if \pair==0 || \pair==3
push dword ptr [edi+12]
.else
push dword ptr [edi+16]
.endif
push 0
.if \pair<2
push dword ptr [edi]
.else
push dword ptr [edi+4]
.endif
call 0x2cb50
.endr
ret
.balign 4
difference: .float 16
unit: .float 91.44
thin: .float 5.5
thick: .float 9
shortline: .float 27
span: .float 2500
left: .float -300
right: .float 300
half: .float 1.75
# From the title's joint to the centres of the rim's corners.
frame_left: .float 32
frame_up: .float 8.5
frame_right: .float 164
frame_low: .float 123.5,107.5
tag_back: .float 28
tag_down: .float 20.8
tag_end: .float 161
# scale, width limit, ARGB, alignment, slot, aspect, dx, dy to glyph top
.macro style name, scale, room, color, align, x, y, font=7, aspect=.78
\name:
.float \scale, \room
.long \color, \align, \font
.float \aspect, \x, \y
.endm
style heading, .675,113,0xfffcfcfc,1,0,-11.475
style play_name,.54,167,0xfffcfcfc,1,-7,106.0
style player_plain,.395,187,0xffced3da,1,-28,14.1
style player_run,.395,150,0xffced3da,1,5,14.1
style player_pass,.395,144,0xffced3da,1,11,14.1
style button,.76,25,0xffffffff,3,-21,106.06,0,1
style dark,.325,30,0xff0e0e10,1,4.5,-5.525
style light,.325,34,0xfffcfcfc,1,4.5,-5.525
style number,.2,8,0xfffcfcfc,3,0,-3.4
# colour, width of the plate, letters
run_tag: .long 0xfffcfcfc
.float 28
.long dark
.short 'R','U','N',0
.balign 4
pass_tag: .long 0xffffed00
.float 34
.long dark
.short 'P','A','S','S',0
.balign 4
blitz_tag: .long 0xffff4038
.float 34
.long light
.short 'B','L','I','T','Z',0
.balign 4
zone_tag: .long 0xff4096ff
.float 34
.long light
.short 'Z','O','N','E',0
.balign 4
man_tag: .long 0xfffcfcfc
.float 31
.long dark
.short 'M','A','N',0
.balign 4
tags: .long zone_tag,man_tag,blitz_tag
player_format: .short '%','s',' ','#','%','d',0

# digits(V *place, short *text), C order: a star's number.
.global digits
digits:
push edi
mov edi,[esp+8]
mov edx,[esp+12]
mov eax,offset number
call label
pop edi
ret
.global hud
hud:
push 0x3dcccccd
push [esp+12]
push [esp+12]
call 0x2cb50
ret
picture_begin:
pushad
mov ebp,esp
and esp,-16
sub esp,128
call solid_begin
mov esp,ebp
popad
ret

# As in playcall_look/look.s. Both hooks run on the private diagram
# only. Keep native routes and icons together for kicks.
art:
 cmp dword ptr [esp+4],0
 je old_art
 mov eax,[esp+8]
 test eax,eax
 jz old_art
 test dword ptr [eax+4],0x1180
 jnz old_art
 test edx,edx
 jz old_art
 pushad
 mov ebp,esp
 and esp,-16
 sub esp,128
 mov ecx,0xbd72e0
 call 0x2ac80
 call solid_begin
 mov ebx,[ebp+8]             # the card's frame
 xor eax,eax
 cmp dword ptr [ebp+48],0
 sete al
 mov eax,[0xe60280+eax*4]
 test eax,eax
 jz 1f
 mov eax,[eax+28]
1:
 push [ebx+36]
 push eax
 push [ebp+48]
 push [ebp+40]
 push [ebp+36]
 push [ebp+20]
 call render
 add esp,24
 push 0
 call figures
 call 0x2ca00
 push 1
 call figures
 mov esp,ebp
 popad
 ret 32
figures:
 push [esp+4]
 push [ebx+36]
 push [ebp+48]
 push [ebp+36]
 push [ebp+20]
 call men
 add esp,20
 ret 4
old_art:
 jmp 0x182700
icons:
 mov eax,[esp+4]
 test eax,eax
 jz old_icons
 test dword ptr [eax+4],0x1180
 jnz old_icons
 cmp dword ptr [ebp+24],0
 je old_icons
 ret 24
old_icons:
 jmp 0x181010
.global point
point:
 xorps xmm0,xmm0
 movlps xmm0,[esp+4]
 xor ecx,ecx
 cmp [0xbdfc14],ecx
 setne cl
 movss xmm1,[scales+ecx*4]
 unpcklps xmm1,xmm1
 mulps xmm0,xmm1
 movss xmm1,[0xbdfbf8]
 mulss xmm1,[0xbd7144]
 movss xmm2,[0xbdfbf0]
 mulss xmm2,[0xbd7120]
 unpcklps xmm2,xmm1
 movlps xmm1,[0xbd7150]
 addps xmm1,xmm2
 addps xmm0,xmm1
 movlps xmm1,[0xbd7280]
 movlps xmm2,[0xbd7290]
 comiss xmm2,xmm1
 jbe 1f
 maxps xmm0,xmm1
 minps xmm0,xmm2
1:
 push 0x3dcccccd
 sub esp,8
 movlps [esp],xmm0
 call 0x2cb50
 ret
.balign 4
.global scales
scales: .float 0.40,0.43

.global ink
ink:
 mov ecx,[esp+4]
 jmp 0x2cbe0
solid_begin:
 lea ecx,[esp+4]
 push ecx
 call 0x306a0
 pop eax
 or dword ptr [eax+112],2
 mov dword ptr [eax+116],0x03030302
 and dword ptr [eax+120],0xffff8006
 or dword ptr [eax+120],0x8006
 and dword ptr [eax+96],0xf0efffff
 push 0
 push eax
 push 8
 xor ecx,ecx
 xor edx,edx
 call 0x2d2a0
 ret
# Camera window measured in centimetres from the live ball.
lens:
 mov eax,[ebp+32]
 test eax,eax
 jz target
 test dword ptr [eax+4],0x1180
 jnz kicks
 mov dword ptr [ecx+0x220],0
 movss xmm0,[esp+44]
 mulss xmm0,[ecx+0x64]
 xorps xmm1,xmm1
 subss xmm1,xmm0
 mov eax,offset play_window
 cmp dword ptr [ebp+44],0
 jne 2f
 add eax,12
2:
 movss xmm0,[eax]
 movss [ecx+0x240],xmm0
 xorps xmm2,xmm2
 subss xmm2,xmm0
 movss [ecx+0x230],xmm2
 movss xmm0,[eax+4]
 movss [ecx+0x234],xmm0
 xorps xmm2,xmm2
 subss xmm2,xmm0
 movss [ecx+0x244],xmm2
 subss xmm1,[eax+8]
 movss [ecx+0x74],xmm1
target:
 jmp 0x2bb00
# At a kick the native camera stays: its width depends on the focal length alone, the window only stretches the height.
# The native one puts a kick return's outer men 225 from the ball, the half panel is 213. The game sets it anew for each drawing.
kicks:
 movss xmm0,[ecx+0x270]
 mulss xmm0,kick_lens
 movss [ecx+0x270],xmm0
 jmp target
.balign 4
kick_lens: .float 0.8333333
# On offense the line stands high enough for a tailback behind the quarterback.
play_window: .float 1060,665,-157, 1060,690,484
.global star_points,plain_square,plain_disc
SHAPES
