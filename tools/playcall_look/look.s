.intel_syntax noprefix
.code32
.text
# 145307, just after the retail classification. Never touch the audible panes.
pane:
 pushfd
 pushad
 mov edi,[ebp+0x10]
 sub edi,0x14
 cmp edi,0xb70b2c
 je bind
 cmp edi,0xb71840
 jne resume
bind:
 mov ecx,[edi+0x1c]
 call plate
 mov ebx,[esi+0x20]
 mov [ebx+24],eax
 xor edx,edx
 mov [ebx+48],edx
 mov ebx,[edi+0x64]
 mov [ebx+24],eax
 # Consecutive materials team_color, first footer, espn, button_icon.
 mov [ebx+256+48],edx
 add ebx,384
 # Pass a single team of type 2 to the pop-ups' native logo rule.
 sub esp,0x44
 mov ecx,esp
 mov dword ptr [ecx+0x10],2
 mov eax,[edi+0x1c]
 mov [ecx+0x14],eax
 test eax,eax
 setnz dl
 mov [ecx+0x40],edx
 xor edx,edx
 push ebx
 call 0x1c0f20
 add esp,0x44
resume:
 popad
 popfd
 mov ecx,[esi]
 mov edx,[esi+12]
 ret

# AD950 already loops over the entries. Its default is one wide A
# pane. Follow the native index in EDI when two records are supplied.
defensive_list:
 mov ecx,[esp+36]
 mov ecx,[ecx+0x10c]
 cmp dword ptr [ecx+8],2
 jne list_draw
 imul ecx,edi,48
 add ecx,0xb718c8
 mov [esp+4],ecx
 lea ecx,[edi+1]
 mov [esp+16],ecx
 jmp list_draw

# AD790 normally supplies one wide formation (A). When a second
# record is present, feed both through the same mode-2 ABDB0 path,
# using the first two narrow nodes and the list's X and A indices.
formation_list:
 mov ecx,[esp+32]
 mov ecx,[ecx+0x10c]
 cmp dword ptr [ecx+8],2
 jne 1f
 push ecx
 push 1
 push 0
 push 0
 push 0xb70bb4
 call 0xabdb0
 pop ecx
 mov eax,[ecx+60]
 mov dword ptr [esp+4],0xb70be4
list_draw:
1:
 jmp 0xabdb0

# 14547A, after retail resolved all five local XYZs. ABDB0 saved
# the list owner in EBX except in AD850 (owner at caller ESP+16).
# Never change scene anchors, the choice records or the wide A pane.
columns:
 cmp dword ptr [ebp+4],0xabe67
 jne submit
 cmp byte ptr [ebp+24],2
 jne 2f
 cmp esi,0xb70c44
 je submit
 jmp pair
2:
 mov eax,[ebp+60]
 mov edx,[ebp+64]
 cmp edx,0xad9ab
 je 3f
 cmp edx,0xad8a7
 jne 1f
 # Only an offensive play with a receiver line needs the raised
 # title. Keep categories, formations and kicks on the icon axis.
 mov eax,[ebp+20]
 test eax,eax
 jz 3f
 test dword ptr [eax+4],0x11c0
 jnz 3f
 fld dword ptr [esp+88]      # local play-name Y in 145230
 fisub word ptr [title_rise]
 fstp dword ptr [esp+88]
3:
 mov eax,[ebp+100]
 jmp list_count
1:
 cmp edx,0xad70b
 je list_count
 cmp edx,0xadabb
 jne submit
list_count:
 mov eax,[eax+0x10c]
 mov eax,[eax+8]
 cmp eax,2
 ja submit
 je pair
 cmp esi,0xb71958
 je submit
 mov byte ptr [ebp+40],2
 fld dword ptr [third]
 fld dword ptr [third]
 jmp translate
pair:
 cmp byte ptr [ebp+40],1
 jne seam
 fld dword ptr [quarter_third]
 fld dword ptr [quarter_third]
 jmp translate
seam:
 # Only the second pane's divider remains. Restore its animation
 # palette after submission even on a repeated (paused) frame.
 mov eax,[ecx+20]
 push [eax+48]
 fld dword ptr [eax+48]
 fadd dword ptr [half_third]
 fstp dword ptr [eax+48]
 push eax
 call 0x21860
 pop eax
 pop [eax+48]
 fld dword ptr [three_quarters]
 fld dword ptr [quarter_third]
 call shift_column
 ret
translate:
 call shift_column
submit:
 jmp 0x21860
shift_column:
 # ST(0) = extra half-width, ST(1) = translation. Expand the field
 # to the inside edge of the trim and the 0.8-unit divider.
 fadd dword ptr [half_scale]
 fld dword ptr [esp+56]
 fsub st,st(1)
 fstp dword ptr [esp+56]
 fadd dword ptr [esp+104]
 fstp dword ptr [esp+104]
 # Icon, UL, receiver, name, LR in 145230.
 push 104
 pop edx
1:
 cmp edx,72
 jne 2f
 test edi,edi                 # no receiver joint on defense
 jz 3f
2:
 fld dword ptr [esp+edx]
 fadd st,st(1)
 fstp dword ptr [esp+edx]
3:
 sub edx,16
 cmp edx,40
 jae 1b
 fstp st
 ret
coach_column:
 cmp dword ptr [ebp+4],0xabe67
 jne submit
 mov eax,[ecx+8]
 fld dword ptr [esp+36]
 fsub dword ptr [eax]
 mov eax,[ecx+20]
 fstp dword ptr [eax+48]
 jmp submit
title_rise: .short 4
third: .float 205.666667
quarter_third: .float 51.416667
half_third: .float 102.833333
three_quarters: .float 154.25

# AB883 also writes the header colour, after the final pane.
plate:
 push ecx
 call band_color
 pop ecx
 test eax,eax
 jnz 1f
 call 0x6b5b0
 or eax,0xff000000
1:
 ret

# ecx = XYZ of left edge at cap centre, edx = UTF16, eax = style.
# Return rendered width in eax (float bits). Keep the temporary matrix and
# the text object 16-aligned. Never uppercase the game's string in place.
label:
 push ebp
 mov ebp,esp
 push ebx
 push esi
 push edi
 and esp,-16
 sub esp,0x2e0
 mov esi,ecx
 mov ebx,eax
 lea edi,[esp+0xe0]
 mov ecx,255
1:
 mov ax,[edx]
 test ax,ax
 jz 2f
 stosw
 add edx,2
 loop 1b
2:
 xor eax,eax
 stosw
 lea edi,[esp+0xe0]
 mov ecx,edi
 call 0x30f20
 mov ecx,esp
 call 0x46920
 movzx ecx,byte ptr [ebx+13]
 call 0xef850
 mov edx,eax
 mov ecx,esp
 call 0x469b0
 mov eax,[ebx+4]
 mov [esp+32],eax
 movzx eax,byte ptr [ebx+12]
 mov [esp+100],eax
 mov edx,edi
 mov ecx,esp
 push 0
 call 0xf1c90
 mov edx,offset font_size
 cmp byte ptr [ebx+13],0
 jne 3f
 mov edx,offset glyph_size
3:
 fld dword ptr [ebx]
 fmul dword ptr [edx]
 fld st(1)
 fmul st,st(1)
 fild word ptr [ebx+10]
 fcomi st,st(1)
 jae fitted
 fstp st(1)
 fst st(1)
 fdiv st,st(2)
 fxch
 jmp 4f
fitted:
 fstp st(0)
4:
 fstp dword ptr [esp+0xc0]
 lea eax,[esp+128]
 mov [esp+96],eax
 xorps xmm0,xmm0
 movaps [eax],xmm0
 movaps [eax+16],xmm0
 movaps [eax+32],xmm0
 movaps [eax+48],xmm0
 fstp dword ptr [eax]
 fstp st(0)
 fld dword ptr [ebx]
 fst dword ptr [eax+20]
 fmul dword ptr [edx+4]
 fsubr dword ptr [esi+4]
 fstp dword ptr [eax+52]
 fild word ptr [ebx+8]
 fmul dword ptr [half_scale]
 fadd dword ptr [esi]
 fstp dword ptr [eax+48]
 fld1
 fst dword ptr [eax+40]
 fstp dword ptr [eax+60]
 mov edx,[esi+8]
 mov [eax+56],edx
 mov edx,edi
 mov ecx,esp
 call 0xf1c70
 mov eax,[esp+0xc0]
 lea esp,[ebp-12]
 pop edi
 pop esi
 pop ebx
 pop ebp
 ret

