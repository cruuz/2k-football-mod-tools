# USA Xbox field captions. Assemble with as --32, link .j at 1196b0 and .t at 14f5d0.
.intel_syntax noprefix
.global transients
.equ timers,0xbd7fb0
.equ serial,0xbd7fd0                 # reuse the retired 128-byte text object
.equ disabled,0xbf800000
.equ one,0x3f800000
.equ half,0x3f000000
.section .j,"ax"
j_prompt:
    pushfd
    pushad
    cmp dword ptr [0xba8260],0
    je j_end
    mov eax,[0xba8264]
    cmp eax,2
    ja j_end
    mov edi,[eax*4+0xa97f28]
    push 1                          # defense
    pop ebx
    mov edx,347                     # second lane if a T timer is live
    push 7
    pop ecx
j_scan:
    cmp dword ptr [timers+ecx*4-4],disabled
    jne j_show
    loop j_scan
    add edx,24                        # 371
j_show:
    call paint
j_end:
    popad
    popfd
    ret

# Local matrix in ESI, ARGB corners +64, signed pixel bounds L R T B +80.
quad:
    pushad
    push esi
    lea eax,[esi+128]
    push eax
    push 6
    xor edx,edx
    xor ecx,ecx
    call 0x2d2a0
    xor ebx,ebx
corner:
    mov ecx,[esi+64+ebx*4]
    call 0x2cbe0
    mov edi,ebx
    and edi,1
    mov ebp,ebx
    shr ebp,1
    push dword ptr [unit+ebp*4]
    push dword ptr [unit+edi*4]
    call 0x2cb90
    push 0x41a00000
    sub esp,8
    fild dword ptr [esi+88+ebp*4]
    fstp dword ptr [esp+4]
    fild dword ptr [esi+80+edi*4]
    fstp dword ptr [esp]
    call 0x2cb50
    inc ebx
    cmp ebx,4
    jb corner
    call 0x2ca00
    popad
    ret
.balign 8,0x90
ratio: .float 1.0
j_done:

.section .t,"ax"
# Uniform vertical gradient then inset the four edges by one output pixel.
layer:
    call fill
    inc dword ptr [esi+80]
    dec dword ptr [esi+84]
    inc dword ptr [esi+88]
    dec dword ptr [esi+92]
    ret
fill:
    mov [esi+64],eax
    mov [esi+68],eax
    mov [esi+72],edx
    mov [esi+76],edx
    jmp quad
unit: .long 0,one
widths: .float 0.312,0.507             # .78 x capital scale
heights: .float 0.4,0.65
pixel: .float 0.5
shift: .float 331.0

speed: .float 120
start: .float 12
.org 0x50,0x90
init:
    push edi
    mov edi,offset timers
    mov eax,disabled
    push 7
    pop ecx
    rep stosd
    scasd                           # skip the alignment word before old text
    xor eax,eax
    push 9
    pop ecx
    rep stosd                       # order counter, seven timestamps, lane latch
    pop edi
    ret

# Early out on busy layers. Both controller records, both play menus,
# LAST PLAY, both active ESPN slots and the penalty latch.
busy:
    call 0x8aa10                    # number of active ESPN blocks
    or eax,[0xba3178]
    or eax,[0xba31c4]
    or eax,[0xb70b2c]
    or eax,[0xb71840]
    or eax,[0xb38c30]
    ret                             # a penalty is one of those blocks; its own flag BA7FF4 stays set when the card is closed early
measure:
    lea edx,[esi+384]
    push edx
caps:
    mov ax,[edi]
    add edi,2
    cmp al,97
    jb upper
    and al,0xdf
upper:
    mov [edx],ax
    add edx,2
    test ax,ax
    jne caps
    pop edx
    mov ecx,[0xa90ee8]
    jmp 0x49410
.org 0xc0,0x90
tick:
    push 7
    pop ecx
tick_next:
    lea eax,[timers+ecx*4-4]
    cmp dword ptr [eax],disabled
    je tick_skip
    fld dword ptr [eax]
    fadd dword ptr [esp+4]
    fstp dword ptr [eax]
tick_skip:
    loop tick_next
    ret 4

# ECX is always the staged record that matches the selected HOME or AWAY lookup.
club:
    call team
    mov ecx,0xb30864
    push 0xe85928
    cmp eax,0xe5fc20
    je found
    pop edx
    cmp eax,0xe5fc60
    jne unknown
    mov ecx,0xb30a58
    push 0xe85940
found:
    cmp dword ptr [ecx+0x10c],0
    je no_record
    call 0x68d70
    mov [esi+96],eax
    pop ecx
    push 0xe85934
    mov edx,0x52545854
    call 0x449e0
    ret
no_record:
    pop ecx
unknown:
    xor eax,eax
    ret
protect:
    mov edx,[0xe5fc00]
    test edx,edx
    jz safe
    mov edx,[edx+0x14]
    test edx,edx
    jz safe
    push esi
    mov ecx,0xa82940
    call 0x2ab40
    fstp st(0)
    jmp avoid
safe:
    ret
# Hysteresis keeps a wobbling ball at the edge from flipping lanes.
avoid:
    mov eax,0x43ab0000              # lower lane unsafe at screen y >= 342
    cmp byte ptr [serial+32],0
    je compare
    mov eax,0x43870000              # already upstairs, wait for y < 270
compare:
    jmp lane
words: .byte 0,20,40,72,96,140,124
.org 0x170,0x90
transients:
    pushfd
    pushad
    xor ecx,ecx
    call 0x5e700
    test eax,eax
    jne t_end
    mov esi,offset timers
    xor edi,edi
    mov ebp,disabled
    push 7
    pop ecx
scan:
    mov eax,[esi+ecx*4-4]
    cmp eax,disabled
    je next
    cmp edi,[esi+32+ecx*4]
    ja expires
    mov edi,[esi+32+ecx*4]
    mov ebp,eax
    lea ebx,[ecx-1]
expires:
    cmp ecx,1
    je next
    mov edx,0x3fc00000                 # 1.5 s
    cmp ecx,4
    jne limit
    mov edx,0x40200000                 # fair catch 2.5 s
limit:
    cmp eax,edx
    jbe next
    mov dword ptr [esi+ecx*4-4],disabled
next:
    loop scan
    cmp ebp,disabled
    je t_end
    movzx edi,byte ptr [words+ebx]
    add edi,0xe7fc88
    mov edx,371
    call paint
t_end:
    popad
    popfd
    ret

# EBX event index, EDI original UTF16, EDX center Y, EBP elapsed float for big events.
paint:
    call busy
    jne skip
    cmp dword ptr [0xa90ee8],0
    jne present
skip:
    ret
present:
    mov eax,esp
    and esp,-16
    sub esp,0x480
    mov esi,esp
    mov [esi+100],eax
    mov [esi+104],ebp
    mov [esi+108],edx
    cmp ebx,3
    setae al
    movzx ebp,al
    call lifted
    lea ecx,[esi+448]
    call 0x2ad80
    mov ecx,0xa83f20
    call 0x2ac80
    lea ecx,[esi+128]
    call 0x306a0
    mov dword ptr [esi+96],0xff444852
    xor eax,eax
    cmp ebx,5
    je warning
    call club
    jmp ready
warning:
    mov dword ptr [esi+96],0xffcc0000            # ESPN red; yellow belongs to the ball
ready:
    mov [esi+112],eax
    call measure
    mov [esi+116],eax
    fild dword ptr [esi+116]
    fmul dword ptr [widths+ebp*4]
    fmul dword ptr [ratio]
    fistp dword ptr [esi+84]            # half-width in picture pixels
    push 36
    pop eax
    push 17
    pop edx
    test ebp,ebp
    jz dimensions
    mov al,26
    mov dl,25
dimensions:
    add [esi+84],eax
    mov eax,[esi+84]
    neg eax
    mov [esi+80],eax
    mov [esi+92],edx
    neg edx
    mov [esi+88],edx
    mov edi,esi
    xor eax,eax
    push 16
    pop ecx
    rep stosd
    mov eax,one
    mov [esi+40],eax
    mov [esi+60],eax
    mov eax,[pixel]
    mov [esi],eax
    mov dword ptr [esi+20],half
    fild dword ptr [esi+108]
    fstp dword ptr [esi+52]
    mov dword ptr [esi+48],0x43a00000
    test ebp,ebp
    jz rim
    movss xmm0,[esi+104]
    mulss xmm0,[speed]
    minss xmm0,[start]
    subss xmm0,[start]
    addss xmm0,[esi+48]
    movss [esi+48],xmm0
