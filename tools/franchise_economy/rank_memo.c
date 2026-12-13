/* b81 triage T (12/12; the owner's decision: fixed in beta 81): the economy's rank memo, installed only on an executable
 * with this economy and WITHOUT CPU team building (nfl2k5_franchise_economy.with_rank_memo; team building's pace page,
 * tools/team_building/pace.c, does the same job when that owner is installed, and mod_build takes the memo off before it
 * installs team building, so such an executable is byte for byte one built with team building from the start).
 * Built by tools/franchise_economy/assemble.py (generate_memo) into the economy's OWN spare bytes: the 0xCC padding at
 * the end of ten of its windows (MEMO_PIECES: each piece in one tail, chained by jumps), and the 11-byte body stub into
 * the day routine's own nop padding at 0x324615. Every byte the memo writes therefore has a known form without it (0xCC,
 * the retail nops and the day routine's first 6 retail bytes, and the native call at the two rating sites), so
 * nfl2k5_franchise_economy.without_rank_memo puts it back exactly with no retail code. Hand-written i386 assembly (the
 * pieces are too small for compiled functions); the unit tests run every path of it in Unicorn against 0x246D80.
 *
 * Why: from revision 10 every price ranks the player among every rostered man of his position group (rank_twice ->
 * rank_club), rating the whole group again with 0x246D80 (about 1,050 instructions a rating) for every price. The
 * offseason's free agency (stage 3 -> 4, 45 days in one call) made 14.56 million such ratings on the released v0.9
 * executable with the current economy and no team building: 21.4e9 emulated instructions (80 s in the emulator), against
 * 1.8e9 for v0.9 itself and 8.9e9 with team building's pace page.
 *
 * What, with no decision changed (the same ratings, ranks and prices):
 * - memo_day: the day routine's entry 0x324600 (`push ecx; call 0x324060`, 6 bytes) becomes `jmp memo_day; nop`, so
 *   every caller's day runs through it (the stage action 0x24849A and the free-agency screen's 0x36260D, 0x3631E8 and
 *   0x36324D, the only four references in the image). For the day it keeps, on its own stack frame (MEMO_FRAME bytes,
 *   probed a page at a time), a direct-mapped memo of the native rating 0x246D80(p, 0) by player record: 1,024 entries,
 *   entry (i & 1023) holding record i when its tag is i + 1 (0 = empty; every tag cleared when the day starts). The
 *   frame's first word is MAGIC while the day runs; MEMO_PTR points at the frame and both are cleared when the day ends.
 *   Every day takes a fresh frame (a day inside a day, which retail never runs, leaves the outer day native after it).
 *   No code run inside a day writes a rating's inputs (player bytes 0x2A, 0x2B and 0x35..0x50; 0x1D2400's temporary
 *   0x2A for linemen is undone before 0x246D80 returns; pace.c and REVIEW_45), so a memoized rating is the value the
 *   native routine returns (the memo holds the float itself).
 * - memo_rate(p, flag) is 0x246D80(p, flag) (fastcall, same registers kept): flag 0 with a live day frame reads the
 *   memo, everything else calls the native routine. A live frame: MEMO_PTR - esp below the main thread's stack commit
 *   (0x186A0, unsigned: the frame is above this call on this stack) and MAGIC at its first word; so a pointer left by a
 *   day that never returned, or another thread, falls back to the native rating. The two rating calls of the economy's
 *   rank (rank_twice's own and rank_club's) go to it; the rank is still counted over the live active lists for every
 *   price (signings and releases inside a day are seen).
 * - MEMO_PTR is 0xCC3850, retail .bss inside 0xCC3810..0xCC388F: the 0x40-character text buffer of 0x36F380, the
 *   unreferenced retail function the economy's revision 10 took as window r10_36f380 (no other value in the image lies
 *   in 0xCC3810..0xCC388F; the next variable is 0xCC3890). Zero at boot (.bss); the cave manifest reserves the word.
 */
__asm__(".intel_syntax noprefix\n"
        ".set MEMO_PTR, 0xCC3850\n"
        ".set MEMO_MAGIC, 0x4D454D30\n"
        ".set MEMO_STACK, 0x186A0\n"
        ".set MEMO_FRAME, 0x1808\n"
        ".set ROSTER_ROOT, 0xB72918\n"
        ".att_syntax\n");

/* memo_rate: piece 1 (flag, the frame's range) */
__asm__(".section .memo_p1,\"ax\"\n"
            ".intel_syntax noprefix\n"
            ".globl memo_rate\n"
            "memo_rate:\n"
            "test edx, edx\n"
            "jnz n_rating\n"                      /* flag 1: the native rating, EDX intact */
            "mov eax, dword ptr [MEMO_PTR]\n"
            "mov edx, eax\n"
            "sub edx, esp\n"
            "cmp edx, MEMO_STACK\n"
            "jae memo_native\n"                   /* no day (0 - esp is above the stack) or not this stack */
            "jmp memo_p2\n"
            ".att_syntax\n");

/* piece 2 (the frame's magic, the roster root) */
__asm__(".section .memo_p2,\"ax\"\n"
            ".intel_syntax noprefix\n"
            "memo_p2:\n"
            "cmp dword ptr [eax], MEMO_MAGIC\n"
            "jne memo_native\n"
            "push ebx\n"
            "push esi\n"
            "mov ebx, eax\n"                      /* EBX = the frame */
            "mov esi, dword ptr [ROSTER_ROOT]\n"
            "test esi, esi\n"
            "jz memo_native2\n"
            "jmp memo_p3\n"
            ".att_syntax\n");

/* piece 3 (the record index: (p - records) / 84, a whole record below the count) */
__asm__(".section .memo_p3,\"ax\"\n"
            ".intel_syntax noprefix\n"
            "memo_p3:\n"
            "mov eax, ecx\n"
            "sub eax, dword ptr [esi + 4]\n"
            "push ecx\n"
            "push 84\n"
            "pop ecx\n"
            "xor edx, edx\n"
            "div ecx\n"
            "pop ecx\n"
            "test edx, edx\n"
            "jnz memo_native2\n"
            "cmp eax, dword ptr [esi]\n"
            "jae memo_native2\n"
            "jmp memo_p4\n"
            ".att_syntax\n");

/* piece 4 (the entry: tag i + 1 at i & 1023) */
__asm__(".section .memo_p4,\"ax\"\n"
            ".intel_syntax noprefix\n"
            "memo_p4:\n"
            "cmp eax, 0xFFFE\n"
            "jae memo_native2\n"
            "lea edx, [eax + 1]\n"
            "and eax, 1023\n"
            "cmp word ptr [ebx + 4 + eax * 2], dx\n"
            "jne memo_fill\n"
            "jmp memo_p5\n"
            ".att_syntax\n");

/* piece 5 (a memo hit; the native fallbacks) */
__asm__(".section .memo_p5,\"ax\"\n"
            ".intel_syntax noprefix\n"
            "memo_p5:\n"
            "fld dword ptr [ebx + 0x804 + eax * 4]\n"
            "pop esi\n"
            "pop ebx\n"
            "ret\n"
            "memo_native2:\n"
            "pop esi\n"
            "pop ebx\n"
            "memo_native:\n"
            "xor edx, edx\n"
            "jmp n_rating\n"
            ".att_syntax\n");

/* piece 6 (a miss: the native rating, kept) */
__asm__(".section .memo_p6,\"ax\"\n"
            ".intel_syntax noprefix\n"
            "memo_fill:\n"
            "push edx\n"
            "push eax\n"
            "xor edx, edx\n"
            "call n_rating\n"
            "pop eax\n"
            "pop edx\n"
            "mov word ptr [ebx + 4 + eax * 2], dx\n"
            "fst dword ptr [ebx + 0x804 + eax * 4]\n"
            "pop esi\n"
            "pop ebx\n"
            "ret\n"
            ".att_syntax\n");

/* memo_day: piece 7 (the frame, probed a page at a time) */
__asm__(".section .memo_p7,\"ax\"\n"
            ".intel_syntax noprefix\n"
            ".globl memo_day\n"
            "memo_day:\n"
            "push edi\n"
            "push ecx\n"                          /* the menu */
            "sub esp, 0x1000\n"
            "or dword ptr [esp], 0\n"
            "sub esp, MEMO_FRAME - 0x1000\n"
            "lea edi, [esp + 4]\n"
            "jmp memo_p8\n"
            ".att_syntax\n");

/* piece 8 (every tag empty; the frame live) */
__asm__(".section .memo_p8,\"ax\"\n"
            ".intel_syntax noprefix\n"
            "memo_p8:\n"
            "mov ecx, 512\n"
            "xor eax, eax\n"
            "rep stosd\n"
            "mov dword ptr [esp], MEMO_MAGIC\n"
            "mov dword ptr [MEMO_PTR], esp\n"
            "jmp memo_p9\n"
            ".att_syntax\n");

/* piece 9 (the day; then the frame dead, the pointer cleared; EAX is the day's own) */
__asm__(".section .memo_p9,\"ax\"\n"
            ".intel_syntax noprefix\n"
            "memo_p9:\n"
            "mov ecx, dword ptr [esp + MEMO_FRAME]\n"
            "call memo_body\n"
            "and dword ptr [esp], 0\n"
            "and dword ptr [MEMO_PTR], 0\n"
            "jmp memo_p10\n"
            ".att_syntax\n");

/* piece 10 */
__asm__(".section .memo_p10,\"ax\"\n"
            ".intel_syntax noprefix\n"
            "memo_p10:\n"
            "add esp, MEMO_FRAME\n"
            "pop ecx\n"
            "pop edi\n"
            "ret\n"
            ".att_syntax\n");

/* The retail day without its first two instructions (overwritten by the hook), in the day routine's own padding
 * 0x324615..0x32461F: push ecx; call 0x324060 (the day's signings, ret 4); then on at 0x324606 (the wishes, 0x324570 and
 * the tail jump to 0x322F20, whose ret returns to memo_day). */
__asm__(".section .memo_body,\"ax\"\n"
            ".intel_syntax noprefix\n"
            ".globl memo_body\n"
            "memo_body:\n"
            "push ecx\n"
            "call n_fa_signings\n"
            "jmp n_fa_day_rest\n"
            ".att_syntax\n");
