/* Original i386 code. Rebuilt by build_runtime.py; all mutable state is on
 * the stack. The ten sections are independently reference-audited spans.
 * Units and position interpolation match FUN_000f9030 before quantization.
 *
 * Beta 81 (2026-12-22): the arrowhead star in white and the player's own team colour. Five arms at 72
 * degrees, each a white-to-silver arrowhead with a smaller team-colour arrowhead behind it, near-black edges, a
 * team-colour pentagon in the middle and a soft team-colour glow that fades to nothing.
 *
 * One draw per frame for every tagged player: a quad list with a colour per vertex. Pass 0 lays down every glow,
 * pass 1 every star, so a neighbour's glow never tints a star. The copied controller material writes no depth, so
 * the layers are painted in order at one height and cannot fight each other or an overlapping neighbour.
 *
 * Small on the screen, the star turns into a simpler one: thick white points around one solid team-colour star, no
 * glow. star_size measures how many pixels the star covers, so distance, zoom and camera angle all count, and every
 * point blends from its near to its far place, so nothing jumps.
 *
 * Geometry (build_runtime.py writes star_solid / star_glow): per arm, groups of points, each a near and a far place in
 * design units, across the arm (signed byte) and outward along it (unsigned byte). A group header is four bytes:
 *   +0 colour pair (frame offset), +1 gradient centre, +2 gradient rate (0: no gradient), +3 point count, bit 7: draw
 *   the group again mirrored; a zero dword ends the arm. Gradients run down the whole star, light at the top. */
.intel_syntax noprefix
.code32

/* the frame, from ebp (16-aligned); the material copy is the 128 bytes below it */
.set VERT, 0x00                 /* x, height, z */
.set BEGUN, 0x0c
.set MIDX, 0x10
.set MIDZ, 0x14
.set COS, 0x18
.set SIN, 0x1c
.set U, 0x20
.set R, 0x24
.set MIDDLE, 0x28
.set RATE, 0x2c
.set T, 0x30
.set ARM, 0x34
.set LIST, 0x38
.set OLD_ESP, 0x3c
.set PAIRS, 0x40                /* dark, middle, white, team, glow: two colours each */
.set SCREEN, PAIRS              /* before the colours: three projected points, 16 bytes each */
.set MIX, 0x68                  /* two colours for star_mix */
.set FARNESS, 0x70              /* 0: the picked design .. 256: the far shape. Never name it FAR: that is the
                                 * assembler's own word, and [ebp+FARNESS] silently became [ebp+0xff06] */
.set SIGN, 0x74
.set COUNT, 0x78
.set POINTS, 0x7c
.set MAT, -0x80
.set FRAME, 0x80 + 0x80

/* Pixels a square metre of turf covers on the 640x480 screen: the picked design from NEAR_AREA up, the far shape from
 * 256 less down. In the standard camera a runner behind the line covers about 820, the line of scrimmage about 340. */
.set NEAR_AREA, 640

.set GLOW_GREEN_CENTRE, 32
.set GLOW_GREEN_RIM, 40         /* on top of the centre's */

.set VERTEX_COLOUR, 0x00a6b2ac  /* the inline writer's current diffuse colour */
.set HOME_BODY, 0x00e5fc20      /* entity +0x38 is one of the two match sides */
.set HOME_TEAM, 0x00b30864      /* the staged team records */
.set AWAY_TEAM, 0x00b30a58

/* ---- 0x372D40: the frame hook and the walk over the field ---- */
.section .star_frame,"ax"
.global star_frame, frame_visible, frame_loop, frame_next, frame_return, frame_pass
star_frame:
    call 0x000f9320                 /* unchanged retail circles */
    cmp dword ptr [0x00ba2818], 0   /* initialized */
    je frame_return
    cmp dword ptr [0x00ba281c], 0   /* HUD visibility */
    je frame_return
    call 0x000627c0                 /* same coach-camera visibility as circles */
    test eax, eax
    jz frame_visible
    call 0x0007d930
    test eax, eax
    jnz frame_visible
frame_return:
    ret
frame_visible:
    pushad
    call star_open                  /* ebp = the frame, ebx = pass 0 (glows); pass 1 draws the stars */
frame_pass:
    mov esi, dword ptr [0x00e60268]
    push 22                         /* physical entity array: 22 * 0x50 */
    pop edi
frame_loop:
    test esi, esi
    jz star_pass_done
    cmp dword ptr [esi+0x48], 0     /* same inactive-entity filter as retail */
    jne frame_next
    mov eax, dword ptr [esi+0x3c]
    test eax, eax
    jz frame_next
    test byte ptr [eax+0x53], 1
    jz frame_next
    cmp dword ptr [esi+4], 0
    je frame_next
    call star_draw
frame_next:
    mov esi, dword ptr [esi+0x30]
    dec edi
    jnz frame_loop
    jmp star_pass_done

/* ---- 0x397E50: one player: where he is, his club, his five colour pairs ---- */
.section .star_player,"ax"
.global star_draw, star_team, star_palette
star_draw:                          /* esi = entity, ebx = pass; every register preserved */
    pushad
    call star_begin                 /* once a frame, at the first tagged player */
    mov edx, dword ptr [esi+4]
    fld dword ptr [edx+0x130]
    fadd dword ptr [edx+0x230]
    fmul dword ptr [0x004e4184]     /* 0.5 */
    fstp dword ptr [ebp+MIDX]
    call star_size
star_team:                          /* eax = his club's row in star_colours */
    push 32
    pop eax                         /* the fallback row, unless a club is found */
    mov ecx, offset HOME_TEAM
    cmp dword ptr [esi+0x38], offset HOME_BODY
    je 1f
    mov ecx, offset AWAY_TEAM
1:  test dword ptr [ecx+0x128], -5  /* 0 an NFL club, 4 a historic team of one; created and all-star teams fall back */
    jnz star_palette
    mov edx, dword ptr [ecx+0x10c]  /* the club's two-digit art code, UTF-16 */
    test edx, edx
    jz star_palette
    movzx ecx, word ptr [edx+2]
    movzx edx, word ptr [edx]
    imul edx, edx, 10
    lea edx, [edx+ecx-528]
    cmp edx, 37                     /* Houston is 37, the other clubs 0..30 */
    jne 2f
    mov dl, 31
    jmp 3f
2:  cmp edx, 31
    jae star_palette
3:  mov eax, edx
star_palette:
    lea esi, [eax+eax*8+star_colours]
    lea edi, [ebp+PAIRS]
    mov ecx, 0xff000000
    mov eax, 0xff090b10             /* dark: the near-black edge */
    stosd
    stosd
    mov eax, dword ptr [esi+3]      /* middle: the pentagon */
    or eax, ecx
    stosd
    stosd
    mov edx, eax
    or eax, -1                      /* white: to silver */
    stosd
    mov eax, 0xffa9bccb
    stosd
    scasd                           /* team: star_far's */
    scasd
    /* The glow: the middle shade at half strength, to nothing. Grass showing through adds its own green, which turned
     * blue clubs teal, so the glow carries that much less green: more towards the rim, where more grass shows. */
    sub dh, GLOW_GREEN_CENTRE
    jnc 4f
    mov dh, 0
4:  lea eax, [edx+0x81000000]
    stosd
    sub dh, GLOW_GREEN_RIM
    jnc 5f
    mov dh, 0
5:  lea eax, [edx+0x01000000]
    stosd
/* The team arrowheads run from the light to the dark shade; the smaller the star, the more both go over to one colour
 * for the solid far middle: some eighths of the way from the middle shade to the light or the dark one. The dark
 * shade's last bits say how many (blue) and which way (green). */
    lea edi, [ebp+MIX]
    mov eax, dword ptr [esi+3]
    mov dword ptr [edi], eax
    mov eax, dword ptr [esi]
    jmp star_far