# A9F20 callers. The regular helper path supplies inline controller codes.
title:
 push esi
 add esi,48
 mov ecx,esi
 mov edx,[esp+16]
 mov eax,offset heading
 call label
 cmp dword ptr [esp+4],0xab1f6
 jne skip_count
 cmp ebx,0xb70b2c
 jne skip_count
 mov edx,[ebx+76]
 test edx,edx
 jz skip_count
 sub esp,64
 # Widen the personnel template, then increment the three digits
 # in place. Only display ordinary five-skill personnel.
 push eax
 push edi
 lea edi,[esp+24]
 push esi
 mov esi,offset personnel
 push 19
 pop ecx
 xor eax,eax
1:
 lodsb
 stosw
 loop 1b
 pop esi
 mov cl,11
1:
 mov al,[edx+ecx+4]
 and al,31
 sub al,8
 cmp al,3
 ja 3f
 inc ah
 push edx
 movzx edx,al
 inc edx
 cmp edx,3
 jb 2f
 xor edx,edx
2:
 imul edx,14
 inc byte ptr [edi+edx-38]
 pop edx
3:
 loop 1b
 cmp ah,5
 pop edi
 pop eax
 jne no_count
 # EAX to XMM0 through the stack: MOVD with an XMM register is SSE2,
 # which the console's Pentium III does not have.
 push eax
 movss xmm0,[esp]
 pop eax
 addss xmm0,[gap]
 movss [esp+12],xmm0
 addss xmm0,[esi]
 movss [esp],xmm0
 mov eax,[esi+4]
 mov [esp+4],eax
 mov eax,[esi+8]
 mov [esp+8],eax
 mov ecx,esp
 lea edx,[esp+16]
 mov eax,offset count_style
 call label
 push eax
 movss xmm0,[esp]
 pop eax
 addss xmm0,[esp+12]
 push eax
 movss [esp],xmm0
 pop eax
no_count:
 add esp,64
skip_count:
 cmp dword ptr [esp+4],0xab615
 je package_marks
 push eax
 mov eax,[ebx+80]
 test eax,eax
 jz 2f
 call special_type
 jnc 2f
 cmp al,3
 je 2f
 cmp al,4
 je 2f
 pop eax
 pop esi
 ret 12
2:
 pop eax
 lea edx,[ebx+48]
 jmp 1f
package_marks:
 mov edx,0xb70b5c
1:
 call marks
 pop esi
 ret 12
# Round stick viewed from above. Keep the L trigger in its square bezel.
coach:
 mov dword ptr [esp+12],offset coach_words
 jmp bezel
flip:
 # AE497 passes allow_flip=0 to AAD60 in both kick phases.
 mov eax,[0xe602b4]
 dec eax
 cmp eax,1
 ja 1f
 ret 12
1:
 mov dword ptr [esp+12],offset flip_words
bezel:
 pushad
 mov ebp,esp
 and esp,-16
 sub esp,160
 call solid_begin
 lea edi,[esp+128]
 movss xmm0,[esi+48]
 mov ebx,offset bezel_shape
 cmp dword ptr [ebp+44],offset flip_words
 je 1f
 mov ebx,offset square
 subss xmm0,[coach_x]
 jmp 2f
1:
 subss xmm0,[rim_x]
2:
 movss [edi],xmm0
 mov eax,[esi+52]
 mov [edi+4],eax
 mov eax,[esi+56]
 mov [edi+8],eax
 movss xmm0,[rim_outer]
 mov ecx,0xffeef4fa
 mov eax,ebx
 call polygon
 movss xmm0,[rim_inner]
 mov ecx,0xff0a0b0c
 mov eax,ebx
 call polygon
 call 0x2ca00
 mov eax,offset helper_button
 mov edx,offset token_l
 cmp ebx,offset bezel_shape
 jne 3f
 mov edx,offset token_black
 mov eax,offset btn_style
3:
 mov ecx,edi
 call label
 mov esp,ebp
 popad
 mov eax,offset flip_style
 cmp dword ptr [esp+12],offset flip_words
 je helper
 mov eax,offset coach_style
helper:
 lea ecx,[esi+48]
 mov edx,[esp+12]
 call label
 ret 12

# AB230 resolves the left string first. Keep its pointer in the
# caller's unused package argument until the right label is measured.
# The package path has its own renderer and never reaches these hooks.
sub_init:
 mov dword ptr [esp+4+0x14],0
 jmp 0x46920
sub1:
 mov [esp+4+0x14],edx
 ret
sub2:
 push esi
 lea esi,[ecx+16]
 mov ecx,esi
 call sub_edge
 mov edx,[esp+8+0x14]
 test edx,edx
 jz 1f
 # Right alignment. Both prompts share FLIP's animated anchor.
 # Account for the inline icon's 2 units of clear padding and the
 # trailing half-unit of letter spacing at 2 display pixels per unit.
 push eax
 movss xmm0,[esp]
 pop eax
 addss xmm0,[sub_gap]
 movss xmm1,[esi]
 subss xmm1,xmm0
 movss [esi],xmm1
 mov ecx,esi
 call sub_edge
1:
 pop esi
 ret
sub_only:
 mov edx,[esp+0x14]
 test edx,edx
 jz 1f
 lea ecx,[esp+0x20+16]
 movss xmm0,[sub_delta]
 addss xmm0,[ecx]
 movss [ecx],xmm0
 call sub_edge
1:
 jmp 0xab5d8
# At this font size E and T leave two clear texels at the end,
# other substitution labels leave one. Align the ink, not the advance.
sub_edge:
 mov eax,edx
1:
 cmp word ptr [eax],0
 je 3f
 add eax,2
 jmp 1b
3:
 cmp eax,edx
 je 2f
 cmp word ptr [eax-2],69
 je 2f
 cmp word ptr [eax-2],84
 je 2f
 movss xmm0,[ecx]
 subss xmm0,[letter_pad]
 movss [ecx],xmm0
2:
 mov eax,offset sub_right
 jmp label
sub_gap: .float 14.38
letter_pad: .float 0.30
sub_delta: .float 100
package1:
 mov eax,offset pkg_left
 jmp subtext
package2:
 mov eax,offset pkg_right
 jmp subtext
audible:
 mov eax,offset audible_style
subtext:
 add ecx,16
 jmp label

# Shared renderer is also reached by the separate audibles screen. Check
# both the caller and its menu before changing the font or drawing a tag.
menu:
 cmp dword ptr [ebp+4],0x1454dd
 jne other
 mov eax,[ebp]
 mov eax,[eax+16]
 sub eax,20
 cmp eax,0xb70b2c
 je ours
 cmp eax,0xb71840
 je ours
other:
 xor eax,eax
ours:
 test eax,eax
 ret
footer:
 call menu
 jz native_name
 # After retail has formatted the formation name, mark only these
 # local draw frames as compact for the glass, numbers and discs.
 mov ecx,[ebp]
 cmp dword ptr [ecx+4],0xabe67
 jne 1f
 cmp byte ptr [ebp+40],2
 je 2f
 cmp dword ptr [ecx+64],0xad9ab
 jne 1f
2:
 mov ecx,[ecx+68]
 sub ecx,eax
 cmp ecx,280                 # fourth (wide) pane at menu+0x118
 je 1f
 mov byte ptr [ebp+40],5
1:
 cmp dword ptr [eax+100],0
 je no_glass
 mov eax,[ebp+28]
 test eax,eax
 jz 3f
 call special_type
 jb no_glass
3:
 pushad
 mov ebp,esp
 and esp,-16
 add esp,-128
 call solid_begin
 # Same glass grid for wide and narrow windows. Emit a quad per
 # adjacent pair of columns, skipping the right edge of each row.
 mov eax,[ebp+8]
 xor ebx,ebx
 cmp dword ptr [eax+40],2
 sete bl
 xor esi,esi
glass_cell:
 push 4
glass_corner:
 mov eax,[esp]
 movzx eax,byte ptr [glass_order+eax-1]
 add eax,esi
 movzx ecx,byte ptr [opacity+eax]
 shl ecx,24
 or ecx,0x789696
 push eax
 call 0x2cbe0
 pop eax
 mov dl,5
 div dl
 movzx edx,ah
 movzx eax,al
 movsx eax,byte ptr [glass_y+eax]
 push eax
 fild dword ptr [esp]
 fadd dword ptr [edi+4]
 movsx edx,byte ptr [glass_x+edx]
 mov [esp],edx
 fild dword ptr [esp]
 fimul word ptr [glass_scale+ebx*2]
 fiadd word ptr [glass_mid+ebx*2]
 fadd dword ptr [edi]
 pop eax
 call hud_xy
 dec dword ptr [esp]
 jnz glass_corner
 pop eax
 inc esi
 cmp esi,4
 je 1f
 cmp esi,9
 jne 2f
