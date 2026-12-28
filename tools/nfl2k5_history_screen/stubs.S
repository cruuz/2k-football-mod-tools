/* Franchise History screen (job b780 j4-history, beta 80): the retail patch site that enters here. EXPERIMENTAL /
   UNWITNESSED. Game routines are reached through absolute addresses in eax. */
    .intel_syntax noprefix
    .text
    .globl hist_schedule_hook, cpoy_vote_entry, cpoy_award_titles, cpoy_award_getters, cpoy_award_trophies

/* 0x24D2E5, in FUN_0024d1b0's port loop (the Schedule input): "test ebx, 0x220" (6 bytes) becomes call + nop.
   edi = the menu manager, esi = the port, ebx = the port's buttons. hist_schedule_x keeps the legend's X entry and opens
   the box score on a fresh X press over a played game; then FUN_0024d1b0 ends the way its own screen push does (0x24D348:
   refresh the list if it is due, return 0). Otherwise the retail B/Back test is repeated for the caller's jump. */
hist_schedule_hook:
    pushad
    mov ecx, edi
    mov edx, esi
    call hist_schedule_x
    test eax, eax
    popad
    jnz 1f
    test ebx, 0x220
    ret
1:  add esp, 4
    mov eax, 0x0024D348
    jmp eax

/* 0x115A30 (retail season-over-season slot, called at 0x116D75): replaced with modern NFL-style Comeback Player of the
   Year vote writing {player*, team*} into AWARDS + 0x57F8 / +0x57FC (W5). */
cpoy_vote_entry:
    pushfd
    pushad
    call cpoy_vote
    popad
    popfd
    ret

    .balign 4
cpoy_title_str:
    .short 'C','o','m','e','b','a','c','k',' ','P','l','a','y','e','r',' ','o','f',' ','t','h','e',' ','Y','e','a','r',0

    .balign 4
cpoy_award_titles:
    .long 0x00EB47F0  /* [0] Most Valuable Player */
    .long 0x00EB481C  /* [1] Offensive Player of the Year */
    .long 0x00EB4858  /* [2] Defensive Player of the Year */
    .long 0x00EB4894  /* [3] Offensive Rookie of the Year */
    .long 0x00EB48D0  /* [4] Defensive Rookie of the Year */
    .long cpoy_title_str /* [5] Comeback Player of the Year */
    .long 0x00EB490C  /* [6] Rushing Title */
    .long 0x00EB4928  /* [7] Super Bowl MVP */

cpoy_award_getters:
    .long 0x00116550  /* [0] MVP (+0x5800) */
    .long 0x00116560  /* [1] OPOY (+0x5810) */
    .long 0x00116570  /* [2] DPOY (+0x5818) */
    .long 0x00116580  /* [3] OROY (+0x5820) */
    .long 0x00116590  /* [4] DROY (+0x5828) */
    .long 0x00116530  /* [5] CPOY (+0x57F8) */
    .long 0x00116640  /* [6] Rushing Title (+0x5880) */
    .long 0x00116650  /* [7] Super Bowl MVP (+0x5888) */

cpoy_award_trophies:
    .long 0x00EB4C40, 0x00EB4C54, 0x00EB4C68, 0x00EB4C7C  /* [0] MVP */
    .long 0x00EB4C90, 0x00EB4CA4, 0x00EB4C68, 0x00EB4C7C  /* [1] OPOY */
    .long 0x00EB4CB8, 0x00EB4CCC, 0x00EB4C68, 0x00EB4C7C  /* [2] DPOY */
    .long 0x00EB4CE0, 0x00EB4CF4, 0x00EB4D08, 0x00EB4D1C  /* [3] OROY */
    .long 0x00EB4D30, 0x00EB4D44, 0x00EB4C68, 0x00EB4C7C  /* [4] DROY */
    .long 0x00EB4C40, 0x00EB4C54, 0x00EB4C68, 0x00EB4C7C  /* [5] CPOY (gold trophy) */
    .long 0x00EB4D58, 0x00EB4D6C, 0x00EB4D08, 0x00EB4D1C  /* [6] Rushing Title */
    .long 0x00EB4C40, 0x00EB4C54, 0x00EB4C68, 0x00EB4C7C  /* [7] Super Bowl MVP */

    .section .note.GNU-stack,"",@progbits
