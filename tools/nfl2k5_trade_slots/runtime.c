/* Three players and three picks a side in a trade a person puts together (job b82 trade slots, 2026-12-24). Freestanding
 * i386, linked at 0x2BCD40 over small getters no code reaches; no writes outside the caller's sum, no state.
 *
 * The trade record always had three player and three pick places a side. The game let a side fill three of the six.
 * With all six open, a pile of small items would buy a star: the computer adds up what each item is worth. So of a side that
 * offers more than three, three count in full: first every man the other club demands because it gives up its last spare man
 * at his position (its own rule in 0x2BC380; a cheap one would otherwise fill that hole beside three dear items), then the
 * best. What is left counts in full as far as the other side gives beyond its own best three, and past that an eighth, at
 * most a twentieth of the three. An offer of three or fewer is judged exactly as before. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned u32;

/* in place of the count to three (0x2BAA50) in "add a player" and "add a pick": the free places decide */
__asm__(".globl trade_open\ntrade_open:\n xor %eax, %eax\n ret $4\n");

/* at 0x2BAFC4, between the players and the picks of the computer's sums; ESI = record + 0x30, offered sum at 0x10(%esp) */
__asm__(".globl trade_judge\ntrade_judge:\n lea -0x30(%esi), %ecx\n lea 0x14(%esp), %edx\n call trade_rest\n push $3\n pop %edi\n ret\n");

#define PICK ((u32 (__attribute__((stdcall)) *)(const u16 *))0x2BAB20)
typedef u32 __attribute__((fastcall)) value_fn(u8 *, u32, u32, u32, u32);

#define NEEDS ((void (__attribute__((fastcall)) *)(int *, const u8 *))0x2BD880)     /* spare men of a club by position */
#define MAN(side, i) (((u8 *const *)((side) + 4))[i])

/* what an item of a side is worth: men 0 to 2, picks 3 to 5 */
static __attribute__((noinline)) u32 item(const u8 *side, u32 i) {
    value_fn *worth = (value_fn *)(0x2BAF28 + *(const u32 *)0x2BAF24);       /* the value the sums themselves use */
    const u16 *w = (const u16 *)(side + 16) + i - 3;
    u8 *p;
    if (i >= 3) return *w & 0x3F ? PICK(w) : 0;
    p = MAN(side, i);
    return p ? worth(p, 0, 1, 1, *(const u32 *)(p + 0x24) & 15) & 0xFFFF : 0;
}

/* three items in full, those of ``first`` before all others; the three to *full, returns the rest */
static __attribute__((noinline)) u32 rest(const u8 *side, u32 first, u32 *full) {
    u32 v[6], left = 0, three = 0;
    for (u32 i = 0; i < 6; i++) left += v[i] = item(side, i);
    for (u32 n = 0; n < 3; n++) {
        u32 at = 0, best = 0;
        for (u32 i = 0; i < 6; i++) {
            u32 key = v[i] + (first >> i << 31);
            if (key > best) best = key, at = i;
        }
        three += v[at];
        v[at] = 0;
        first &= ~(1u << at);
    }
    *full = three;
    return left - three;
}

void __attribute__((fastcall, used)) trade_rest(const u8 *offer, float *sum) {
    const u8 *mine = offer + 8, *theirs = offer + 0x20;
    u32 full, unused, first = 0, over, more;
    int spare[17];
    if (!rest(mine, 0, &full)) return;
    NEEDS(spare, *(u8 *const *)theirs);
    for (u32 i = 0; i < 3; i++) {
        const u8 *p = MAN(theirs, i);
        if (!p || --spare[p[0x35]] >= 0) continue;
        u32 best = 0, at = 0;
        for (u32 k = 0; k < 3; k++) {
            const u8 *q = MAN(mine, k);
            if (q && q[0x35] == p[0x35] && !(first >> k & 1) && item(mine, k) > best) best = item(mine, k), at = 1u << k;
        }
        first |= at;
    }
    over = rest(mine, first, &full);
    more = rest(theirs, 0, &unused);
    if (over <= more) return;
    over -= more;
    more = over / 8;
    if (more > full / 20) more = full / 20;
    *sum -= (float)(int)(over - more);
}
