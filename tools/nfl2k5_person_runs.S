/* The person's running game (USA retail XBE), b81: called runs of a team on which a person controls a man.
 * Every place asks person_run first and otherwise does exactly what the original did:
 *   contest   0x2D42DE in 0x2D4250 (jmp; both men of a contest: block, broken block, tackle). With a person's team against the computer's the
 *             original gives the computer's man a random charged move and the person's team nothing. Here a charged move counts only for the
 *             one who really has it, as between two computers, and the person's blocker or back may get one by his own rating
 *             (k_hold x Run Blocking, k_break x Break Tackle).
 *   slider    0x231877, 0x232263 (Blocking) and 0x1D9EF2, 0x1D91C5 (Running) (call 0x17B8F0): the slider counts as at least k_floor.
 *   ratings   0x17B940 (jmp, 7 bytes): the average of sliders by which 0x17B010 moves every rating of a team's men up or down (and the
 *             other team's the other way). Read for a person it counts as at least k_rating.
 *   turned    0x230A19: a defender has to turn away from his blocker by 120 degrees to free himself, as a person's own defenders do.
 * person_run keeps every register but EAX, ECX and EDX. ZF clear = yes.
 * Built by tools/nfl2k5_cpu_ai_assemble.py into mod_editor/core/nfl2k5_person_runs_code.py */
.intel_syntax noprefix
.text
.global contest, ratings, blocking, running, turned, k_blocking, k_running, k_rating, k_hold, k_break
person_run:
    cmp dword ptr [0xe602bc], 4              /* a called run */
    jne 8f
    mov ecx, [0xe60280]                      /* the team in possession, its men on the field are a list */
    test ecx, ecx
    je 8f
    mov ecx, [ecx+4]
1:  test ecx, ecx
    je 9f                                    /* nobody: ZF set */
    mov edx, [ecx+0xc]
    cmp dword ptr [edx], -1                  /* the number of the pad, -1 = the computer */
    jne 9f                                   /* ZF clear */
    mov ecx, [ecx+0x30]
    jmp 1b
8:  xor ecx, ecx
9:  ret
contest:                                     /* inside 0x2D4250: ESI = the second man, EDI = 0, EDX = the mark of the first man's team */
    push edx
    push ecx
    call person_run
    pop ecx
    pop edx
    jne 1f
    mov eax, [esi+0x38]
    cmp eax, edi
    push 0x2d42e3
    ret
1:  mov eax, [esi+0x10]                      /* the charged move of the second man, as at 0x2D42F7 */
    mov eax, [eax+0x90]
    and eax, 3
    dec eax
    mov [esp+0x10], edi
    jne 2f
    mov [esp+0x10], ebp
2:  mov edx, [0xe60280]
    push ebx
    lea ebx, [esp+0x14]
    cmp [esi+0x38], edx                      /* which of the two has the ball's side: the second, */
    mov eax, esi
    je 4f
    lea ebx, [esp+0x10]
    mov eax, [edx+4]                         /* or the first, known here by his block only */
3:  test eax, eax
    je 6f
    cmp [eax+0x10], ecx
    je 4f
    mov eax, [eax+0x30]
    jmp 3b
4:  push dword ptr [k_break]
    mov edx, 0xc                             /* Break Tackle at a tackle: asked from 0x1D9E52, 0x1DBCBD, 0x1DFE45, 0x284603 */
    mov ecx, [esp+0x1c]
    sub ecx, 0x1d0000
    cmp ecx, 0x10000
    jb 5f
    cmp ecx, 0xb4608
    je 5f
    mov ecx, [k_hold]                        /* everything else is a block (line play asks from its own code) */
    mov [esp], ecx
    mov edx, 0xf                             /* Run Blocking */
5:  mov ecx, [eax+0x3c]
    push 0x104
    mov eax, 0x17b010
    call eax
    fmul dword ptr [esp]
    fstp dword ptr [esp]
    mov ecx, 0xe5fca0
    mov eax, 0x48b90
    call eax
    fcomp dword ptr [esp]
    fnstsw ax
    pop ecx
    test ah, 1
    je 6f
    mov [ebx], ebp                           /* his own charged move */
6:  pop ebx
    push 0x2d4310
    ret
running:                                     /* ECX: which one, EDX: the person's column */
    push dword ptr [k_running]
    jmp 3f
blocking:
    push dword ptr [k_blocking]
3:  mov eax, 0x17b8f0
    call eax
    push edx
    call person_run
    pop edx
    je 1f
    fld dword ptr [esp]
    fcom st(1)
    fnstsw ax
    test ah, 1                               /* the floor is below the slider */
    jne 2f
    fxch st(1)
2:  fstp st(0)
1:  pop eax
    ret
ratings:                                     /* ECX: which ones, EDX: the person's column, one stack argument */
    test edx, edx
    je 5f
    push edx
    push ecx
    call person_run
    pop ecx
    pop edx
    je 5f
    push dword ptr [esp+4]
    call 5f
    fld dword ptr [k_rating]
    fcom st(1)
    fnstsw ax
    test ah, 1
    jne 2f
    fxch st(1)
2:  fstp st(0)
    ret 4
5:  mov eax, ecx                             /* the seven bytes of the original */
    xor ecx, ecx
    sub esp, 8
    push 0x17b947
    ret
turned:                                      /* EDX = 1: free himself only from 120 degrees on (what the mark of his own team would say) */
    push eax
    push ecx
    call person_run
    pop ecx
    pop eax
    mov edx, 1
    jne 1f
    mov edx, [ecx+0x30]
1:  test edx, edx
    ret
.balign 4
k_blocking: .float 1.0
k_running:  .float 1.0
k_rating:   .float 0.75
k_hold:     .float 0.0
k_break:    .float 0.0
