/* b81: a user's trade goes through when it can, in any order of its rows, and says why when it cannot. In the Practice
 * Squad screen's page.
 *
 * The Player Trade screen calls the game's trade
 * (0x2BC670) at 0x348171 and ignores its answer. The practice squad's guard in front of it (ps_trade_room) refused without
 * a word, before the game's own checks and messages: a roster that would end above 53, a full practice squad that leaves no
 * storage for a man in passing (17 men behind 53), or a pick and a player in an unlucky order of rows.
 * Here: the user's roster above its limit is told; a computer club above it in the season releases its
 * lowest men by its own rule (0x2BF9A0), after the trade is agreed; and both practice squads step aside while the men change
 * places, and a man who found a club at 65 joins it after the last row, so no order of rows can fail. The answer of the
 * other club is the game's own, asked once. */
/* included at the end of squad.c, whose storage functions it uses */

#define TRADE       ((u32 (FC *)(u32 *, u32, u32))0x002BC670)
#define SQUAD_LIMIT ((u32 (FC *)(u8 *))0x003EE10C)       /* the squad's ps_limit: 53 in the season, before it what the squad leaves */
#define HUMAN       ((u32 (FC *)(u8 *))0x0013EC30)
#define CUT_DOWN    ((void (FC *)(u8 *, u32))0x002BF9A0) /* club, count: surplus position first, lowest value */
#define ANSWER_CALL 0x002BC688u                           /* the trade's own call of the question and the other club's answer */

/* a trade record's sides: the club, three players, three picks */
#define MINE 2u
#define THEIRS 8u

struct aside { u32 c, n; u8 *men[SQUAD_CAP]; };

/* the trade after the other club's yes, 0x2BC698, with the frame its beginning builds */
u32 FC irs_exchange(u32 *offer, u32 ask, u32 manager);
__asm__(".globl irs_exchange\nirs_exchange:\n sub $8, %esp\n andl $0, (%esp)\n mov %edx, 4(%esp)\n push %ebx\n"
        " mov %ecx, %ebx\n push $0x2BC698\n ret\n");

/* in the game's check of a trade, at 0x2BB0ED: the most men the OTHER club may have after it. Its answer is 65 only while
 * the user's trade is asked and that club will cut its roster after a yes. */
u32 irs_limit(void);
__asm__(".globl irs_limit\nirs_limit:\n push $65\n pop %eax\n cmpl $0, irs_state+60\n jne 1f\n mov $0x247AF0, %eax\n"
        " jmp *%eax\n1: ret\n");

/* the question to the user and the other club's answer; the record in EBX and, for the ownership check there, in ECX */
static u32 agreed(u32 *offer, u32 ask, u32 manager) {
    u32 yes = ANSWER_CALL + 5 + *(const u32 *)(ANSWER_CALL + 1);
    __asm__ volatile("push %%ecx\n push %%edx\n mov %%ebx, %%ecx\n call *%%eax" : "+a"(yes), "+c"(manager), "+d"(ask) : "b"(offer) : "memory", "cc");
    return yes;
}

static __attribute__((noinline)) u32 men(const u32 *side) { return !!side[1] + !!side[2] + !!side[3]; }

/* how many men too many; told unless the club cuts them itself */
static i32 crowd(u32 manager, const u32 *side, const u32 *other) {
    u8 *club = (u8 *)side[0];
    u32 user = club == USER_CLUB(), left = count_of(club) + men(other) - men(side);
    i32 over = (i32)(left - SQUAD_LIMIT(club));
    u16 text[128], *out;
    if (over <= 0)
        return 0;
    if (!user && stage() == 8 && !HUMAN(club))
        return over;
    out = put(text, "This trade puts ");
    out = user ? put(out, "you") : put_text(put(out, "the "), *(const u16 *const *)(club + 0x104), 20);
    out = put_uint(put(out, " at "), left);
    put(out, user ? " players. Release or place someone on Injured Reserve first." : " players.");
    TELL(manager, text);
    return -1;
}

static void aside(struct aside *s, u8 *club) {
    u8 *b = block();
    u32 a = count_of(club);
    s->c = (u32)(club - CLUB_AT(0)) / 500u;
    s->n = size(club);
    for (u32 i = 0; i < s->n; i++) {
        s->men[i] = slot(s->c, a + i);
        put_slot(b, s->c, a + i, 0);
    }
    if (s->n)
        club[SQUAD_COUNT] = 0;
}

static void back(const struct aside *s, u8 *club) {
    u8 *b = block();
    for (u32 i = 0; i < s->n; i++)
        put_slot(b, s->c, count_of(club) + i, s->men[i]);
    if (s->n)
        club[SQUAD_COUNT] = (u8)s->n;
    RECOUNT(club);
}

/* A man the exchange left without a club. It moves the rows one after the other, a man out of his club and into the other,
 * then the man for him: a club at 65 has no place for the first one yet, and the game's append (0xC3EE0) gives up without a
 * word. After the last row there is one, crowd() has counted it. */
static void arrive(u8 *club, u8 *man) {
    for (u32 i = count_of(club); man && i--;)
        if (((u8 **)club)[i] == man)
            man = 0;
    if (man) {
        JERSEY(man, club, 1);
        PS_APPEND(club, man);
    }
}

u32 FC irs_trade(u32 *offer, u32 ask, u32 manager) {
    u32 *a = offer + MINE, *b = offer + THEIRS;
    u8 *mine = (u8 *)a[0], *them = (u8 *)b[0];
    struct aside squads[2];
    u32 was[THEIRS + 4];                                  /* the exchange empties a posted record */
    u8 *store = block();
    if (*(const u8 *)0x002BC670 != 0xE9 || !mine || !them || (store && !sound(store)))
        return TRADE(offer, ask, manager);
    if (crowd(manager, a, b))
        return 0;
    i32 over = crowd(manager, b, a);
    if (over < 0)
        return 0;
    ST_ASKED = (u32)over;                                 /* its limit steps aside for the game's own check (irs_limit) */
    u32 yes = agreed(offer, ask, manager);
    ST_ASKED = 0;
    if (!yes)
        return 0;
    aside(&squads[0], mine);
    aside(&squads[1], them);
    seal();
    copy(was, offer, THEIRS + 4);
    yes = irs_exchange(offer, ask, manager);
    for (u32 i = 3; i; i--) {
        arrive(them, (u8 *)was[MINE + i]);
        arrive(mine, (u8 *)was[THEIRS + i]);
    }
    if (over)                                             /* crowd() says so only of a computer club in the season */
        CUT_DOWN(them, ACTIVE);
    back(&squads[0], mine);
    back(&squads[1], them);
    seal();
    return yes;
}
