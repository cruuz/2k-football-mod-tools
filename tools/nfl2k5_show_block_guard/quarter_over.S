/* 0xB8B30: the event 0x16, "quarter over" (called only by the clock tick, 0x55C13). It counts in state 0x15 alone: a
   second one, sent late by the referee scene or by the 100.2 second limit, finds the next quarter's state and ends here.
   The four entries of the table 0xB8B84 stand behind the routine; the second quarter's is the way out now (its own site). */
    .intel_syntax noprefix
    .text
    .globl _start
_start:
    cmp dword ptr ds:[0xE602B8], 0x15
    jne out
    mov eax, dword ptr ds:[0xE602C4]
    lea ecx, [eax-1]
    cmp ecx, 3
    ja overtime
    jmp dword ptr [ecx*4+0xB8B84]
    .set overtime, _start+0x38          /* 0xB8B68, nfl2k5_overtime's */
    .set out, _start+0x52               /* 0xB8B82, ret */
