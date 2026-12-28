# 0x11D500, load play file ECX: only a number whose own file was written. Otherwise the answer is the one for a play
# that has no file (0x11D56C: 0), and nothing in memory is touched.
    .intel_syntax noprefix
    .set clip_list, 0x00BB4B00
    .set clip_plays, 0x00BB5B00
    .set clip_current, 0x00BB6B00
    .globl _start
_start:
    cmp dword ptr [ecx*4 + clip_list], 1
    jne 0x11D56C
    sub esp, 0x40
    push ecx                                    # the number for the name; the name's 0x40 bytes lie above it
    mov eax, esp
    push esi
    push edi
    mov esi, ecx
    push eax
    mov edx, 0xE72A1C
    lea edi, [esp + 0x10]
    mov ecx, edi
    call 0x4A400
    push edi
    call 0x11D410
    mov edi, eax
    call 0xCCFF0
    cmp [esi*4 + clip_plays], eax
    mov eax, edi
    je 1f
    xor edi, 1
    mov [clip_current], edi
1:  pop edi
    pop esi
    add esp, 0x44
    ret