1:
 inc esi
2:
 cmp esi,14
 jb glass_cell
 call 0x2ca00
 mov esp,ebp
 popad
 jmp no_glass
# ST(0), ST(1) = HUD X, Y. The immediate helper pops its arguments.
hud_xy:
 push 0x3dcccccd
 sub esp,8
 fstp dword ptr [esp]
 fstp dword ptr [esp+4]
 call 0x2cb50
 ret
glass_order: .byte 5,6,1,0
glass_x: .byte -102,-46,0,46,102
glass_y: .byte -124,-88,-56,-11
glass_scale: .short 1,3
glass_mid: .short 74,280
opacity: .byte 0,0,0,0,0, 0,25,29,25,0, 0,40,44,40,0, 0,13,20,13,0
no_glass:
 call head
 call menu
 jz native_name
 cmp eax,0xb71840
 jne offense_name
 cmp dword ptr [eax+64],0
 jne offense_name
 pushad
 push [ebp+24]
 push [ebp+32]
 call coverage
 add esp,8
 test eax,eax
 jz untagged
 mov ebx,[badges+eax*4-4]
 sub esp,16
 fld dword ptr [edi]
 fsub dword ptr [name_dx]
 fstp dword ptr [esp]
 fld dword ptr [edi+4]
 fsub dword ptr [badge_dy]
 fstp dword ptr [esp+4]
 mov ecx,[edi+8]
 mov [esp+8],ecx
 mov esi,esp
 mov ecx,[ebx]
 push [ebx+4]
 call badge
 mov eax,offset light_tag
 cmp ebx,offset man
 jne 3f
 mov eax,offset tag
3:
 lea edx,[ebx+8]
 mov ecx,esi
 call label
 add esp,16
untagged:
 popad
offense_name:
 mov ecx,edi
 mov eax,offset pair_style
 cmp byte ptr [ebp+40],5
 je 1f
 mov eax,offset play_style
 cmp dword ptr [ebp+44],0
 jne 4f
 cmp dword ptr [head_state],0
 je 2f
 mov eax,offset def_style
 jmp 2f
4:
 mov eax,offset tall_style
2:
 cmp dword ptr [ebp+40],2
 jne 1f
 mov eax,offset form_style
1:
 call label
 ret 12
native_name:
 jmp 0xf1d50
receiver:
 call menu
 jz native_draw
 cmp dword ptr [eax+64],0
 jne plain_player
 mov eax,[ebp+32]
 mov eax,[eax+4]
 test eax,0x11c0
 jnz plain_player
 pushad
 lea esi,[ecx+16]
 mov edi,edx
 mov ebx,offset run
 mov ecx,0xfffcfcfc
 test eax,0x2000
 jz draw_tag
 mov ebx,offset pass
 mov ecx,0xffffed00
draw_tag:
 push [ebx]
 call badge
 lea edx,[ebx+4]
 mov ecx,esi
 mov eax,offset tag
 call label
 fld dword ptr [esi]
 fadd dword ptr [name_dx]
 fstp dword ptr [esi]
 fld dword ptr [esi+4]
 fadd dword ptr [name_dy]
 fstp dword ptr [esi+4]
 mov edx,edi
 mov ecx,esi
 sub esp,16
 movups xmm0,[tagged]
 movups [esp],xmm0
 mov eax,[0xb70b90]
 test eax,eax
 jz 2f
 mov eax,[eax+24]
 shr eax,2
 and eax,0x003f3f3f
 add eax,0xffc0c0c0
 mov [esp+4],eax             # style colour, before the dx and room words
2:
 mov eax,esp
 call label
 add esp,16
 popad
 ret
badge:
 pushad
 mov ebp,esp
 and esp,-16
 add esp,-128
 call solid_begin
 mov ecx,[ebp+24]
 call 0x2cbe0
 xor ebx,ebx
 # Four vertices per chord. Insets and Y offsets in quarter units.
1:
 mov edi,ebx
 inc edi
 shr edi,1
 mov eax,ebx
 add eax,2
 shr eax,2
 movsx ecx,byte ptr [tag_arc+eax*2+1]
 push ecx
 fild dword ptr [esp]
 fld dword ptr [quarter]
 fmul st(1),st
 fxch
 fadd dword ptr [esi+4]
 movsx ecx,byte ptr [tag_arc+eax*2]
 mov [esp],ecx
 fxch
 fimul dword ptr [esp]
 test edi,1
 jz 2f
 fsubr dword ptr [ebp+36]
2:
 fadd dword ptr [esi]
 pop eax
 call hud_xy
 inc ebx
 cmp ebx,28
 jb 1b
 call 0x2ca00
 mov esp,ebp
 popad
 ret 4
quarter: .float 0.25
tag_arc: .byte 10,-26,5,-25,1,-21,0,-16,0,16,1,21,5,25,10,26
plain_player:
 add ecx,16
 mov eax,offset player_style
 jmp label
button:
 call menu
 jz native_draw
 mov ecx,[ebp+16]
 mov eax,offset btn_style
 jmp label
native_draw:
 jmp 0xf1c70

# Scale, colour, X offset in half-units, width, alignment and font. Controller
# glyphs have square pixels and a shorter baseline than the text font.
.macro style name, scale, room, colour=0xfffcfcfc, align=1, dx=0, font=7
\name:
 .float \scale
 .long \colour
 .short \dx,\room
 .byte \align,\font
.endm
.balign 4
glyph_size: .float 1,12
font_size: .float 0.78,17
style heading,0.7,212
style def_style,0.525,134
style play_style,0.525,168
style form_style,0.625,435
style player_style,0.4,186
style btn_style,0.76,25,0xffffffff,3,0,0
style helper_button,1.02,29,0xffffffff,3,0,0
style flip_style,0.4,54,0xffced3da,2
style coach_style,0.425,125,0xfffcfcfc,2
style sub_right,0.4,65,0xffced3da,2,202
style pkg_left,0.4,76,0xffced3da,1,150
style pkg_right,0.4,70,0xffced3da,1,72
style audible_style,0.5,210,0xfffcfcfc,1,0
token_black: .short 124,82,50,124,0
.set flip_words,0xe67606
coach_words:
 .short 67,79,65,67,72,39,83,32,80,73,67,75,0

# AAFD0 has two independent page indices. Hide both native glyphs.
# The scorebar's call sites inside AAFD0 stay byte-identical.
# The page calls run even when FLIP or the selection is hidden. Use
# the animated root of pane 3 or the wide pane, independent of text.
# Draw two nested strips, each with four tangent points per corner.
# At point i, emit outer and inner, then inner and outer at i+1.
# All offsets follow the animated root of pane 3 or the wide pane.
rim:
 pushad
 mov eax,[esp+36]
 mov edx,[esp+44]
 fld dword ptr [eax]
 fiadd word ptr [rim_left+edx*2]
 xor edx,edx
 cmp dword ptr [esp+40],0xb70b2c
 sete dl
 fld dword ptr [eax+4]
 fsub dword ptr [rim_up+edx*4]
 sub esp,16
 fstp dword ptr [esp+4]
 fstp dword ptr [esp]
 lea edx,[edx+edx+162]
 mov [esp+8],edx
 xor ebp,ebp
rim_pass:
 xor edi,edi
rim_edge:
 xor ebx,ebx
rim_point:
 mov esi,ebx
 shr esi,1
 add esi,edi
 and esi,15
 mov ecx,0xff060608
 test ebp,ebp
 jz 1f
 mov ecx,0xffc2c4c8
 cmp esi,8
 jb 1f
 mov ecx,0xff58595c
1:
 call 0x2cbe0
 mov eax,ebx
 inc eax
 and eax,2
 fld dword ptr [rim_r+ebp+eax*2]
 movsx eax,byte ptr [arc+esi*2+1]
 mov [esp+12],eax
 fld st
 fimul dword ptr [esp+12]
 fadd dword ptr [esp+4]
 cmp esi,8
 jb 2f
 fiadd dword ptr [esp+8]
2:
 movsx eax,byte ptr [arc+esi*2]
 mov [esp+12],eax
 fxch
 fimul dword ptr [esp+12]
 fadd dword ptr [esp]
 lea eax,[esi-4]
 cmp eax,8
 jae 3f
 fiadd word ptr [rim_width]
3:
 call hud_xy
 inc ebx
 cmp ebx,4
 jb rim_point
 inc edi
 cmp edi,16
 jb rim_edge
 add ebp,8
 cmp ebp,16
 jb rim_pass
 add esp,16
 popad
 ret
