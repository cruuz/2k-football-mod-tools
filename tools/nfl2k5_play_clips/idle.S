# 0x11D2A0, wait until the disk is idle. A file that is only open is closed; the answer may not speak for play 0.
    .intel_syntax noprefix
    .set clip_count, 0x00BB4A08
    .set clip_state, 0x00BB4A00
    .set clip_file, 0x00BB4A10
    .globl _start
_start:
    call 0x11D0A0
    test eax, eax
    je 9f
    mov eax, [clip_state]
    test eax, eax
    je 9f
1:  call 0x38F50
    cmp dword ptr [clip_state], 2
    jne 2f
    push [clip_count]                           # a number that no play has yet (2004: 0, the first play's)
    mov edx, 0x11CFD0
    mov ecx, offset clip_file
    mov dword ptr [clip_state], 4
    call 0x48FD0
    test eax, eax
    je 3f
2:  mov eax, [clip_state]
    test eax, eax
    jne 1b
    ret
3:  mov dword ptr [clip_state], 0
9:  ret