/* ---- 0x3F4640: the clubs' shades and the draw's begin ---- */
.section .star_colour,"ax"
.global star_colours, star_begin, star_far_1, star_step, star_scale
star_colours:                       /* light, middle, dark (blue, green, red bytes) by art code, Houston, the fallback */
    .include "star_colours.inc"
star_begin:                         /* every register preserved */
    cmp dword ptr [ebp+BEGUN], 0
    jne 1f
    pushad
    mov esi, dword ptr [0x00ba28ac] /* controller material: known registered draw group */
    lea edi, [ebp+MAT]
    jmp star_begin_copy
1:  ret
star_far_1:
    movzx eax, byte ptr [esi+6]
    and eax, 7
    shl eax, 5
    call star_mix
    jmp star_far_2
star_step:
    .float 1.2566370614359172       /* 2 pi / 5 */
star_scale:
    .long STAR_SCALE_BITS            /* cm per design unit */

/* ---- 0x3DDD50 ---- */
.section .star_begin,"ax"
.global star_begin_copy, star_open
star_begin_copy:
    push 32
    pop ecx
    push 0                          /* identity world transform */
    push edi
    push 8                          /* NV097 quads */
    rep movsd
    or dword ptr [ebp+MAT+0x18], -1 /* white: the vertices carry the colour */
    and dword ptr [ebp+MAT+0x30], 0 /* untextured; no controller ring atlas */
    and dword ptr [ebp+MAT+0x60], 0xf0efffff /* both sides, no depth write */
    inc dword ptr [ebp+BEGUN]       /* ecx = 0: a diffuse colour per vertex */
    mov edx, 1                      /* retail world-space calling convention */
    call 0x0002d2a0
    popad
    ret
star_open:                          /* after the caller's pushad */
    pop edx
    mov eax, esp
    sub esp, FRAME
    and esp, -16
    lea ebp, [esp+0x80]
    mov dword ptr [ebp+OLD_ESP], eax
    xor ebx, ebx
    mov dword ptr [ebp+BEGUN], ebx
    jmp star_open_2

/* ---- 0x38B0D0 ---- */
.section .star_arms,"ax"
.global star_open_2, star_pass_done, star_arms, star_arm
star_open_2:
    mov dword ptr [ebp+VERT+4], 0x40b00000 /* 5.5 cm above the turf */
    jmp edx
star_pass_done:
    xor ebx, 1
    jnz frame_pass
    cmp dword ptr [ebp+BEGUN], ebx
    je 1f
    call 0x0002ca00
1:  mov esp, dword ptr [ebp+OLD_ESP]
    popad
    ret
star_arms:
    mov eax, offset star_glow
    test ebx, ebx
    jz 2f
    mov eax, offset star_solid
2:  mov dword ptr [ebp+LIST], eax
    push 4
    pop dword ptr [ebp+ARM]
star_arm:                           /* arms at 72 degree steps; arm 0 points down the field (-z), as every earlier star */
    mov esi, dword ptr [ebp+LIST]
    fild dword ptr [ebp+ARM]
    fmul dword ptr [star_step]
    fsincos
    fstp dword ptr [ebp+COS]
    fstp dword ptr [ebp+SIN]
    jmp star_group

/* ---- 0x31E650: the glow's geometry, one group's header ---- */
.section .star_glow,"ax"
.global star_glow, star_arm_done, star_group, star_far
star_glow:
    .include "star_glow.inc"
star_group:
    lodsd                           /* the group header */
    test eax, eax
    jz star_arm_done
    movzx edi, al
    add edi, ebp                    /* the colour pair */
    mov ecx, eax
    and ecx, 0xff00
    mov dword ptr [ebp+MIDDLE], ecx /* in 1/256 units */
    shr eax, 16
    jmp star_group_2
star_arm_done:
    dec dword ptr [ebp+ARM]
    jns star_arm
    popad                           /* star_draw's */
    ret
star_far:
    test byte ptr [esi+7], 1
    jz 1f
    mov eax, dword ptr [esi+6]
1:  mov dword ptr [edi+4], eax
    jmp star_far_1

/* ---- 0x387BD0: the vertices of one arm ---- */
.section .star_vertices,"ax"
.global star_vertex, star_shade, star_submit, star_far_2
star_vertex:
    movsx eax, byte ptr [esi]       /* near + (far - near) * FARNESS / 256, in 1/256 units */
    movsx edx, byte ptr [esi+2]
    call star_between
    imul eax, dword ptr [ebp+SIGN]
    mov dword ptr [ebp+U], eax
    movzx eax, byte ptr [esi+1]
    movzx edx, byte ptr [esi+3]
    call star_between
    mov dword ptr [ebp+R], eax
    add esi, 4
    fild dword ptr [ebp+U]
    fild dword ptr [ebp+R]          /* r, u */
    fld st(1)
    fmul dword ptr [ebp+COS]
    fld st(1)
    fmul dword ptr [ebp+SIN]
    faddp                           /* across the field: u cos + r sin */
    fmul dword ptr [star_scale]
    fadd dword ptr [ebp+MIDX]
    fstp dword ptr [ebp+VERT]
    fmul dword ptr [ebp+COS]
    fxch
    fmul dword ptr [ebp+SIN]
    fsubrp                          /* down the field: d = u sin - r cos */
    fld st(0)
    fmul dword ptr [star_scale]
    fadd dword ptr [ebp+MIDZ]
    fstp dword ptr [ebp+VERT+8]
    mov eax, dword ptr [edi]
    mov dword ptr [VERTEX_COLOUR], eax
    cmp eax, dword ptr [edi+4]
    jne star_shade
    fstp st(0)                      /* one flat colour */
star_submit:
    mov ecx, ebp
    call 0x0002ca70                 /* real inline vertex submission, no GPU stub in game */
    dec ebx
    jnz star_vertex
    jmp star_half_done
star_shade:                         /* first + (second - first) * t / 256 */
    mov eax, dword ptr [ebp+RATE]
    test eax, eax
    jz 3f
    fild dword ptr [ebp+MIDDLE]     /* t = 128 + rate * (d + middle cos) / 64: 0 at the top of an arrowhead */
    fmul dword ptr [ebp+COS]
    faddp
    fimul dword ptr [ebp+RATE]
    fistp dword ptr [ebp+T]
    mov eax, dword ptr [ebp+T]
    sar eax, 14
    sub eax, -128
    call star_clamp                 /* the far shape reaches past the gradient: hold its ends */
    jmp 4f
3:  fstp st(0)                      /* the glow: 0 at the centre, 256 at the rim */
    cmp dword ptr [ebp+R], 1
    sbb eax, eax
    inc eax
    shl eax, 8
4:  call star_mix
    jmp star_submit
star_far_2:
    mov dword ptr [edi+4], eax      /* the far colour */
    mov eax, dword ptr [esi]
    call star_far_end
    mov dword ptr [ebp+PAIRS+0x18], eax
    mov eax, dword ptr [esi+6]
    call star_far_end
    mov dword ptr [ebp+PAIRS+0x1c], eax
    jmp star_arms

/* ---- 0x2C9110: how large the star is on the screen ---- */
.section .star_shape,"ax"
.global star_size, star_metre
star_metre:
    .float 100
star_size:                          /* esi = entity, edx = its body; eax, ecx, edx and flags change */
    fld dword ptr [edx+0x138]
    fadd dword ptr [edx+0x238]
    fmul dword ptr [0x004e4184]
    fstp dword ptr [ebp+MIDZ]
    push esi
    push edi
    lea edi, [ebp+SCREEN]
    xor esi, esi                    /* the middle, a metre across the field from it, a metre down the field from it */
1:  fld dword ptr [ebp+MIDX]
    cmp esi, 1
    jne 2f
    fadd dword ptr [star_metre]
2:  fstp dword ptr [ebp+VERT]
    fld dword ptr [ebp+MIDZ]
    cmp esi, 2
    jne 3f
    fadd dword ptr [star_metre]
3:  fstp dword ptr [ebp+VERT+8]
    call 0x0002adb0                 /* the scene's camera */
    mov ecx, eax
    lea edx, [ebp+VERT]
    push edi
    call 0x0002ab40                 /* world to screen pixels; leaves 1/depth on the x87 stack */
    fstp st(0)
    add edi, 16
    inc esi
    cmp esi, 3
    jb 1b
    jmp star_size_2

/* ---- 0x3DE4B0: the stars' geometry and small steps of the above ---- */
.section .star_solid,"ax"
.global star_solid, star_between, star_far_end, star_clamp
star_solid:
    .include "star_solid.inc"
star_between:                       /* eax = 256 eax + (edx - eax) * FARNESS */
    sub edx, eax
    imul edx, dword ptr [ebp+FARNESS]
    shl eax, 8
    add eax, edx
    ret
star_far_end:
    mov dword ptr [edi], eax
    mov eax, dword ptr [ebp+FARNESS]
    jmp star_mix
star_clamp:                         /* eax to 0..256; edx changes */
    cdq
    not edx
    and eax, edx
    cmp eax, 256
    jbe 1f
    mov eax, 256
1:  ret

/* ---- 0x3E2070: the rest of both ---- */
.section .star_steps,"ax"
.global star_size_2, star_group_2, star_half, star_half_done, star_mix
star_size_2:                        /* FARNESS from the pixels the square metre covers */
    fld dword ptr [ebp+SCREEN+16]
    fsub dword ptr [ebp+SCREEN]
    fld dword ptr [ebp+SCREEN+36]
    fsub dword ptr [ebp+SCREEN+4]
    fmulp
    fld dword ptr [ebp+SCREEN+32]
    fsub dword ptr [ebp+SCREEN]
    fld dword ptr [ebp+SCREEN+20]
    fsub dword ptr [ebp+SCREEN+4]
    fmulp
    fsubp
    fabs
    fistp dword ptr [ebp+FARNESS]
    mov eax, NEAR_AREA
    sub eax, dword ptr [ebp+FARNESS]
    call star_clamp
    mov dword ptr [ebp+FARNESS], eax
    pop edi
    pop esi
    ret
star_group_2:                       /* al = rate, ah = count and the mirror bit */
    movzx ecx, al
    mov dword ptr [ebp+RATE], ecx
    movzx ecx, ah
    mov dword ptr [ebp+COUNT], ecx
    mov dword ptr [ebp+POINTS], esi
    push 1
    pop dword ptr [ebp+SIGN]
star_half:
    mov ebx, dword ptr [ebp+COUNT]
    and ebx, 0x7f
    jmp star_vertex
star_half_done:
    btr dword ptr [ebp+COUNT], 7
    jnc star_group
    mov esi, dword ptr [ebp+POINTS] /* the left half */
    neg dword ptr [ebp+SIGN]
    jmp star_half
star_mix:                           /* first + (second - first) * eax / 256 of the two colours at edi: into the diffuse colour, */
    mov dword ptr [ebp+T], eax      /* and opaque in eax; ecx and edx change */
    push 3
    pop ecx
1:  movzx eax, byte ptr [edi+ecx]
    movzx edx, byte ptr [edi+ecx+4]
    sub edx, eax
    imul edx, dword ptr [ebp+T]
    sar edx, 8
    add eax, edx
    mov byte ptr [ecx+VERTEX_COLOUR], al
    dec ecx
    jns 1b
    mov eax, dword ptr [VERTEX_COLOUR]
    or eax, 0xff000000
    ret