rim_width: .short 612
rim_left: .short -396,5
rim_up: .float 155.5,171
rim_r: .float 0.04,0.021,0.034,0.025
arc:
 .byte -100,0,-87,-50,-50,-87,0,-100, 0,-100,50,-87,87,-50,100,0
 .byte 100,0,87,50,50,87,0,100, 0,100,-50,87,-87,50,-100,0
panel:
 pushad
 mov ebp,esp
 and esp,-16
 add esp,-128
 call solid_begin
 mov eax,[ebp+28]
 mov eax,[eax+20]
 add eax,48
 push [ebp+40]
 push [ebp+36]
 push eax
 call rim
 add esp,12
 call 0x2ca00
 mov esp,ebp
 popad
pages:
 push ebx
 push edi
 push esi
 mov edi,[esp+16]
 cmp dword ptr [edi+64],0
 jne page_done
 mov esi,eax
 mov ebx,[edi+108]
 or dword ptr [ebx+8],1
 mov ebx,[edi+104]
 or dword ptr [ebx+8],1
 cmp dword ptr [esp+20],0
 je page_done
 mov ecx,[esi+8]
 call 0x23710
 mov ebx,eax
 mov ecx,esi
 call 0x21970
 shl ebx,6
 lea esi,[eax+ebx+48]
 # A special formation is more specific than its parent (e.g. Safety Kick).
 mov edx,[edi+80]
 test edx,edx
 jz 1f
 mov eax,edx
 call special_type
 jc have_category
1:
 mov edx,[edi+76]
 test edx,edx
 jnz have_category
 # AD790 also permits a direct list of formations, with no category
 # selected yet. Its EBX at AD7D0 is the current formation.
 cmp dword ptr [esp+12],0xad9e1
 je 1f
 cmp dword ptr [esp+12],0xad7d5
 jne no_category
1:
 mov edx,[esp+8]
 test edx,edx
 jz no_category
 # E1A80 reads through its result unchecked. On the kick return page the
 # entry is not one of the book's own (E0990, E0830 give 0): keep the plain title.
 mov ecx,[edi+32]
 call 0xe0990
 mov edx,eax
 mov ecx,[edi+32]
 call 0xe0830
 test eax,eax
 jz no_category
 mov edx,[esp+8]
 mov ecx,[edi+32]
 call 0xe1a80
 mov edx,eax
 test edx,edx
 jz no_category
have_category:
 mov edx,[edx]
 test edx,edx
 jnz category
no_category:
 mov edx,0xe67610
category:
 mov ecx,esi
 mov eax,offset heading
 call label
 lea edx,[edi+50]
 movzx ecx,byte ptr [edi+49]
 call page_row
page_done:
 pop esi
 pop edi
 pop ebx
 ret 8

# ESI = XYZ, EAX = measured title width, EDX = current and last bytes
marks:
 movzx ecx,byte ptr [edx+1]
page_row:
 pushad
 sub esp,16
 movzx ebx,byte ptr [edx+1]
 movzx edi,byte ptr [edx]
 push eax
 movss xmm0,[esp]
 pop eax
 addss xmm0,[esi]
 addss xmm0,[gap]
 movss [esp],xmm0
 test ebx,ebx
 jz after_marks
 inc ebx
 movss xmm1,[stop]
 cmp edx,0xb70b2c+50
 je 1f
 cmp edx,0xb71840+50
 jne 2f
1:
 movss xmm1,[form_stop]
2:
 subss xmm1,xmm0
 cvtsi2ss xmm2,ebx
 divss xmm1,xmm2
 minss xmm1,[ten]
 movss [esp+4],xmm1
 movss xmm0,[esi+4]
 subss xmm0,[half_dash]
 movss [esp+8],xmm0
 mulss xmm1,[fill]
 movss [esp+12],xmm1
 xor ebp,ebp
dash:
 mov ecx,0xff5c5f66
 cmp ebp,edi
 jne 1f
 mov ecx,0xffffed00
1:
 push 0x40600000
 push [esp+16]
 push [esi+8]
 push [esp+20]
 push [esp+16]
 call 0x6bbe0
 movss xmm0,[esp]
 addss xmm0,[esp+4]
 movss [esp],xmm0
 inc ebp
 cmp ebp,ebx
 jb dash
after_marks:
 # ECX saved by pushad is the last vertical index. The small pair
 # follows the row even when the horizontal list has a single entry.
 cmp dword ptr [esp+16+24],0
 je 1f
 mov ebp,esp
 and esp,-16
 sub esp,160
 call solid_begin
 lea edi,[esp+128]
 movss xmm0,[ebp]
 addss xmm0,[five]
 movss [edi],xmm0
 mov eax,[esi+4]
 mov [edi+4],eax
 mov eax,offset vertical_pair
 mov ecx,0xffa0a5ab
 movss xmm0,[five]
 call polygon
 call 0x2ca00
 mov esp,ebp
1:
 add esp,16
 popad
 ret
.balign 4
gap: .float 13
stop: .float 423
form_stop: .float 397
vertical_pair: .byte 8, -84,-32,0,-116,84,-32,0,-32, -84,32,0,32,84,32,0,116
ten: .float 10
half_dash: .float 1.75
fill: .float 0.80

badges: .long zone,man,blitz
zone: .long 0xff4096ff
 .float 35
 .short 90,79,78,69,0
man: .long 0xfffcfcfc
 .float 30
 .short 77,65,78,0
blitz: .long 0xffff4038
 .float 36
 .short 66,76,73,84,90,0
badge_dy: .float 122
style light_tag,0.325,28,0xfffcfcfc,1,9
style tag,0.325,26,0xff0e0e10,1,9
style tagged,0.325,121,0xffffced4
style tall_style,0.45,119
personnel: .asciz "0 RB   0 TE   0 WR"
style pair_style,0.45,100
style count_style,0.35,88,0xffa8aeb8
coach_x: .float 99
rim_x: .float 34
rim_outer: .float 8.6
rim_inner: .float 7.55
name_dx: .float 23
name_dy: .float 127.5
run: .float 28
 .short 82,85,78,0
pass: .float 34
 .short 80,65,83,83,0
player_format:
 call menu
 jz old_format
 mov edx,offset surname
 ret
old_format:
 mov edx,0xe7cb8c
 ret
.set surname,0xe71f9e

# Replace only 144BA0's turf pass. Same camera and world units as the
# assignments. One list of untextured quads, cropped by the diagram viewport.
field:
 call menu
 jz turf
 pushad
 mov ebx,ebp
 mov ebp,esp
 and esp,-16
 sub esp,160
 cmp dword ptr [eax+64],0
 jne 1f
 push ebx
 call aim
 pop eax
1:
 call solid_begin
 mov edi,esp
 add edi,128
 push -18
 pop esi
yard_loop:
 cvtsi2ss xmm0,esi
 mulss xmm0,[yard]
 addss xmm0,[0xbdfbf8]
 movss [edi+8],xmm0
 # Drop rows outside the *animated* projection, leaving a pixel of
 # headroom at each boundary. Do this before emitting either hash.
 mulss xmm0,[0xbd7144]
 addss xmm0,[0xbd7154]
 movss xmm1,[0xbd7284]
 subss xmm1,[half_dash]
 comiss xmm0,xmm1
 jb more
 movss xmm1,[0xbd7294]
 addss xmm1,[half_dash]
 comiss xmm0,xmm1
 ja more
 mov eax,esi
 cdq
 push 5
 pop ecx
 idiv ecx
 mov ecx,0x5096a6a2
 test edx,edx
 jnz hashes
 movss xmm1,[span]
 xorps xmm2,xmm2
 movss xmm3,[thin]
 call stripe
 jmp more
hashes:
 # Keep the five-yard lines. FG uses an open field, punts and
 # block fronts retain lighter ticks. Wide formations are unchanged.
 cmp dword ptr [ebx+32],0
 je 1f
 mov eax,[ebx+28]
 test eax,eax
 jz 1f
 call special_type
 jnc 1f
 cmp al,2
 jb 1f
 cmp al,4
 je more
 inc edx
 cmp edx,2
 ja more
1:
 movss xmm2,[hash_left]
 call hash
 movss xmm2,[hash_right]
 call hash
more:
 inc esi
 cmp esi,18
 jle yard_loop
 mov eax,[ebx+28]
 test eax,eax
 jz 1f
 call special_type
 jb field_end
1:
 cmp dword ptr [ebx+44],0
 je blue_line
 mov eax,[0xe602ec]
 test eax,eax
 jz blue_line
 cmp dword ptr [ebx+52],1
 ja blue_line
 mov ecx,[eax+4]
 dec ecx
 cmp ecx,3
 ja blue_line
 mov edx,[eax+40]
 mov [edi+8],edx
 mov ecx,0xebffed00
 call line