rim:
    mov eax,0xff060608
    mov edx,eax
    call layer
    mov eax,0xffcaccd2
    mov edx,0xff585a5e
    call layer
    mov eax,0xff1e1e22
    mov edx,0xff010102
    call fill
    mov eax,[esi+96]
    mov edx,[esi+80]
    test ebp,ebp
    jnz moment
    add edx,40
    mov [esi+84],edx
    mov edx,eax
    and edx,0xfefefe
    shr edx,1
    or edx,0xff000000
    call fill
    mov eax,[esi+112]
    test eax,eax
    jz title
    mov [esi+128+48],eax
    add dword ptr [esi+80],5
    sub dword ptr [esi+84],5
    or eax,-1
    mov edx,eax
    call fill
    jmp title
moment:
    cmp ebx,5
    je yellow
    add edx,95
    mov [esi+84],edx
    mov [esi+64],eax
    mov [esi+72],eax
    xor eax,eax
    mov [esi+68],eax
    mov [esi+76],eax
    call quad
    jmp title
yellow:
    add edx,10
    mov [esi+84],edx
    mov edx,eax
    call fill
title:
    lea edi,[esi+256]
    mov ecx,edi
    call 0x46920
    mov eax,[0xa90ee8]
    mov [edi],eax
    mov [edi+96],esi
    mov dword ptr [edi+100],3
    mov dword ptr [edi+24],0x41a00000
    mov dword ptr [edi+20],0xc1880000   # font8 capitals occupy +7..27
    mov eax,[widths+ebp*4]
    mov [esi],eax
    mov eax,[heights+ebp*4]
    mov [esi+20],eax
    test ebp,ebp
    jnz draw
    mov eax,[shift]
    mov [esi+48],eax
draw:
    lea edx,[esi+384]
    mov ecx,edi
    call 0x47420
    lea ecx,[esi+448]
    call 0x2ac80
    mov esp,[esi+100]
gone:
    ret
lane:
    cmp [esi+4],eax
    setge byte ptr [serial+32]
    jl low
    sub dword ptr [esi+108],300
low:
    ret

.org 0x410,0x90
# Keep the seven producer ABIs and gates. A monotone order in the retired
# text object breaks same-tick ties without nudging any of the clocks.
hot:
    mov eax,[0xe60190]
    test eax,eax
    je hot_end
    test ecx,ecx
    jz close
    xor eax,eax
    xor ecx,ecx
    push ecx
    jmp activate
close:
    mov ecx,disabled
    mov [timers],ecx
    or eax,-1
hot_end:
    ret

.macro timed at,index
    .org \at,0x90
    push ecx
    push \index
    pop ecx
    jmp phase
.endm
timed 0x440,1
phase:
    mov eax,[0xe60190]
    test eax,eax
    je finished
    cmp dword ptr [0xe602b4],4
    je activate
finished:
    pop ecx
    ret
timed 0x460,2
activate:
    mov dword ptr [timers+ecx*4],0
    call stamp
    jmp finished
.org 0x480,0x90
fair:
    mov eax,[0xe60190]
    test eax,eax
    je held
    cmp dword ptr [timers+12],disabled
    jne held
    push ecx
    push 3
    pop ecx
    jmp activate
held:
    ret
timed 0x4a0,4
stamp:
    pushfd
    push eax
    mov eax,[serial]
    inc eax
    mov [serial],eax
    mov [serial+4+ecx*4],eax
    pop eax
    popfd
    ret
timed 0x4c0,5
team:
    mov eax,[0xe60280]
    lea edx,[ebx-1]
    cmp edx,2
    ja choose
    jb defense
    cmp eax,[0xe60288]
    jne choose
    jmp defense
timed 0x4e0,6
defense:
    mov eax,[0xe60284]
choose:
    ret
# The league strip (tools/league_ticker/game_ticker.c) lifts the scorebar.
# It keeps the height here; without the strip the byte stays zero.
lifted:
    movzx eax,byte ptr [serial+33]
    sub [esi+108],eax
    jmp protect

t_done:
