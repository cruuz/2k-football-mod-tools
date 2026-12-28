/* A person's quarterback who runs past the line on a pass play can break one tackle (USA retail XBE), b81.
 * In the original the first man who gets him past the line always brings him down: 0x1D9E99 to 0x1D9EB8 in the tackle test 0x1D9C50
 * (pass play, the man in the quarterback's place, past the line) says yes without the roll every other runner has.
 * One site: its last jump, 0x1D9EB8 "je tackled" (now "je escape"), so everybody else never comes here.
 * ESI = runner, EBX = tackler; EAX, ECX, EDX, EDI and the x87 stack are free there (both ways out restore EDI and EBX themselves).
 * He gets a chance only when a person controls him, he runs (motions 1 and 0x16), the tackler is slower and comes from behind, no
 * second defender is within one and a half yards and he has not broken one on this play:
 *   chance = (his Speed - the tackler's) x (his Agility + Break Tackle - 70) / 4000, 35 % at most.
 * state: where the line was (its bits + 1) and the seconds since the snap when he last broke one; the same line and a later second = this play.
 * Built by tools/nfl2k5_cpu_ai_assemble.py into mod_editor/core/nfl2k5_qb_break_code.py */
.intel_syntax noprefix
.text
.global escape
.set ENOUGH, 0x4692f9bb                    /* 18812.9: (one and a half yards)^2 in square centimetres; for the tackler 21 cm behind him at 9 m/s */
escape:
    mov eax, [esi+0xc]
    cmp dword ptr [eax], -1                  /* the number of the pad, -1 = the computer */
    je down
    mov eax, [esi+0x10]
    mov eax, [eax+4]
    mov al, [eax+3]
    cmp al, 1                                /* he runs */
    je 1f
    cmp al, 0x16                             /* or bursts */
    jne down
1:  mov ecx, [esi+0x3c]
    mov edx, [ebx+0x3c]
    movzx eax, byte ptr [ecx+0x36]           /* Speed */
    movzx edx, byte ptr [edx+0x36]
    sub eax, edx
    jle down
    movzx edi, byte ptr [ecx+0x37]           /* Agility */
    movzx edx, byte ptr [ecx+0x41]           /* Break Tackle */
    lea edi, [edi+edx-70]
    imul edi, eax                            /* the chance in 4000ths, not above 0 = none */
    mov edx, [esi+0x18]                      /* his body: place +0x30, speed +0x40, 16 byte aligned */
    mov ecx, [ebx+0x38]                      /* the tackler's team, its players on the field */
    mov ecx, [ecx+4]
2:  cmp dword ptr [ecx+0x48], 0              /* only men on the field have a body */
    jne 6f
    mov eax, [ecx+0x18]
    movaps xmm0, [edx+0x30]
    subps xmm0, [eax+0x30]                   /* from the defender to him */
    cmp ecx, ebx
    jne 3f
    mulps xmm0, [edx+0x40]                   /* the tackler: how far behind him, times his speed */
    jmp 4f
3:  mulps xmm0, xmm0                         /* another one: the distance squared */
4:  movhlps xmm1, xmm0
    addss xmm0, xmm1
    movd eax, xmm0
    cmp eax, ENOUGH                          /* floats compare like whole numbers here, one below 0 is less */
    jl down
6:  mov ecx, [ecx+0x34]
    test ecx, ecx
    jnz 2b
    mov ecx, 0xe5fca0
    call random                              /* 0 to 1 */
    push 4000
    fimul dword ptr [esp]
    fistp dword ptr [esp]
    pop eax
    cmp eax, edi
    jge down
    cmp eax, 1400                            /* 35 % at most */
    jge down
    mov eax, [0xe602ec]
    mov edx, [eax+0x18]                      /* the line */
    inc edx                                  /* never 0: at midfield it is 0.0, the empty state */
    mov eax, [0xe6029c]
    mov eax, [eax+0x10]                      /* seconds since the snap, never negative */
    mov ecx, offset state
    cmp edx, [ecx]
    jne 5f
    cmp eax, [ecx+4]
    jl 5f                                    /* earlier than that: another play from the same line */
down:
    jmp tackled                              /* he has broken one on this play */
5:  mov [ecx], edx
    mov [ecx+4], eax
    jmp broken
