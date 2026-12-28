/* 0x899B4, in 0x89930 (presentation script command 82): the scene gives the eyes to one team mate of the man a controller
   steers (the one farthest from the point it measures from). When nobody is steered (MyPlayer on the bench) ESI is 0 here and the game of
   2004 read through it. Then the scene leaves by its own way out, as it does for a side without men. The rest is the old
   walk to the first man who takes part, in one loop. */
    .intel_syntax noprefix
    .text
    .globl _start
_start:
    test esi, esi
    jz out
    mov esi, [esi+0x38]
    mov edx, [esi+4]
next:
    test edx, edx
    jz out
    mov eax, [edx+0x48]
    test eax, eax
    jz found
    mov edx, [edx+0x34]
    jmp next
    .set found, _start+0x3C             /* 0x899F0 */
    .set out, _start+0xCF               /* 0x89A83 */
