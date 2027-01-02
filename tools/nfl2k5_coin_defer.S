/* A computer that wins the opening toss defers 15 times in 17. Revision 4 (hotfix 81.2): it answers the question itself,
 * with the row that kicks off now and has the ball after halftime (row 0), so nothing is left for the other team to choose
 * and the game's own second half (the other team kicks off) is always right. Revisions 1 to 3 (BETA80 below and
 * nfl2k5_coin_defer_code_b81.py) handed the choice to the loser and then took the second half for the computer whatever he
 * chose: after "Kick" a person kicked off in both halves.
 * Every entry keeps its offset: installed era wrappers jump to them.
 */
.intel_syntax noprefix
.code32
.text
.global choose, menu, halftime, winner_result, game_init
.extern state, notice, choose_tail, native_menu, native_possession
.extern human_query, random_word, home_name, away_name, native_game_init
choose:
    pushfd
    push ecx
    push edx
    push eax
    mov dword ptr [state], 0
    .ifdef BETA80
    cmp dword ptr [0xe602c4], 1
    .else
    cmp dword ptr [0xe602c4], 0       /* opening toss; period 1 begins after both choices */
    .endif
    jne original
    cmp dword ptr [0xe602b4], 0
    jne original
    call human_query                 /* EDI is native side 1/2; EAX != 0 human */
    test eax, eax
    jnz original
draw:
    mov ecx, 0xe5fca0
    call random_word
    cmp eax, -1                      /* 2^32 - 1 is divisible by 17 */
    je draw
    xor edx, edx
    mov ecx, 17
    div ecx
    cmp edx, 15                      /* 240/272 = 15/17; cited 2023 season */
    jae original
    mov [state], esi                 /* the computer that defers */
    .ifdef BETA80
    mov esi, [esi]
    mov [0xb72688], esi              /* loser now chooses kick/receive */
    xor dword ptr [0xc39188], 1       /* existing choice/side callbacks follow loser */
    neg edi
    add edi, 3
    cmp edi, 1
    jne away
    call home_name
    jmp name_ready
away:
    call away_name
name_ready:
    mov [esp], eax
    .else
    .org choose + 116, 0x90
    .endif
original:
    pop eax
    pop edx
    pop ecx
    popfd
    mov ebx, eax
    mov eax, [0xc3918c]
    jmp choose_tail
menu:
    pushfd
    cmp dword ptr [state], 0
    je menu_original
    .ifdef BETA80
    mov dword ptr [esp+16], offset notice
    .else
    jmp deferred_menu_arguments
    .org menu + 18, 0x90              /* keep every entry used by an installed era wrapper */
    .endif
menu_original:
    popfd
    jmp native_menu
halftime:
    .ifdef BETA80
    push eax
    cmp dword ptr [0xe602c4], 3
    jne half_original
    mov eax, [state]
    cmp eax, 0xe5fc20
    je half_deferred
    cmp eax, 0xe5fc60
    jne half_original
half_deferred:
    mov ecx, [eax]                   /* CPU chooses receive even if loser kicked H1 */
half_original:
    pop eax
    jmp native_possession
    .else
    jmp native_possession             /* the second half as in 2004: the other team kicks off */
    .org halftime + 37, 0x90
    .endif
winner_result:
    mov ecx, [0xc3918c]
    mov edx, [0xc39188]
    .ifdef BETA80
    cmp dword ptr [state], 0
    je result_original
    xor edx, 1
result_original:
    .endif
    xor eax, eax
    cmp ecx, edx
    sete al
    ret
    .ifndef BETA80
    .org winner_result + 32, 0x90
    .endif

/* b780 modes2 (revision 2, Q25): every game starts with no deferral. The state used to be cleared only by a toss
 * (choose, above; the era rules' moment toss wrapper), so a game without an opening toss (a Situation game, a
 * moment) that crossed halftime gave the second-half kickoff by the PREVIOUS game's CPU deferral. The match reset
 * FUN_00055dd0 runs once per game, before any toss (it zeroes the period, phase and possession at 0x56032..), and its
 * call 0x55F61 (call 0xAF400, the clock record reset; ECX = the record) now comes here first. The next opening toss
 * sets the state again. Placed after every other entry so their offsets (and revision 1's hook bytes) stay. */
game_init:
    mov dword ptr [state], 0
    jmp native_game_init

    .ifndef BETA80
deferred_menu_arguments:
    mov dword ptr [esp+36], 0         /* eighth menu argument after pushfd: the computer takes row 0 at once */
    jmp menu_original
    .endif
