# 0x11D110, a play is over: hand its recording to the disk under the play's own number.
    .intel_syntax noprefix
    .set clip_count, 0x00BB4A08      # number of the next play file
    .set clip_state, 0x00BB4A00      # 0 idle, 1 opening, 2 open, 3 writing, 4 closing
    .set clip_good, 0x00BB4A04       # what the close answer writes into the list
    .set clip_opened, 0x00BB4A0C     # the number the open file has (dword that no program word names)
    .set clip_list, 0x00BB4B00       # 1 = this number's file holds this play
    .set clip_plays, 0x00BB5B00      # the play's name
    .set clip_file, 0x00BB4A10
    .globl _start
_start:
    mov eax, [clip_count]
    push edi
    mov edi, eax
    cmp edi, 0x3FF                              # the lists have 0x400 places
    jl 1f
    mov eax, 0x3FF
    pop edi
    ret
1:  inc eax
    mov [clip_count], eax
    and dword ptr [edi*4 + clip_list], 0        # first of all: an empty or unsaved play keeps nothing of an older game
    or dword ptr [edi*4 + clip_plays], -1       # and no name, until it has a recording
    call 0x11D0A0
    test eax, eax
    je 9f
    xor ecx, ecx
    call 0x849D0
    mov ecx, eax
    call 0x56780
    fcomp dword ptr ds:[0x4E4180]
    fnstsw ax
    test ah, 0x44
    jnp 9f
    mov eax, ds:[0xE602EC]
    mov ecx, [eax + 0x98]
    test ecx, ecx
    je 2f
    add eax, 0x90
    je 2f
    mov eax, ds:[0xE53804]
    jmp 3f
2:  call 0xCCFF0
3:  mov [edi*4 + clip_plays], eax
    cmp dword ptr [clip_state], 2
    jne 9f
    push edi                                    # the number the answers write to
    xor ecx, ecx
    cmp edi, [clip_opened]
    je 4f
    mov [clip_good], ecx                        # the open file is an earlier play's: close it, this play is not kept
    call 0x11D021
    jmp 9f
4:  push 0x11D010
    mov dword ptr [clip_state], 3
    mov dword ptr [clip_good], 1
    call 0x84CC0
    push eax
    xor ecx, ecx
    push ecx
    push ecx
    call 0x84D20
    mov edx, eax
    mov ecx, offset clip_file
    call 0x49020
    test eax, eax
    jne 9f
    mov dword ptr [clip_state], 2
9:  mov eax, edi
    pop edi
    ret
