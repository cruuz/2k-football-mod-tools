/* The computer's ball carrier in the open field (USA retail XBE), b81: his speed burst comes and goes instead of never ending.
 * Site: 0x1AB944 "call 0x2E1A70" (now "call limit") in 0x1AB850, which says whether a computer player taps the burst (command 0x16);
 * this is its branch for the ball carrier himself (ESI = EDI = carrier): yes whenever his nearest opponent is behind him, so without end.
 * After a change of possession on a scrimmage down, after a catch and on a called run, he may tap only during the first part of every k_period seconds.
 * ECX is the original call's argument. EAX, EDX and the SSE registers are free there; every other register is preserved.
 * Built by tools/nfl2k5_cpu_ai_assemble.py into mod_editor/core/nfl2k5_carrier_burst_code.py */
.intel_syntax noprefix
.text
.global limit, k_period, k_return, k_catch, k_run
.set CLOCK_PTR, 0xe6029c                     /* [ptr]+0x10 = seconds since the snap */
limit:
    mov eax, [edi+0xc]
    cmp dword ptr [eax], -1
    jne 8f                                   /* a person's own player */
    mov edx, [0xe602bc]
    sub edx, 4
    cmp edx, 1
    ja 8f                                    /* kicks and punts */
    movss xmm0, [k_return]
    mov eax, [0xe60280]                      /* the team in possession: changes at the interception or recovery */
    cmp eax, [0xe60288]                      /* the team that snapped the ball */
    jne 1f
    mov eax, [edi+0x3c]
    cmp byte ptr [eax+0x35], 0
    je 8f                                    /* the quarterback runs himself */
    movss xmm0, [k_run]
    dec edx
    jnz 1f                                   /* a called run */
    movss xmm0, [k_catch]
1:  mov eax, [CLOCK_PTR]
    movss xmm1, [eax+0x10]
    divss xmm1, [k_period]
    cvttss2si eax, xmm1
    cvtsi2ss xmm2, eax
    subss xmm1, xmm2                         /* the part of the current period that is over */
    comiss xmm0, xmm1
    ja 8f
.ifdef COUNT
    inc dword ptr [COUNT]
.endif
    pop eax                                  /* no tap now */
    mov eax, 0x1aba84
    jmp eax
8:  mov eax, 0x2e1a70
    jmp eax
.balign 4
k_period:   .float 3.5
k_return:   .float 0.3
k_catch:    .float 2.0                       /* above 1: no limit */
k_run:      .float 2.0
