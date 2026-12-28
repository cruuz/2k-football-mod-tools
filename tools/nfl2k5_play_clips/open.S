# 0x11D230, a play begins: open the next number's file, and remember that number.
    .intel_syntax noprefix
    .set clip_count, 0x00BB4A08
    .set clip_state, 0x00BB4A00
    .set clip_opened, 0x00BB4A0C
    .set clip_file, 0x00BB4A10
    .globl _start
_start:
    sub esp, 0x44
    call 0x11D0A0
    test eax, eax
    je 9f
    mov eax, [clip_state]
    test eax, eax
    jne 9f
    mov eax, [clip_count]
    mov [clip_opened], eax
    lea ecx, [esp]
    push ecx
    mov edx, 0xE72A1C
    lea ecx, [esp + 8]
    mov [esp + 4], eax
    call 0x4A400
    push 0
    push 0x11D050
    push 0xE72A3C
    lea edx, [esp + 0x10]
    mov ecx, offset clip_file
    mov dword ptr [clip_state], 1
    call 0x48F70
    test eax, eax
    jne 9f
    mov [clip_state], eax
9:  add esp, 0x44
    ret