blue_line:
 mov edx,[0xbdfbf8]
 mov [edi+8],edx
 mov ecx,0xeb3a8cff
 call line
field_end:
 call 0x2ca00
 mov esp,ebp
 popad
 ret
turf:
 jmp 0x9cfc0
hash:
 mov ecx,0x5096a6a2
 movss xmm1,[hash_width]
 movss xmm3,[thin]
 cmp dword ptr [ebx+32],0
 jne 1f
 mulss xmm1,[hash_factor]
1:
 jmp stripe
line:
 movss xmm1,[span]
 xorps xmm2,xmm2
 movss xmm3,[thick]
 push ecx
 call stripe
 pop ecx
 fld dword ptr [edi+12]
 fsub dword ptr [feather]
 fstp dword ptr [edi+20]
 fld dword ptr [edi+16]
 fadd dword ptr [feather]
 fstp dword ptr [edi+24]
 push ebx
 mov ebx,edi
 call edge
 add ebx,4
 call edge
 pop ebx
 ret
edge:
 push ecx
 and ecx,0xffffff
 or ecx,0xea000000
 call 0x2cbe0
 push [ebx+12]
 push 0
 push [edi]
 call 0x2cb50
 push [ebx+12]
 push 0
 push [edi+4]
 call 0x2cb50
 mov ecx,[esp]
 and ecx,0xffffff
 call 0x2cbe0
 push [ebx+12+8]
 push 0
 push [edi+4]
 call 0x2cb50
 push [ebx+12+8]
 push 0
 push [edi]
 call 0x2cb50
 pop ecx
 ret
stripe:
 # EDI scratch. Width and height expressed as half spans. Always the same
 # distance from the ball, which stands in the middle of the pane.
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
 push [edi+12]
 push 0
 push [edi]
 call 0x2cb50
 push [edi+16]
 push 0
 push [edi]
 call 0x2cb50
 push [edi+16]
 push 0
 push [edi+4]
 call 0x2cb50
 push [edi+12]
 push 0
 push [edi+4]
 call 0x2cb50
 ret
.balign 4
hash_factor: .float 0.4
yard: .float 91.44
span: .float 4200
thin: .float 5.5
thick: .float 9
feather: .float 7.5
hash_width: .float 27
hash_left: .float -300
hash_right: .float 300


# Submit both coordinates together. Same animated camera, ball Z and
# viewport as origin() in diagram.c. No additional state between vertices.
# One gradient quad, two endpoints with their own edge normals. Form
# both coordinates together, then use the same projection as point().
# Reuse endpoints and normals across the reflected halo and core.
.global gold_band
gold_band:
 pushad
 sub esp,48
 mov edi,esp
 lea esi,[esp+84]
 push 8
 pop ecx
 rep movsd
 mov esi,offset bands
 lea ebx,[esi+64]
1:
 lea edi,[esp+32]
 push 4
 pop ecx
 rep movsd
 call band
 cmp esi,ebx
 jb 1b
 add esp,48
 popad
 ret
bands:
 .float 3,15
 .long 0x4affc600,0x00ffd600
 .float -3,-15
 .long 0x4affc600,0x00ffd600
 .float 0,3.6
 .long 0xffffffe2,0xffffb900
 .float 0,-3.6
 .long 0xffffffe2,0xffffb900
.global band
band:
 push ebx
 push esi
 lea ebx,[esp+12]
 xor esi,esi
 mov ecx,[ebx+40]
 call 0x2cbe0
 call section
 mov ecx,[ebx+44]
 call 0x2cbe0
 add ebx,4
 call section
 pop esi
 pop ebx
 ret
section:
 call offset_point
 xor esi,8
 call offset_point
 ret
offset_point:
 # Second pass reverses the edge. EBX advanced only for the width.
 movss xmm0,[ebx+32]
 unpcklps xmm0,xmm0
 movlps xmm1,[esp+esi+36]
 mulps xmm0,xmm1
 movlps xmm1,[esp+esi+20]
 addps xmm0,xmm1
 jmp project
.global point
point:
 xorps xmm0,xmm0
 movlps xmm0,[esp+4]
project:
 movss xmm1,[half_scale]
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
half_scale: .float 0.5

.global ink
ink:
 mov ecx,[esp+4]
 jmp 0x2cbe0
solid_begin:
 lea ecx,[esp+4]
 push ecx
 call 0x306a0
 pop eax
 and dword ptr [eax+96],0xf0efffff
material:
 or dword ptr [eax+112],2
 mov dword ptr [eax+116],0x03030302
 and dword ptr [eax+120],0xffff8006
 or dword ptr [eax+120],0x8006
 push 0
 push eax
 push 8
 xor ecx,ecx
 xor edx,edx
 call 0x2d2a0
 ret
# CF for types 8..13. At special_play return, NZ selects the custom
# kick picture. Z routes scrimmage and fakes through the standard hooks.
# CF then preserves the original trick-play exceptions outside these sets.
special_type:
 mov al,[eax+5]
 and al,63
 sub al,8
 cmp al,6
 ret
special_play:
 call special_type
 jc 4f
 test dword ptr [ecx+4],0x1180
 jz 1f
 xor eax,eax
 stc
 ret
4:
 # Only punts and field goals have fake calls (bit 12).
 cmp al,2
 je 2f
 cmp al,4
 jne 3f
2:
 test byte ptr [ecx+5],0x10
 jnz 1f
3:
 or al,1
 ret
1:
 xor eax,eax
 ret
diagram:
 call menu
 jz old_art
 cmp dword ptr [eax+64],0
 jne old_art
 cmp dword ptr [esp+4],0
 je old_art
 mov eax,[esp+8]
 test eax,eax
 jz old_art
 push ecx
 mov ecx,eax
 mov eax,[esp+8]
 call special_play
 pop ecx
 jc old_art
 jz 1f
 ret 32
1:
 test edx,edx
 jz old_art
 pushad
 mov ebp,esp
 and esp,-16
 add esp,-128
 mov ecx,0xbd72e0
 call 0x2ac80
 call solid_begin
 mov eax,[ebp+8]
 push [eax+36]
 mov eax,[eax]
 mov eax,[eax+16]
 push [eax+8]
 push [ebp+48]
 push [ebp+40]
 push [ebp+36]
 push [ebp+20]
 call render
 add esp,24
 call 0x2ca00
 mov esp,ebp
 popad
 ret 32
old_art:
 jmp 0x182700

# Keep the native target and orientation. Fix world extents independently
# of video mode. ESP+44 at this call is the ball's Z in 144BA0.
lens:
 call menu
 jz target
 mov dword ptr [ecx+0x220],0
 fld dword ptr [esp+44]
 fmul dword ptr [ecx+0x64]
 fchs
 push eax
 mov eax,offset play_window
 cmp dword ptr [ebp+0x20],0
 jne 1f
 mov eax,offset form_window
1:
 cmp dword ptr [esp],0xb70b2c
 lea esp,[esp+4]
 je 2f
 add eax,12
 cmp dword ptr [ebp+32],0
 je 2f
 push eax
 mov eax,[ebp+28]
 test eax,eax
 jz 3f
 call special_type
 jnc 3f
 fld dword ptr [edx+4]
 fsub dword ptr [title_band]
 fstp dword ptr [edx+4]
3:
 pop eax
2:
 # Widen the world by the same ratio as the viewport. Hash spacing,
 # markers and the camera centre stay at the three-play scale.
 fld dword ptr [eax]
 movss xmm0,[edx+16]
 subss xmm0,[edx]
 comiss xmm0,[third]
 jbe 4f
 cmp dword ptr [ebp+32],0
 jne 3f
 comiss xmm0,[wide_form]
 ja 4f
3:
 fld dword ptr [edx+16]
 fsub dword ptr [edx]
 fdiv dword ptr [narrow_field]
 fmulp
4:
 fst dword ptr [ecx+0x240]
 fchs
 fstp dword ptr [ecx+0x230]
 fld dword ptr [eax+4]
 fst dword ptr [ecx+0x234]
 fchs
 fstp dword ptr [ecx+0x244]
 fsub dword ptr [eax+8]
 fstp dword ptr [ecx+0x74]
target:
 jmp 0x2bb00
.balign 4
narrow_field: .float 203.666667
wide_form: .float 400
title_band: .float 18
# Offense: the line of scrimmage stands a little above the middle, so that
# quarterback, fullback and tailback have room behind each other.
play_window: .float 1060,715,-51, 1150,1040,685
form_window: .float 1270,870,-65, 1270,940,420

# Stack per invocation: 11 XY pairs, 11 star limits, count, 11 labels
# (XYZ, style, string pointer, 8 bytes for digits), formation pointer. No shared menu state.
placement_limits:
 jmp prepare
