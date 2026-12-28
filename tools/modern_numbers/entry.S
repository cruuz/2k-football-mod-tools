/* Modern jersey numbers (beta 81, owner nfl2k5_modern_numbers): the join's entry and the lists' 00.

   0x2BD260 is the entry of FUN_002BD260, the jersey routine every join calls (ECX = player, EDX = club, [esp+4] = keep;
   it pops 4). Its first 6 bytes (mov eax,[esp+4]; test eax,eax) become `jmp number_entry` + nop. number_entry builds
   the routine's own frame (push ebx, ebp, esi, edi; ebx = club, edi = player, exactly as 0x2BD266..0x2BD26D do) and asks
   the cdecl number_pick(player, club, frame) for a number, frame = the routine's entry ESP (the caller's return address,
   then keep, then the caller's own frame).
   - 0..100 (100 = 00): write bits 3..9 of +0x20 (the bits the retail routine writes) and jump to 0x2BD33F, the retail tail: the
     play-by-play cue fix (a cue in 9000..9099 follows the new number), then pop edi, esi, ebp, ebx and ret 4.
   - negative (no legal number free on the club, or a record the rule does not cover): undo the frame and re-enter the
     retail body at 0x2BD266 with keep = 1 (eax = 1, the flags of `test eax,eax`), the retail walk and its own fallback.
   number_pick reads only; it writes nothing.

   number_text: the player lists' integer cells (sort width 0x173492, draws 0x17352E and 0x1735A5) turn their value into
   text with 0x173120 (ECX = text, EAX = format, the value as a float on the stack, ret 4; ESI = the cell, [ESI] = its
   column, [column + 8] = the column's getter). A jersey column (getters 0x329700, 0x34A190, 0x354C20) showed 00 as
   100: here it writes 00, everything else goes on to 0x173120 with every register as it came.

   number_card (12/23): two texts made of nothing but the number, "%d" through 0x4A410 (ECX = text, EDX = its size, the
   format and the pointer to the value on the stack, ret 8): the card of the marked man on League Leaders (0x32097F) and
   the number cell at 0x1C0A84. 100 is written as 00.
   number_named, number_caption, number_first (12/23): the same number inside a longer text, through 0x4A410 as well. The
   ESPN pop-up "WR  #17" (0x1C0A84), a caption with a first and a last name (0x117801) and a list's "17 NAME" (0xF9D42)
   wrote 100. For 100 they take the same text with 00 in it.
   number_label (12/23): the receivers' names on the call screen (0x144CE4, through 0x4A400), "HILL #10".
   number_box, number_typed (12/23): the roster's "Jersey Number" box. It opens with the man's number (0x2B893A, "%d"
   through 0x4A400, one pointer, ret 4), and two typed digits become ESI at 0x2B8976. Typing 00 gave the number 0, and a
   man with 00 found "100" in a box of two digits. Now 00 opens as 00 and two zeros are the number 100, which the range
   check at 0x2B8988 lets through (0x64 -> 0x65; two digits reach 99, nothing else comes to 100). One 0 stays 0. */
.intel_syntax noprefix
.code32
.section .text
.global number_entry
number_entry:
    push ebx
    push ebp
    push esi
    push edi
    mov ebx, edx
    mov edi, ecx
    lea eax, [esp + 16]
    cld
    push eax
    push ebx
    push edi
    call number_pick            /* int __attribute__((cdecl)) number_pick(u8 *player, u8 *club, const u32 *frame) */
    add esp, 12
    test eax, eax
    js 1f
    mov edx, [edi + 0x20]
    and edx, 0xFFFFFC07
    shl eax, 3
    or edx, eax
    mov [edi + 0x20], edx
    jmp 0x2BD33F
1:
    mov ecx, edi
    mov edx, ebx
    pop edi
    pop esi
    pop ebp
    pop ebx
    mov eax, 1
    test eax, eax
    jmp 0x2BD266
.global number_text
number_text:
    push edx
    mov edx, [esi]
    mov edx, [edx + 8]
    cmp edx, 0x329700
    je 1f
    cmp edx, 0x34A190
    je 1f
    cmp edx, 0x354C20
    jne 2f
1:  cmp dword ptr [esp + 8], 0x42C80000      /* 100.0 */
    jne 2f
    pop edx
    mov dword ptr [ecx], 0x00300030
    mov word ptr [ecx + 4], 0
    ret 4
2:  pop edx
    jmp 0x173120
.global number_card
number_card:
    mov eax, [esp + 8]
    cmp dword ptr [eax], 100
    jne 0x4A410
    mov dword ptr [ecx], 0x00300030
    mov word ptr [ecx + 4], 0
    ret 8
.global number_named
number_named:                                 /* "%s  #%d" with two values; the pop-up's cell holds "%d" without its restyle */
    mov eax, [esp + 4]
    cmp word ptr [eax + 2], 's'
    jne number_card
    mov eax, [esp + 8]
    cmp dword ptr [eax + 4], 100
    jne 0x4A410
    mov dword ptr [esp + 4], offset named_00
    jmp 0x4A410
.global number_caption
number_caption:                               /* "%s %s #%d" */
    mov eax, [esp + 8]
    cmp dword ptr [eax + 8], 100
    jne 0x4A410
    mov dword ptr [esp + 4], offset caption_00
    jmp 0x4A410
.global number_first
number_first:                                 /* "%d %s": the text no longer asks for the number, so the values begin with the name */
    mov eax, [esp + 8]
    cmp dword ptr [eax], 100
    jne 0x4A410
    add dword ptr [esp + 8], 4
    mov dword ptr [esp + 4], offset first_00
    jmp 0x4A410
.global number_label
number_label:                                 /* call screen, 0x4A400: EDX "%s #%d" (ours) or "%s  %d" (the game's), values on the stack */
    mov eax, [esp + 4]
    cmp dword ptr [eax + 4], 100
    jne 0x4A400
    cmp word ptr [edx + 6], '#'
    mov edx, offset label_00
    je 0x4A400
    mov edx, offset plain_00
    jmp 0x4A400
.balign 2
named_00:   .word '%', 's', ' ', ' ', '#', '0', '0', 0
caption_00: .word '%', 's', ' ', '%', 's', ' ', '#', '0', '0', 0
label_00:   .word '%', 's', ' ', '#', '0', '0', 0
plain_00:   .word '%', 's', ' ', ' ', '0', '0', 0
first_00:   .word '0', '0', ' ', '%', 's', 0
.global number_box
number_box:
    mov eax, [esp + 4]
    cmp dword ptr [eax], 100
    jne 0x4A400
    mov dword ptr [ecx], 0x00300030
    mov word ptr [ecx + 4], 0
    ret 4
.global number_typed
number_typed:                                 /* ECX, EDX = the two characters; the two displaced instructions */
    lea ecx, [ecx + ecx*4]
    lea esi, [edx + ecx*2 - 0x210]
    test esi, esi
    jnz 1f
    mov esi, 100
1:  ret
.section .note.GNU-stack,"",@progbits
