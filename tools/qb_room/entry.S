/* Quarterback room (beta 81 piece 3): the two weekly-advance entries.

   Both sites are whole 5-byte calls inside the weekly advance 0x247D40 (retail disassembly, see
   tests/mod_editor/test_b81_qb_room_native.py): 0x247DCA `call 0x2BE020` (injured-reserve pass, after the first
   auto depth and before the week's games) and 0x24807A `call 0x27EB80` (after the second auto depth, the last call
   before the function returns). Only the call displacement changes. Each stub keeps every general register, EFLAGS
   and ESP exactly as the call left them, calls a cdecl C pass with no arguments, and jumps on to the original target
   with the original return address still on the stack, so the target runs as if it had been called directly.
   Neither target reads a register or a stack argument from its caller (0x2BE020 starts `push ecx` as a local slot
   that it overwrites before reading; 0x27EB80 starts `sub esp,8`), and neither caller passes one. */
.intel_syntax noprefix
.code32
.section .text
.global opening_entry, room_entry
opening_entry:
    pushfd
    pushad
    cld
    call opening_pass           /* void __attribute__((cdecl)) opening_pass(void) */
    popad
    popfd
    jmp 0x2be020
room_entry:
    pushfd
    pushad
    cld
    call room_pass              /* void __attribute__((cdecl)) room_pass(void) */
    popad
    popfd
    jmp 0x27eb80
/* Stage 4a (moves.c). 0x248010 `call 0x323870` (the game's weekly signings; on standard economy_week, fastcall
   ECX = menu with two float stack arguments, ret 8). sign_entry keeps the menu, puts sign_after in place of the return
   address and jumps on with every register, the flags and both stack arguments untouched; the routine's ret 8 lands
   in sign_after with ESP exactly where the unhooked call would leave it, and EBX/ESI/EDI/EBP as the routine left them
   (EBP is still the weekly advance's menu). sign_after keeps them, calls the cdecl pass with the menu, and jumps to
   0x248015 as the routine's own return would. Placed after room.c and moves.c (section .text.sign) so that piece 3's
   bytes do not move. */
.section .text.sign,"ax",@progbits
.global sign_entry, sign_after
sign_entry:
    mov dword ptr [qb_menu], ecx
    mov dword ptr [esp], OFFSET sign_after
    jmp 0x323870
sign_after:
    pushfd
    pushad
    cld
    push 0                      /* pregame = 0: the post-game call */
    push dword ptr [qb_menu]
    call emergency_pass         /* void __attribute__((cdecl)) emergency_pass(u32 menu, u32 pregame) */
    add esp, 8
    popad
    popfd
    jmp 0x248015
/* The floor (DESIGN addendum F3, F8): the pre-game call 0x247DCA points here. opening_pass runs as in opening_entry; with
   stage bit 64 clear the stub then jumps to 0x2BE020 exactly as opening_entry does. With it set it CALLS the IR pass
   0x2BE020 with the registers and flags the call site left, runs emergency_pass(menu, 1) with the weekly advance's menu (EBP,
   loaded at 0x247D50 and not written again before 0x247DCA), restores everything the IR pass left and returns to
   0x247DCF. (The over-cap entry sign_ungated is retired with the over-cap rung, floor review F1.) */
.section .text.floor,"ax",@progbits
.global pregame_entry
pregame_entry:
    pushfd
    pushad
    cld
    call opening_pass           /* void __attribute__((cdecl)) opening_pass(void) */
    test byte ptr [qb_settings + 12], 64
    jnz 1f
    popad
    popfd
    jmp 0x2be020
1:
    popad
    popfd
    call 0x2be020
    pushfd
    pushad
    cld
    push 1                      /* pregame = 1 */
    push ebp
    call emergency_pass         /* void __attribute__((cdecl)) emergency_pass(u32 menu, u32 pregame) */
    add esp, 8
    popad
    popfd
    ret
/* The end of the weekly advance (floor review F2; qb34/evidence/floor/F2-hook-points.md): 0x24807A `call 0x27EB80`
   points here. room_pass runs as in room_entry (still in the template, unused), then the news routine 0x27EB80 itself,
   then, with stage bit 64, emergency_pass(the kept menu, 2): the floor is the last thing the weekly advance does. The
   return lands at 0x24807F (its epilogue) with the registers 0x27EB80 left; the flags are the floor's to keep too. */
.global end_entry, stage_entry
end_entry:
    pushfd
    pushad
    cld
    call room_pass              /* void __attribute__((cdecl)) room_pass(void) */
    popad
    popfd
    call 0x27eb80
    pushfd
    pushad
    cld
    test byte ptr [qb_settings + 12], 64
    jz 1f
    push 2                      /* point = 2 */
    push dword ptr [qb_menu]
    call emergency_pass
    add esp, 8
1:
    popad
    popfd
    ret
/* The end of the stage advance: 0x248687 `call 0x27EDF0` (installed with bit 64) points here: 0x27EDF0, then the floor
   for the new stage (point 3), after both camp cuts to 53 (0x2485DB, 0x24867B) and every stage change; only the
   lineup owner's 0x151D489 runs after it. */
stage_entry:
    call 0x27edf0
    pushfd
    pushad
    cld
    test byte ptr [qb_settings + 12], 64
    jz 1f
    push 3                      /* point = 3 */
    push dword ptr [qb_menu]
    call emergency_pass
    add esp, 8
1:
    popad
    popfd
    ret
/* #49 (the floor's F1; coordinator 11/28: no CPU signing takes, or is stopped by, a hurt free agent). The native CPU
   signing 0x322BB0 keeps the best 0x246D80(p, 1) below its budget at the position and has no injury test, so a hurt man
   rated above every healthy one either went to the club or, cheapest on the market, left no budget at which it took a
   healthy man. Two of its own calls point here, so its scans never see a man who is not fully healthy (moves.c's
   fully_healthy: no injured bit, no weeks out, none of +0x24's bits 28-30):
   - 0x322BE4 `call 0x242500` (the free-agent list's element; ECX the list, EDX the index) -> picker_list: a hurt man
     comes back as a stand-in whose position byte is 0xFF, so the picker's own position test passes him by;
   - 0x322C59 `call 0x322BA0` (is the offer entry ECX counted) -> picker_offer: a counted entry that the picker's own
     next test (+8 bits 26-28 = 3) would take reads as not counted when its player is hurt.
   Each keeps ECX and the stack as the call it replaces; EDX is free at both (the picker loads it before its next use).
   Every CPU caller of 0x322BB0 goes through them (the economy's weekly fill, upkeep and camp fills, the K/P cover, the
   prove-it deal, the native fill 0x322F50 and this page's own signings); the user's screens never call it. */
.section .text.floor
.global picker_list, picker_offer
picker_list:
    call 0x242500
    mov edx, eax
    call unfit
    jz 1f
    mov eax, OFFSET picker_stand_in - 0x35
1:
    ret
picker_offer:
    call 0x322ba0
    test eax, eax
    jz 1f
    mov edx, [ecx + 8]
    and edx, 0x1c000000
    cmp edx, 0x0c000000
    jne 1f
    mov edx, [ecx]
    call unfit
    jz 1f
    xor eax, eax
1:
    ret
unfit:                          /* EDX = the player: ZF set when he is fully healthy */
    test dword ptr [edx + 0x20], 0xbfc00000
    jnz 1f
    test dword ptr [edx + 0x24], 0x70000000
1:
    ret
picker_stand_in:
    .byte 0xff                  /* no position: the picker's position test refuses the stand-in */
.section .note.GNU-stack,"",@progbits
