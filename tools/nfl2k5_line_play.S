# Line play (beta 81): contact roll for a person's charged rusher, and a lineman's reach in pass protection.
.intel_syntax noprefix
.section .text
.globl charge_share, charge_add, set_reach, k_charge, k_reach, k_set, code_end

# call at 0x232F15 (__thiscall 0x22F940, one stack argument): the share of contacts a charged rusher wins without a roll.
# [esp+0x1C] is the defender. Steered by a person: no such share.
charge_share:
    mov eax, [esp+0x1C]
    mov eax, [eax+0x0C]
    cmp dword ptr [eax], 0
    jl 1f
    xor eax, eax
    ret 4
1:  jmp charge_share_retail

# call at 0x2303D4 (0x2D4250 returns the charge of ECX, 0..1): retail then multiplies by 0.6.
charge_add:
    push ecx
    call charge_retail
    pop ecx
    mov ecx, [ecx+0x0C]
    cmp dword ptr [ecx], 0
    jl 1f
    fmul dword ptr [k_charge]
1:  ret

# jump at 0x23EB9A: one step of a free lineman in his pass set. EBX the lineman, [esp+0x24] the man he is assigned.
# Within reach and not beaten yet, ask the game's own contact check, as if their arms had met.
.balign 16
set_reach:
    mov edx, [esp+0x24]
    test edx, edx
    je 9f
    cmp dword ptr ds:[0x00E602BC], 5
    jne 9f
    mov eax, [edx+0x18]
    mov ecx, [ebx+0x18]
    fld dword ptr [eax+0x30]
    fsub dword ptr [ecx+0x30]
    fmul st(0), st(0)
    fld dword ptr [eax+0x38]
    fsub dword ptr [ecx+0x38]
    fmul st(0), st(0)
    faddp st(1), st(0)
    fcomp dword ptr [k_reach]
    fnstsw ax
    test ah, 1
    je 9f
    mov eax, [edx+0x18]
    mov edx, ds:[0x00E5FC00]
    mov edx, [edx+0x14]
    test edx, edx
    je 9f
    fld dword ptr [eax+0x30]
    fsub dword ptr [edx]
    fmul st(0), st(0)
    fld dword ptr [eax+0x38]
    fsub dword ptr [edx+8]
    fmul st(0), st(0)
    faddp st(1), st(0)
    fld dword ptr [ecx+0x30]
    fsub dword ptr [edx]
    fmul st(0), st(0)
    fld dword ptr [ecx+0x38]
    fsub dword ptr [edx+8]
    fmul st(0), st(0)
    faddp st(1), st(0)
    fcompp
    fnstsw ax
    test ah, 0x41
    je 9f
    mov eax, [esp+0x24]
    mov ecx, ebx
    call block_check
    test eax, eax
    je 9f
    mov edi, [esp+0x34]
    mov esi, [esp+0x2C]
    jmp set_done
9:  mov edx, [esp+0x24]
    test edx, edx
    jmp set_resume
.balign 4
k_charge: .float 0.0
k_reach:  .float 0.0
k_set:    .float 0.0
code_end:
