.intel_syntax noprefix
.globl hook_build, hook_move, hook_draw, hook_drop
hook_build:            # instead of the call to 0x52970 at 0x5411C
    call build
    test eax, eax
    jnz 1f
    mov eax, 0x52970   # dry game, or no memory for our block: the game's own block
    jmp eax
1:  ret
hook_move:             # first bytes of 0x54140 (float dt, int mode), ret 8
    .att_syntax
    cmpl $0, ST+0x64
    .intel_syntax noprefix
    je 1f
    push dword ptr [esp+4]
    call move
    add esp, 4
    ret 8
1:  push ebp
    mov ebp, esp
    and esp, 0xfffffff0
    mov eax, 0x54146
    jmp eax
hook_draw:             # first bytes of 0x52A80
    .att_syntax
    cmpl $0, ST+0x64
    .intel_syntax noprefix
    je 1f
    jmp draw
1:  push ebp
    mov ebp, esp
    and esp, 0xfffffff0
    mov eax, 0x52a86
    jmp eax
hook_drop:             # instead of the call to 0x52A50 at 0x5354C
    call drop
    mov eax, 0x52a50
    jmp eax
