/* What a man is worth in a trade (job b81 trade value, 2026-12-22). Freestanding i386, linked at 0x2B7BB0 inside 480
 * bytes no code reaches; no writes, no state. Called in place of the franchise economy's value 0x2BD440 (same
 * arguments, value in EAX) by the three places that add up the two sides of a trade.
 *
 * The economy's value is the market price of his rank at his position plus what his contract is worth over its years.
 * For signings that is right. In a trade it made a tackle rated 80 worth more than a linebacker rated 93, and a star on
 * a big contract almost nothing. So rating and age set the frame here, and price and contract decide inside it: past
 * the frame only an eighth of the rest counts, which keeps two equal men apart and never takes more than a quarter.
 * A kicker, a punter and a fullback keep the economy's value: no club pays a starter's price for them, whatever the rating. */
typedef unsigned char u8;
typedef unsigned short u16;
#define FAST __attribute__((fastcall))

/* by rating 50, 55, ... 100: the median price at that rating, 2026 roster and cap, in the economy's $4,000 unit */
static const u16 worth[11] = {300, 320, 340, 430, 600, 1000, 2000, 4200, 6500, 7800, 9000};
/* the economy's own turning ages (data/nfl2k5_franchise_economy.json, revision_10.aging.decline_age) */
static const u8 decline_age[17] = {28, 32, 32, 25, 25, 25, 25, 24, 26, 25, 25, 25, 26, 26, 26, 25, 25};

unsigned FAST trade_value(u8 *p, unsigned floor_apy, unsigned surplus, unsigned aging, unsigned years) {
    typedef unsigned FAST value_fn(u8 *, unsigned, unsigned, unsigned, unsigned);
    unsigned value = ((value_fn *)0x2BD440)(p, floor_apy, surplus, aging, years) & 0xFFFF;
    unsigned pos = p[0x35];
    if (pos >= 17 || (0x106 >> pos & 1)) return value;           /* 1 K, 2 P, 8 FB */
    int rating = ((int FAST (*)(u8 *, unsigned))0x246D90)(p, 0) - 50;
    if (rating < 0) rating = 0;
    if (rating > 49) rating = 49;
    unsigned i = (unsigned)rating / 5;
    unsigned base = worth[i] + (worth[i + 1] - worth[i]) * ((unsigned)rating % 5) / 5;
    int over = ((int (*)(u8 *))0x1B6CB0)(p) - decline_age[pos];
    if (over > 0) {                                             /* the economy's aging: 3/4 of the square, at most 3/4 off */
        unsigned off = (3u * over * over + 3) / 4;
        base = base * (256 - (off < 192 ? off : 192)) >> 8;
    }
    base = base * (*(volatile unsigned *)0xE3C278 / 100) / 753;                    /* prices grow with the cap */
    unsigned low = base * 220 >> 8, high = base * 320 >> 8;
    if (value < low) value = low - ((low - value) >> 3);
    if (value > high) value = high + ((value - high) >> 3);
    return value < 1 ? 1 : value > 60000 ? 60000 : value;
}

/* The trading block. A computer club that wants a man on it (0x2BBA70) takes his worth on the scale above and looks in its own
 * roster (0x2BB7F0) for one whose bare market price is 1 to 1.3 times that; a small extra of a fifth may follow. When the person
 * accepts, 0x2BC380 judges both sides on the scale above, so the club often refused what it had offered. For a man the person put
 * on the block, both are on that scale now, and the club starts from five eighths of his worth: 0.62 to 0.81, with the extra up
 * to 0.98. Blocks of computer clubs stay as they were: they trade without that judgment. */
__asm__(".section .text.z, \"ax\"\n"
        ".globl asked_man, asked_pick, offered_man\n"
        "asked_man:   pushl 4(%esp)\n call 0x2BACC0\n jmp 1f\n"            /* ECX man, stack: club; EBX the block's entry */
        "asked_pick:  pushl 4(%esp)\n call 0x2BAB20\n"                      /* stack: the pick */
        "1: pushl %eax\n movl 8(%ebx), %ecx\n call 0x13EC30\n testl %eax, %eax\n popl %eax\n jz 2f\n"
        "leal (%eax,%eax,4), %eax\n shrl $3, %eax\n 2: ret $4\n"
        "offered_man: pushl %ecx\n movl 8(%ebp), %ecx\n call 0x13EC30\n popl %ecx\n pushl $1\n popl %edx\n testl %eax, %eax\n jz 3f\n"
        "movb $1, 4(%esp)\n decl %edx\n jmp trade_value\n 3: jmp 0x2BD440\n"   /* the judge's arguments: contract counted */
        ".text\n");
