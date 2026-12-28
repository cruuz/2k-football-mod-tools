/* Assembly stubs for nfl2k5_stadium_sound (beta 81). page 0x154F000: nothing here is ever written at run time. */

.intel_syntax noprefix

.section .text.config, "ax"
.globl ss_config
.align 4
ss_config:
    .long 0x444E5353    /* "SSND" */
    .long 1             /* version */
    .long 0             /* state page (installer) */
    .long 0             /* clip table (installer) */

.section .text.stubs, "ax"

/* New down (0x94A7A, retail: jmp 0x1C4010). The routine sets the crowd up for the next play. */
.globl ss_new_down_stub
ss_new_down_stub:
    pushad
    call ss_new_down
    popad
    mov eax, 0x001C4010
    jmp eax

/* unsigned ss_call_touchdown(void): the stadium announcer's short "Touchdown, <club>!" (key 0x24D0), then a mark for its
 * end: script actions CF, CE 24D0 00 00, D0 and D2, as the retail first down entry does it. 0: no loudspeakers.
 * Retail 0x13BD80 asks 0x67120 which of a key's two sets to use, and at a home touchdown that is the long recording with
 * its own music. So this enters 0x13BD80 behind that question (0x13BE17), in the same frame, with set 0: the short lines. */
.globl ss_call_touchdown
ss_call_touchdown:
    mov eax, [0x00BBEF40]
    test eax, eax
    jz 1f
    mov eax, 0x0013BD20
    call eax
    push 0
    call .Lshort_line                   /* pops its stack argument */
    mov eax, 0x0013BD40
    call eax
    mov eax, 0x0013BE70
    jmp eax
1:  ret
.Lshort_line:
    push ebp
    mov ebp, esp
    sub esp, 8
    push ebx
    push esi
    push edi
    mov ebx, 0x24D0
    mov [ebp-8], ebx
    mov dword ptr [ebp-4], 0x45FA0000
    and dword ptr [0x00BC426C], 0
    mov esi, 0x00B72D6C                 /* what 0xD0940 returns */
    mov edi, [0x00AA20BC]
    xor eax, eax                        /* set 0 */
    mov ecx, 0x0013BE17
    jmp ecx

/* void ss_stream(const void *bank, unsigned start, unsigned end): the tail of the stadium music player 0x254EB0
 * with our own bank instead of the song bank (same frame, same calls, same order). */
.globl ss_stream
ss_stream:
    push ebp
    mov ebp, esp
    and esp, 0xfffffff8
    sub esp, 0x3fc
    push ebx
    push esi
    push edi
    mov eax, 0x00254E20                 /* stop what the stadium music player is playing */
    cmp dword ptr ds:[0x00C17A50], 0
    je 1f
    call eax
1:  mov eax, [ebp + 16]
    mov dword ptr ds:[0x00C17A58], eax
    mov dword ptr ds:[0x00C17A54], 0
    mov ecx, [ebp + 8]
    mov edx, [ebp + 12]
    mov [esp + 0x0c], ecx               /* {bank, start, end} */
    mov [esp + 0x10], edx
    mov [esp + 0x14], eax
    mov dword ptr ds:[0x00C17A50], 1
    lea ecx, [esp + 0x30]
    mov eax, 0x00245460
    call eax
    lea edx, [esp + 0x0c]
    lea ecx, [esp + 0x30]
    push 0
    mov eax, 0x00245480
    call eax
    lea ecx, [esp + 0x30]
    push 0
    mov edx, 0x00254DD0                 /* the player's own "finished" callback */
    mov eax, 0x00245550
    call eax
    mov ecx, dword ptr ds:[0x00C17A5C]
    xor edx, edx
    mov eax, 0x000CF0F0
    call eax
    test eax, eax
    jne 2f
    mov ecx, dword ptr ds:[0x00C17A5C]
    mov eax, 0x000CF1B0
    call eax
    mov ecx, dword ptr ds:[0x00C17A5C]
    lea edx, [esp + 0x30]
    mov eax, 0x000CF150
    call eax
2:  pop edi
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