positions:
 jmp markers
icon_pass:
 call menu
 jz regular_icons
 cmp dword ptr [eax+64],0
 jne regular_icons
 test ecx,ecx
 jz regular_icons
 test edx,edx
 jz regular_icons
 push ecx
 mov ecx,[esp+8]
 test ecx,ecx
 jz 1f
 mov eax,edx
 call special_play
1:
 pop ecx
 jz usual
 pushad
 mov ebx,esp
 and esp,-16
 add esp,-128
 call solid_begin
 call menu
 mov eax,[eax+100]
 push [ebp+20]
 push [eax+24]
 push [ebx+40]
 push [ebx+36]
 push [ebx+20]
 call special
 add esp,20
 call 0x2ca00
 mov esp,ebx
 popad
 ret 24
usual:
 push edx
 sub esp,444
 xor eax,eax
 mov [esp+132],eax
 mov eax,esp
 push [esp+456]
 push [esp+456]
 push edx
 push ecx
 push eax
 call prepare
 pop eax
 pop ecx
 pop edx
 add esp,8
submit_men:
 lea eax,[esp+472]
 .irp n,0,4,8,12,16,20
 push [eax-\n]
 .endr
 call 0x181010
icon_return:
 pushad
 lea esi,[esp+168]
 mov edi,[esp+164]
 test edi,edi
 jz labels_done
label_loop:
 mov ecx,esi
 mov eax,[esi+12]
 mov edx,[esi+16]
 call label
 add esi,28
 dec edi
 jnz label_loop
labels_done:
 popad
 add esp,448
 ret 24
regular_icons:
 jmp 0x181010
symbols:
 cmp dword ptr [esp],0x1811bf
 jne retail_icon
 cmp dword ptr [ebp+4],offset icon_return
 jne retail_icon
 test esi,esi
 jz retail_icon
 cmp dword ptr [0xbdfc44],0
 jne retail_icon
 cmp dword ptr [0xbdfbe4],0
 jne icon_ok
retail_icon:
 push ebp
 mov ebp,esp
 and esp,-16
 jmp 0x1650a6
icon_ok:
 pushad
 mov eax,[ebp]
 mov eax,[eax]
 mov eax,[eax+16]
 sub eax,20
 mov ebx,[eax+100]
 mov ebp,esp
 and esp,-16
 sub esp,192
 lea edi,[esp+128]
 mov dword ptr [edi+8],0x3dcccccd
 mov eax,[ebp+20]
 sub eax,8
 cmp eax,4
 setb al
 cmp dword ptr [ebp+20],14
 jb 3f
 mov al,1
3:
 movzx eax,al
 mov [edi+16],eax
 mov eax,[ebx+24]
 mov [edi+20],eax
 xor eax,eax
 mov [edi+24],eax
 mov eax,[ebp+36]
 cmp dword ptr [ebp+44],0
 jne small
 cmp dword ptr [ebp+40],0
 je small
 cmp eax,4
 ja small
 mov eax,[tokens+eax*4]
 mov [edi+24],eax
small:
 mov eax,[ebp+8]
 mov ecx,[0xbdfc5c]
 lea ebx,[eax+ecx*4]
 movlps xmm0,[eax+32+ecx*8]
 mov edx,[ebp+48]
 movss xmm2,[star_size]
 cmp dword ptr [ebp+44],0
 jne 1f
 movss xmm2,[button_size]
 cmp dword ptr [edi+24],0
 jne 2f
 movss xmm2,[mini_size]
 jmp 2f
1:
 test byte ptr [esi+0x53],1
 jnz 2f
 movss xmm2,[outer]
2:
 movss xmm3,[ebx+120]
 movss [edi+36],xmm3
 minss xmm2,xmm3
 unpcklps xmm2,xmm2
 movlps xmm3,[edx+0x250]
 addps xmm3,xmm2
 maxps xmm0,xmm3
 movlps xmm3,[edx+0x260]
 xorps xmm4,xmm4
 movss xmm1,[air]
 unpcklps xmm4,xmm1
 subps xmm3,xmm4
 subps xmm3,xmm2
 minps xmm0,xmm3
 movlps [edi],xmm0
 call solid_begin
 mov ebx,0xff0c1112
 mov eax,[ebp+8]
 mov eax,[eax+476]
 call special_type
 jnc normal_man
 cmp dword ptr [ebp+44],0
 je fake_man
 cmp al,1
 jne normal_man
 # Numbered returns. Slot zero is the deep carrier, one his partner.
 mov eax,[0xbdfc5c]
 test eax,eax
 sete [edi+16]
 jnz partner
 mov ebx,[edi+20]
 jmp normal_man
partner:
 dec eax
 jz disc
 mov eax,offset lineman
 mov ecx,0xff969fa8
 movss xmm0,[ring]
 call polygon
 mov eax,offset lineman
 mov ecx,0xff242529
 movss xmm0,[core]
 call polygon
 jmp number
fake_man:
 test byte ptr [esi+0x53],1
 jnz superstar
 cmp dword ptr [edi+24],0
 jne finish
 mov eax,offset square
 mov ecx,0xff969fa8
 jmp plain_square
normal_man:
 test byte ptr [esi+0x53],1
 jnz superstar
 cmp dword ptr [ebp+44],0
 jne disc
 cmp dword ptr [edi+24],0
 jne finish
 mov eax,offset lineman
 mov ecx,0xff8c939b
 cmp dword ptr [edi+16],0
 je plain_square
 mov eax,offset circle
 mov ecx,0xffeef1f4
 movss xmm0,[five]
 jmp 3f
plain_square:
 movss xmm0,[small_radius]
3:
 call polygon
 jmp finish
# Compact formation preview. At 27 px minimum
# separation the wide formation's 44 px discs cannot fit.
disc:
 mov ebx,offset disc_sizes
 mov eax,[ebp+8]
 mov eax,[eax]
 cmp byte ptr [eax+40],5
 jne 3f
 add ebx,12
3:
 mov ecx,0xff060608
 movss xmm0,[ebx]
 call disk
 mov ecx,0xff797e86
 cmp dword ptr [edi+16],0
 je 1f
 mov ecx,0xfffcfcfc
1:
 movss xmm0,[ebx+4]
 call disk
 mov ecx,0xff242529
 cmp dword ptr [edi+16],0
 je 2f
 mov ecx,[edi+20]
2:
 movss xmm0,[ebx+8]
 call disk
 jmp number
superstar:
 movss xmm0,[star_size]
 cmp dword ptr [edi+16],0
 jne 5f
 movss xmm0,[form_line_star]
5:
 cmp dword ptr [ebp+44],0
 jne 1f
 movss xmm0,[mini_size]
 cmp dword ptr [edi+16],0
 jne 4f
 movss xmm0,[line_star]
4:
 cmp dword ptr [edi+24],0
 je 1f
 movss xmm0,[button_size]
1:
 minss xmm0,[edi+36]
 movss [edi+32],xmm0
 mulss xmm0,[body]
 mov ecx,ebx
 call disk
 movss xmm0,[edi+32]
 mov eax,offset points
 mov ecx,0xfffafbfd
 call polygon
 cmp dword ptr [edi+24],0
 jne finish
number:
 mov eax,[esi+32]
 shr eax,3
 and eax,127
 and dword ptr [edi+44],0
 cmp eax,100
 jb 1f
 mov dword ptr [edi+40],0x300030
 jmp digits
1:
 mov bl,10
 div bl
 add ax,0x3030
 movzx edx,ah
 movzx eax,al
 mov [edi+40],edx
 cmp al,48
 je digits
 mov [edi+40],ax
 mov [edi+42],dx
digits:
 lea eax,[edi+40]
 mov [edi+24],eax
finish:
 call 0x2ca00
 mov edx,[edi+24]
 test edx,edx
 jz done
 mov eax,[ebp+8]
 mov eax,[eax]
 cmp byte ptr [eax+40],5
 je digits_small
 mov eax,offset jersey
 cmp dword ptr [ebp+44],0
 jne print
digits_small:
 mov eax,offset mini
 lea ecx,[edi+40]
 cmp edx,ecx
 je print
 mov eax,offset controller
print:
 mov ecx,[ebp+8]
 mov ebx,[ecx+164]
 inc dword ptr [ecx+164]
 imul ebx,28
 lea ecx,[ecx+ebx+168]
 movups xmm0,[edi]
 movups [ecx],xmm0
 mov [ecx+12],eax
 lea eax,[edi+40]
 cmp edx,eax
 jne queue
 movlps xmm0,[eax]
 movlps [ecx+20],xmm0
 lea edx,[ecx+20]
queue:
 mov [ecx+16],edx
