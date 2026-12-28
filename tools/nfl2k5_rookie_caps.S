# Rookie caps (beta 81): the draft class generator's last step. EXPERIMENTAL / not seen in the running game.
# tools/nfl2k5_rookie_caps_assemble.py writes mod_editor/core/nfl2k5_rookie_caps_code.py; the caps table behind the
# code is written by mod_editor/core/nfl2k5_rookie_caps.py.
# Hook: 0x2BE84A in FUN_002BE6F0 (esi = the finished prospect: rolled, named, aged, before his birth month is drawn).
.intel_syntax noprefix
.set POS, 0x35
.set SPEED, 0x36
.set STAMINA, 0x39
.set BASE, 0               # [ebp+BASE+i]: rating i mapped into its range
.set T_WANT, 32            # float: the overall he gets
.set T_LOW, 36
.set T_HIGH, 40
.set T_RAW, 44
.set SPAN, 48              # scratch
.set ROW, 52               # his position's row
.set BLEND, 56             # -256 (all lowest) .. 0 (base) .. 256 (all highest)
.set STEP, 60
.set FRAME, 64
.text
.globl rookie_caps
rookie_caps:
    pushad
    movzx eax, byte ptr [esi+POS]
    cmp eax, 16
    ja 9f
    movzx eax, word ptr [caps_index+eax*2]
    test eax, eax
    jz 9f                            # fullback, kicker, punter: no caps, he stays as rolled
    sub esp, FRAME
    mov ebp, esp
    lea edi, [caps_index+eax]
    mov [ebp+ROW], edi
# 1. his overall among the position's four templates (the ends of the game's own spread)
    mov ecx, esi
    call overall
    fstp dword ptr [ebp+T_RAW]
    movzx eax, byte ptr [esi+POS]
    imul eax, eax, 4*0x54
    mov ecx, [roster]
    add eax, [ecx+0x0C]
    mov ebx, eax                     # ebx = first template
    mov dword ptr [ebp+T_LOW], 0x3F800000
    mov dword ptr [ebp+T_HIGH], 0
    push 4
    mov edi, ebx
1:  mov ecx, edi
    call overall
    fcom dword ptr [ebp+T_LOW]
    fnstsw ax
    test ah, 1
    jz 2f
    fst dword ptr [ebp+T_LOW]
2:  fcom dword ptr [ebp+T_HIGH]
    fnstsw ax
    test ah, 0x41
    jnz 3f
    fst dword ptr [ebp+T_HIGH]
3:  fstp st(0)
    add edi, 0x54
    dec dword ptr [esp]
    jnz 1b
    pop eax
    mov edi, [ebp+ROW]
# want = floor + share * width (hundredths, 0.4 of a point above the floor so the shown number never falls under it)
    fld dword ptr [ebp+T_RAW]
    fsub dword ptr [ebp+T_LOW]
    fld dword ptr [ebp+T_HIGH]
    fsub dword ptr [ebp+T_LOW]
    fdivp st(1), st
    ftst
    fnstsw ax
    test ah, 1
    jz 4f
    fstp st(0)
    fldz
4:  fld1
    fcomp st(1)
    fnstsw ax
    test ah, 1
    jz 5f
    fstp st(0)
    fld1
5:  movzx eax, byte ptr [edi+1]
    movzx ecx, byte ptr [edi]
    sub eax, ecx
    mov [ebp+SPAN], eax
    fimul dword ptr [ebp+SPAN]
    mov [ebp+SPAN], ecx
    fiadd dword ptr [ebp+SPAN]
    fadd dword ptr [k_lift]
    fmul dword ptr [k_hundredth]
    fstp dword ptr [ebp+T_WANT]
# 2. each rating from the templates' range into his range
    movzx ecx, byte ptr [edi+3]
    add edi, 4
    push ebp
6:  push ecx
    movzx eax, byte ptr [edi]
    and eax, 0x7F                    # field
    lea ecx, [ebx+eax]
    movzx edx, byte ptr [ecx]        # dl = low, dh = high over the four templates
    mov dh, dl
    push 3
7:  add ecx, 0x54
    mov al, [ecx]
    cmp al, dl
    jae 8f
    mov dl, al
8:  cmp al, dh
    jbe 10f
    mov dh, al
10: dec dword ptr [esp]
    jnz 7b
    pop eax
    movzx eax, byte ptr [edi]
    and eax, 0x7F
    movzx eax, byte ptr [esi+eax]    # his rolled value, kept between the two
    movzx ecx, dl
    sub eax, ecx
    jns 11f
    xor eax, eax
11: movzx edx, dh
    sub edx, ecx                     # edx = width of the game's own spread
    jnz 12f
    inc eax                          # no spread at all: the middle
    inc edx
    inc edx
12: cmp eax, edx
    jbe 13f
    mov eax, edx
13: mov ecx, edx
    movzx edx, byte ptr [edi+2]
    push ebx
    movzx ebx, byte ptr [edi+1]
    sub edx, ebx
    imul eax, edx
    mov edx, ecx
    shr edx, 1
    add eax, edx                     # round
    xor edx, edx
    div ecx
    add eax, ebx
    pop ebx
    mov [ebp], al
    inc ebp
    add edi, 3
    pop ecx
    dec ecx
    jnz 6b
    pop ebp
# 3. the largest blend whose overall does not pass the wanted one
    mov dword ptr [ebp+BLEND], -256
    mov dword ptr [ebp+STEP], 512
14: mov eax, [ebp+STEP]
    add eax, [ebp+BLEND]
    push eax
    call fill
    mov ecx, esi
    call overall
    pop ecx
    fcomp dword ptr [ebp+T_WANT]
    fnstsw ax
    test ah, 0x41
    jz 15f
    mov [ebp+BLEND], ecx
    cmp ecx, 256                     # even the highest values stay under it: take them
    je 20f
15: shr dword ptr [ebp+STEP], 1
    jnz 14b
20: mov eax, [ebp+BLEND]
    call fill
# 4. the rest of the way one point at a time, so two prospects a point apart do not change places
    mov edi, [ebp+ROW]
    movzx ebx, byte ptr [edi+3]
21: add edi, 4
    test byte ptr [edi], 0x80
    jz 22f
    movzx edx, byte ptr [edi]
    and edx, 0x7F
    mov al, [esi+edx]
    cmp al, [edi+2]
    jae 22f
    inc byte ptr [esi+edx]
    push edx
    mov ecx, esi
    call overall
    pop edx
    fcomp dword ptr [ebp+T_WANT]
    fnstsw ax
    test ah, 0x41
    jnz 22f
    dec byte ptr [esi+edx]
22: dec edi                          # the next rating is three bytes on
    dec ebx
    jnz 21b
    mov edi, [ebp+ROW]               # stamina: a fixed number, or speed minus a number (high bit)
    mov al, [edi+2]
    test al, al
    jns 19f
    and al, 0x7F
    neg al
    add al, [esi+SPEED]
19: mov [esi+STAMINA], al
    add esp, FRAME
9:  popad
    jmp rng                          # ecx = the generator, untouched
# eax = blend: write his ratings. A rating that does not drive the overall stays at its base value.
fill:
    push ebx
    mov ebx, eax
    mov edi, [ebp+ROW]
    movzx ecx, byte ptr [edi+3]
    add edi, 4
    push ebp
16: movzx eax, byte ptr [ebp]
    test byte ptr [edi], 0x80
    jz 18f
    push eax
    movzx edx, byte ptr [edi+2]
    sub edx, eax
    test ebx, ebx
    jns 17f
    movzx edx, byte ptr [edi+1]
    sub edx, eax
    neg edx
17: imul edx, ebx
    add edx, 128
    sar edx, 8
    pop eax
    add eax, edx
18: movzx edx, byte ptr [edi]
    and edx, 0x7F
    mov [esi+edx], al
    add edi, 3
    inc ebp
    dec ecx
    jnz 16b
    pop ebp
    pop ebx
    ret
    .balign 4
k_lift: .float 0.4
k_hundredth: .float 0.01
.globl code_end
code_end:
caps_index:
