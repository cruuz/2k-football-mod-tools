/* A ball that reaches an open receiver gets the catch roll (USA retail XBE), b81.
 * The original rolls a catch only for a ball that meets the hands (or, on some motions, one arm) inside +-0.15 seconds of the
 * planned catch; a ball that meets the other arm, the shoulder or the chest first, or passes just beside the hands, falls.
 * Two sites, both for the team in possession on its own called pass, in front of the ball's first touch by anybody and with
 * no defender within two yards at that moment:
 *   0x1C6100 (contact test of one player; its only caller is 0x1C7DAC) jumps to touch: which parts the ball meets now.
 *            Arm, shoulder, chest and hip count like the hands, also early, once his catch motion is under way (a
 *            bullet into the flat); a ball that has just passed counts within k_radius centimetres of the hands and arms. A leg or
 *            anything else: the ball goes on.
 *   0x1E6360 (is this the moment and the hand of the catch) jumps to timing: yes for him.
 * The roll itself, its odds, and every other player keep the original program. EAX, ECX, EDX and the SSE registers are free at the
 * sites; every other register is preserved.
 * Built by tools/nfl2k5_cpu_ai_assemble.py into mod_editor/core/nfl2k5_open_catch_code.py */
.intel_syntax noprefix
.text
.global touch, timing, k_clear, k_over, k_after, k_now, k_radius
.set HANDS, 0x420000                         /* both hands */
.set ARMS, 0x7bc000                          /* hands, forearms, upper arms, shoulders */
.set BODY, 0x7ffe01                          /* those, head, chest and hip */
touch:
    push edi
    push esi
    mov esi, eax
    push dword ptr [esp+0x14]                /* the same three arguments again */
    push dword ptr [esp+0x14]
    push dword ptr [esp+0x14]
    call real
    mov edi, eax
    mov ecx, ebx
    call open
    test eax, eax
    jz 9f
    test edi, HANDS
    jnz 3f
    test edi, edi
    jnz 2f
    ucomiss xmm3, [k_now]                    /* XMM3 = seconds until the planned catch, from open */
    ja 9f
    ucomiss xmm3, [k_after]
    jbe 9f
    push dword ptr [k_radius]                /* a larger ball for one more test */
    push dword ptr [esp+0x14]
    push dword ptr [esp+0x14]
    mov eax, esi
    call real
    mov edi, eax
    test edi, ARMS
    jz 8f
2:  test edi, BODY
    jz 8f
3:  mov ecx, ebx
    call allowed                             /* parts that may catch on this motion */
    mov edi, eax
    jmp 9f
8:  xor edi, edi
9:  mov eax, edi
    pop esi
    pop edi
    ret 12
real:                                        /* the original contact test */
    push ebx
    push esi
    mov esi, [eax+4]
    jmp contact_rest
timing:
    push edx
    push ecx
    call open
    pop ecx
    pop edx
    test eax, eax
    jnz 1f
    push ecx
    mov eax, [ecx+0x10]
    push esi
    jmp timing_rest
1:  ret
open:                                        /* ECX = player: EAX = 1 and XMM3 when the repair is his */
    call pass
    jnz 8f
    cmp dword ptr [0xe3c020], 0              /* somebody has touched this ball */
    jne 8f
    mov eax, [ecx+0x10]
    mov eax, [eax+4]
    movzx eax, byte ptr [eax+3]
    sub eax, 5                               /* 5, 6, 7: a catch motion */
    cmp eax, 2
    ja 8f
    push ecx
    call until
    fstp dword ptr [esp]
    movss xmm3, [esp]
    pop eax
    ucomiss xmm3, [k_over]
    jbe 8f
clear:                                       /* no defender within k_clear */
    push esi
    mov edx, [ecx+0x18]
    mov esi, [0xe60284]                      /* the defending team, its players on the field */
    mov esi, [esi+4]
1:  test esi, esi
    jz 3f
    cmp dword ptr [esi+0x48], 0
    jne 2f
    mov ecx, [esi+0x18]
    movups xmm0, [ecx+0x30]
    movups xmm1, [edx+0x30]
    subps xmm0, xmm1
    mulps xmm0, xmm0
    movhlps xmm1, xmm0
    addss xmm0, xmm1
    ucomiss xmm0, [k_clear]
    jb 4f
2:  mov esi, [esi+0x34]
    jmp 1b
3:  pop esi
    xor eax, eax
    inc eax
    ret
4:  pop esi
8:  xor eax, eax
    ret
pass:                                        /* the offense on its own called pass */
    cmp dword ptr [0xe602c0], 4
    jne 1f
    mov eax, [ecx+0x38]
    cmp eax, [0xe60280]
1:  ret
.balign 4
k_clear:   .float 33445.0                    /* (two yards)^2, square centimetres */
k_over:    .float -0.3
k_after:   .float -0.15
k_now:     .float 0.02
k_radius:  .float 20.0