done:
 mov esp,ebp
 popad
 ret 24
# One scratch record for polygon. Keep the specialist at +16, the
# signed lane at +8 and arrow height at +24 (zero means no lane).
special:
 push ebp
 mov ebp,esp
 pushad
 sub esp,32
 mov edi,esp
 mov eax,[ebp+8]
 call special_type
 movzx ebx,al
 mov ecx,[ebp+12]
 fld dword ptr [0xbdfbf0]
 fmul dword ptr [0xbd7120]
 fadd dword ptr [0xbd7150]
 fstp dword ptr [edi+16]
 fld dword ptr [0xbd7294]
 fsub dword ptr [deep_inset]
 fstp dword ptr [edi+20]
 push [ebp+24]
 push [ebp+8]
 push ecx
 push ebx
 call special_lane
 add esp,16
 mov [edi+8],eax
 mov esi,[ebp+12]
 mov edx,[esi]
 mov ecx,148
 test bl,bl
 jnz 2f
 test byte ptr [esi+5],0x10
 jz 3f
 mov cl,70
 jmp 1f
3:
 test edx,edx
 jz 1f
 cmp byte ptr [edx],'S'
 jne 1f
 mov cl,110
 jmp 1f
2:
 cmp bl,1
 je kick_back
 cmp bl,3
 jne 1f
 test byte ptr [esi+6],8
 jz return_height
 mov bl,6                 # punt block
 jmp 1f
kick_back:
 cmp eax,2
 jne return_height
 xor ecx,ecx
 mov [edi+8],ecx
 jmp 1f
return_height:
 mov cl,179
 test edx,edx
 jz 1f
 cmp byte ptr [edx],'O'
 jne 1f
 mov cl,128
1:
 mov [edi+24],ecx
 # Row index 6 is the central return. A punt block has ten rushers.
 mov eax,ebx
 cmp bl,6
 jne 2f
 dec eax
2:
 call is_return
 jne 3f
 cmp dword ptr [edi+8],0
 jne 3f
 mov al,6
3:
 imul eax,22
 .extern rows
 lea esi,[rows+eax]
 movzx eax,byte ptr [row_size+ebx]
 lea eax,[esi+eax*2]
 push eax                 # polygon uses +12 for radius
row_man:
 movsx eax,byte ptr [esi]
 cmp dword ptr [edi+8],0
 jle 1f
 neg eax
1:
 movsx edx,byte ptr [esi+1]
 call at_offset
 mov ecx,0xffb2c2ce
 movss xmm0,[fifteen]
 cmp bl,5
 jb 2f
 cmp bl,6
 je pressure
 mov edx,[ebp+12]
 test byte ptr [edx+6],8
 jnz pressure
 add eax,39
 cmp eax,78
 ja straight
pressure:
 mov eax,offset rush
 mov ecx,0xffff4038
 jmp 4f
2:
 call is_return
 jne straight
 imul edx,[edi+8],46
 cmp eax,edx
 jge 3f
 movss xmm0,[minus_fifteen]
3:
 mov eax,offset cap
 jmp 4f
straight:
 mov eax,offset sprint
4:
 call polygon
 mov eax,offset square
 movss xmm0,[row_radius]
 mov ecx,0xff969fa8
 call polygon
 add esi,2
 cmp esi,[esp]
 jb row_man
 pop eax
 cmp bl,5
 jb specialists
 push -36
 pop esi
1:
 mov eax,esi
 push -54
 pop edx
 call at_offset
 mov eax,offset square
 movss xmm0,[row_radius]
 mov ecx,0x7096a6a2
 call polygon
 add esi,12
 cmp esi,36
 jle 1b
 mov esi,offset fg_target
 cmp bl,5
 je 2f
 add esi,punt_target-fg_target
2:
 call group
 jmp special_done
specialists:
 cmp bl,1
 jne 1f
 mov esi,offset partner_r
 cmp dword ptr [edi+8],0
 jle 2f
 add esi,partner_l-partner_r
 jmp 2f
1:
 cmp bl,4
 jne 3f
 mov esi,offset holder
2:
 call group
3:
 mov eax,[edi+24]
 test eax,eax
 jz 4f
 mov ecx,[edi+8]
 call is_return
 je 5f
 xor ecx,ecx
5:
 push ecx
 push eax
 push [edi+8]
 push [edi+20]
 call kick_arrow
 add esp,16
4:
 call is_return
 jne 6f
 mov eax,[ebp+16]
 test eax,eax
 jz 6f
 mov eax,[eax]
 test eax,eax
 jz 6f
 test byte ptr [eax+83],1
 jz 6f
 mov esi,offset star_mark
 call group
6:
 mov esi,offset carrier
 call group
 cmp dword ptr [edi+24],0
 je special_done
 mov esi,offset leather
 call group
special_done:
 add esp,32
 popad
 pop ebp
 ret
is_return:
 cmp bl,1
 je 1f
 cmp bl,3
1:
 ret
at_offset:
 push eax
 fild dword ptr [esp]
 fadd dword ptr [edi+16]
 fstp dword ptr [edi]
 mov [esp],edx
 fild dword ptr [esp]
 fadd dword ptr [edi+20]
 fstp dword ptr [edi+4]
 pop edx
 ret
# Stamps: signed offsets, radius in tenths, shape offset and tint.
group:
 movsx eax,byte ptr [esi]
 movsx edx,byte ptr [esi+1]
 call at_offset
 movzx eax,byte ptr [esi+2]
 cvtsi2ss xmm0,eax
 divss xmm0,[ten]
 movzx eax,word ptr [esi+3]
 add eax,offset shapes
 mov ecx,[esi+5]
 test ecx,ecx
 jnz 1f
 mov ecx,[ebp+20]
1:
 call polygon
 add esi,9
 cmp byte ptr [esi],127
 jne group
 ret
.macro mark x,y,r,shape,color
 .byte \x,\y,\r
 .short \shape-shapes
 .long \color
.endm
fg_target:
 mark -8,-72,30,circle,0x9096a6a2
 mark 0,-72,35,ball,0xffca894c
 mark 0,-90,140,posts,0x7096a6a2
 .byte 127
punt_target:
 mark 0,-94,30,circle,0x9096a6a2
 mark 0,0,40,circle,0xff969fa8
 .byte 127
partner_r:
 mark 23,0,30,circle,0xff969fa8
 .byte 127
partner_l:
 mark -23,0,30,circle,0xff969fa8
 .byte 127
holder:
 mark -16,-9,50,circle,0xff969fa8
 mark 0,-59,200,posts,0xffb2c2ce
 .byte 127
star_mark:
 mark 0,0,140,points,0xfffafbfd
 .byte 127
carrier:
 mark 0,0,65,circle,0xffffffff
 mark 0,0,54,circle,0
 .byte 127
leather:
 mark 0,0,36,ball,0xfffae0bd
 mark 0,0,30,ball,0xffa5490c
 mark 0,0,18,lace,0xffffffff
 .byte 127
deep_inset: .float 17.5
.set fifteen,button_size
minus_fifteen: .float -15
row_radius: .float 2.8
.global row_size
row_size: .byte 10,9,10,10,9,11,10
shapes:
# Seven strips through an ellipse rotated half a sample from the axes.
ball: .byte 28
 .byte -120,-14,-102,-40,-102,40,-120,14, -102,-40,-68,-60,-68,60,-102,40
 .byte -68,-60,-24,-71,-24,71,-68,60, -24,-71,24,-71,24,71,-24,71
 .byte 24,-71,68,-60,68,60,24,71, 68,-60,102,-40,102,40,68,60
 .byte 102,-40,120,-14,120,14,102,40
lace: .byte 4,-120,-16,120,-16,120,16,-120,16
cap: .byte 8, -4,-3,64,-101,72,-95,4,3, 38,-111,44,-119,98,-81,92,-73
sprint: .byte 4, -4,0,-4,-115,4,-115,4,0
rush: .byte 8,-6,0,-6,-89,6,-89,6,0, -22,-82,0,-120,22,-82,0,-87
posts: .byte 12,-106,-78,-99,-78,-99,45,-106,45, 99,-78,106,-78,106,45,99,45, -99,38,99,38,99,45,-99,45
disk:
 mov eax,offset circle
polygon:
 push esi
 push ebx
 mov esi,eax
 movzx ebx,byte ptr [esi]
 inc esi
 divss xmm0,[unit]
 movss [edi+28],xmm0
 and byte ptr [edi+31],127
 movss [edi+12],xmm0
 call 0x2cbe0
vertex:
 movsx eax,byte ptr [esi]
 cvtsi2ss xmm0,eax
 movsx eax,byte ptr [esi+1]
 cvtsi2ss xmm1,eax
 mulss xmm0,[edi+12]
 mulss xmm1,[edi+28]
 addss xmm0,[edi]
 addss xmm1,[edi+4]
 push 0x3dcccccd
 sub esp,8
 movss [esp],xmm0
 movss [esp+4],xmm1
 call 0x2cb50
 add esi,2
 dec ebx
 jnz vertex
 pop ebx
 pop esi
 ret
.balign 4
style jersey,0.33,13,0xfffcfcfc,3
style mini,0.22,9,0xfffcfcfc,3
style controller,0.59,18,0xffffffff,3,0,0
air: .float 3
five: .float 5
disc_sizes:
outer: .float 11,10,8.6, 6.1,5.55,4.85
.set ring,ten
.set core,rim_outer
small_radius: .float 4.3
form_line_star: .float 16.875
star_size: .float 22.5
button_size: .float 15
line_star: .float 10.75
mini_size: .float 11.25
body: .float 0.70
unit: .float 120
# Retail controller literals (AA2484) in receiver-index order.
tokens: .long 0xe7cb30,0xe7cb40,0xe7cb1c,0xe7cb04,token_l
.set token_l,0xe67642
# Five horizontal slices. Chamfer each 4px corner in two steps.
lineman: .byte 20
 .byte -120,-64,-104,-104,104,-104,120,-64
 .byte -104,-104,-64,-120,64,-120,104,-104
 .byte -120,-64,120,-64,120,64,-120,64
 .byte -120,64,120,64,104,104,-104,104
 .byte -104,104,104,104,64,120,-64,120
square: .byte 4,-120,-120,120,-120,120,120,-120,120
bezel_shape: .byte 20
 .byte 120,0,104,60,60,104,0,120
 .byte 120,0,0,120,-60,104,-104,60
 .byte 120,0,-104,60,-120,0,-104,-60
 .byte 120,0,-104,-60,-60,-104,0,-120
 .byte 120,0,0,-120,60,-104,104,-60
circle: .byte 36
 .byte 120,0,114,37,97,71,71,97
 .byte 120,0,71,97,37,114,0,120
 .byte 120,0,0,120,-37,114,-71,97
 .byte 120,0,-71,97,-97,71,-114,37
 .byte 120,0,-114,37,-120,0,-114,-37
 .byte 120,0,-114,-37,-97,-71,-71,-97
 .byte 120,0,-71,-97,-37,-114,0,-120
 .byte 120,0,0,-120,37,-114,71,-97
 .byte 120,0,71,-97,97,-71,114,-37
points: .byte 40
 .byte 0,-120,31,-83,21,-63,0,-95
 .byte 0,-95,-21,-63,-31,-83,0,-120
 .byte 114,-37,89,3,67,0,91,-29
 .byte 91,-29,54,-39,70,-55,114,-37
 .byte 71,97,24,85,20,64,56,77
 .byte 56,77,54,39,74,49,71,97
 .byte -71,97,-74,49,-54,39,-56,77
 .byte -56,77,-20,64,-24,85,-71,97
 .byte -114,-37,-70,-55,-54,-39,-91,-29
 .byte -91,-29,-67,0,-89,3,-114,-37

# 96 writable bytes from the allocator on the optional 128 MB build.
.balign 4
head_state: .long 0
# Shared square TXTRs. A prepared bank adds transparent rows above
# each bust, so the installer expands both axes by the same factor.
head_size: .float 42
head_right: .float 174.5
head_bottom: .float 18.5
.set def_bottom,ten
def_size: .float 33
.global unframed
unframed:
excluded_ids:
 .fill 24,2,0xffff
# EDI is the XYZ play-name origin. Bind a fresh temporary material only
# after a successful poll. Native popup descriptors remain untouched.
head:
 pushad
 call menu
 jz head_done
 cmp dword ptr [eax+64],0
 jne head_done
 mov eax,[head_state]
 test eax,eax
 jz head_done
 push ebp
 push eax
 call select_head
 add esp,8
 test eax,eax
 jz head_done
 mov esi,eax
 mov ebx,esp
 and esp,-16
 sub esp,144
 call menu
 mov eax,[eax+100]
 test eax,eax
 jz bind_head
 mov eax,[eax+24]
 mov [esp+128],eax
 call solid_begin
 push [esp+128]
 push [esi+12]
 push [ebp+44]
 push edi
 call shoulder
 add esp,16
 call 0x2ca00
bind_head:
 mov ecx,esp
 call 0x306a0
 mov eax,[esi+8]
 mov [esp+48],eax
 mov eax,esp
 call material
 mov ecx,[esi+12]
 shl ecx,24
 or ecx,0xffffff
 call 0x2cbe0
 mov eax,offset head_size
 cmp dword ptr [ebp+44],0
 jne use_size
 mov eax,offset def_size
use_size:
 fld dword ptr [edi]
 fadd dword ptr [head_right]
 fst dword ptr [esp+132]
 fsub dword ptr [eax]
 fstp dword ptr [esp+128]
 fld dword ptr [edi+4]
 cmp dword ptr [ebp+44],0
 je def_y
 fadd dword ptr [head_bottom]
 jmp head_y
def_y:
 fadd dword ptr [def_bottom]
head_y:
 fst dword ptr [esp+140]
 fsub dword ptr [eax]
 fstp dword ptr [esp+136]
 lea esi,[esp+128]
 mov ebp,0x02030100
1:
 mov eax,ebp
 and eax,2
 imul eax,0x1fc00000
 push eax
 mov eax,ebp
 and eax,1
 imul eax,0x3f800000
 push eax
 call 0x2cb90
 mov eax,ebp
 and eax,2
 push [edi+8]
 push [esi+8+eax*2]
 mov eax,ebp
 and eax,1
 push [esi+eax*4]
 call 0x2cb50
 shr ebp,8
 jnz 1b
 call 0x2ca00
 mov esp,ebx
head_done:
 popad
 ret

# Eight quads. The centre has half portrait opacity and three
# consecutive boundary samples fade to transparent on each quad.
shoulder:
 pushad
 mov edi,[esp+36]
 mov ebp,[esp+48]
 shr ebp,1
 and ebp,0x7f7f7f
 add ebp,0x808080
 mov eax,[esp+44]
 shr eax,1
 shl eax,24
 or ebp,eax
 mov esi,[esp+40]
 and esi,1
 # Centre the portrait light on the button, below the raised title.
 fld dword ptr [edi+4]
 test esi,esi
 jz 1f
 fiadd word ptr [title_rise]
1:
 fstp dword ptr [esp+36]    # reuse the consumed name pointer
 xor ebx,ebx
1:
 mov ecx,ebp
 call 0x2cbe0
 fld dword ptr [esp+36]
 fld dword ptr [edi]
 fiadd word ptr [light_mid]
 call hud_xy
 mov ecx,ebp
 and ecx,0xffffff
 call 0x2cbe0
 push 3
2:
 movsx eax,byte ptr [light_arc+ebx+1]
 push eax
 fild dword ptr [esp]
 fmul dword ptr [light_h+esi*4]
 fadd dword ptr [esp+44]    # centre Y below the loop count and sample
 movsx eax,byte ptr [light_arc+ebx]
 mov [esp],eax
 fild dword ptr [esp]
 pop eax
 fmul dword ptr [light_w]
 fiadd word ptr [light_mid]
 fadd dword ptr [edi]
 call hud_xy
 add ebx,2
 dec dword ptr [esp]
 jnz 2b
 pop eax
 sub ebx,2
 cmp ebx,32
 jb 1b
 popad
 ret
light_mid: .short 148
light_w: .float 0.28
light_h: .float 0.10,0.14
light_arc:
 .byte 100,0,92,38,71,71,38,92,0,100,-38,92,-71,71,-92,38
 .byte -100,0,-92,-38,-71,-71,-38,-92,0,-100,38,-92,71,-71,92,-38,100,0

# 646DD, the bar's draw during play. The offense panel starts below the bar
# and passes over it on its way up and down. The bar stays away while they
# would meet, so it comes back once the panel is in its place. The root's Y
# is a positive float: 390 settled, its order is that of its bits.
bar_draw:
 cmp dword ptr [0xb70b30],0  # 1 = no offense window
 jne 1f
 mov eax,[0xb70c74]
 test eax,eax
 jz 1f
 mov eax,[eax+0x28]
 test eax,eax
 jz 1f
 mov eax,[eax+0x14]
 test eax,eax
 jz 1f
 mov eax,[eax+0x34]
 cmp eax,0x43c50000          # 394
 jle 1f
 cmp eax,0x44194000          # 613
 jl 2f
1:
 jmp 0xfc360
2:
 ret
