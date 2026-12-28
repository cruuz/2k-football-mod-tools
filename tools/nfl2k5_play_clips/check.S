# 0x11D476, in the reader of a play file (and of current.tr): wait for the disk, then look at the recording's head before
# its list is walked. The head names its own first byte (head + 0x84); a recording from another place in memory does not.
    .intel_syntax noprefix
    .set recording, 0x00B61638
    .globl _start
_start:
1:  mov eax, [esp + 4]
    test eax, eax
    jne 2f
    call 0x38F50
    jmp 1b
2:  dec eax
    jne 3f                                      # a read error: half a file may lie over the head
    mov ecx, [recording]
    lea eax, [ecx + 0x84]
    cmp [ecx], eax
    jne 3f
    inc esi
    push 0
    call 0x568B0
    jmp 9f
3:  call 0x84C80                                # an empty recording in its place, as at the game's start
    .skip 0x11D4AB - 0x11D476 - (. - _start), 0x90
9:
