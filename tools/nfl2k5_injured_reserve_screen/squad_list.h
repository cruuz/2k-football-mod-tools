/* Shared, word for word, with the wide pages of tools/roster_table/reserve_facts.c, which show the same men and numbers. Who is on a practice squad. */
#define ROOT_FIELD 0x00B72918u
#define ARENA_FIELD 0x00B72808u
#define BLOCK_BACK 0x400u         /* the block ends the roster arena, whichever size this disc has (0x92000 or 0xCA000) */
#define SQUAD_VERSION 0x19Bu
#define SQUAD_COUNT 0x1F2u
#define SQUAD_MARK 0x1F3u
#define SQUAD_CAP 17u

/* ---- the squad's storage, as tools/roster_arena keeps it: behind the active list, past slot 65 in the sealed block -------- */
#define ROSTER_RESERVE_CRC squad_crc
#include "../roster_arena/reserve_crc.h"

static u8 *block(void) {
    u8 *root = (u8 *)G(ROOT_FIELD);
    u32 bytes = G(ARENA_FIELD);
    u8 *b = root + bytes - BLOCK_BACK;
    return root && bytes >= 0x92000 && bytes <= 0x100000 && *(u32 *)b == 0x52354B32u && *(u32 *)(b + 4) == 0x00325653u ? b : 0;
}

static u32 sound(const u8 *b) { return b && squad_crc(b) == *(const u32 *)(b + 20); }

static u16 *spill(u8 *b, u32 c, u32 i) { return (u16 *)(b + 32 + 10 * c + 2 * (i - SLOTS)); }

static NI u8 *slot(u32 c, u32 i) {
    u8 *root = (u8 *)G(ROOT_FIELD), *b = block();
    if (i < SLOTS)
        return ((u8 **)CLUB_AT(c))[i];
    if (!b || i >= SLOTS + 5)
        return 0;
    u32 id = *spill(b, c, i);
    return id < *(u32 *)root ? *(u8 **)(root + 4) + 84 * id : 0;
}

static NI void put_slot(u8 *b, u32 c, u32 i, u8 *p) {
    if (i < SLOTS)
        ((u8 **)CLUB_AT(c))[i] = p;
    else
        *spill(b, c, i) = p ? (u16)((u32)(p - *(u8 **)((u8 *)G(ROOT_FIELD) + 4)) / 84u) : 0xFFFFu;
}

static u32 size(const u8 *club) {
    return club[SQUAD_MARK] == 0xA5 && club[SQUAD_COUNT] <= SQUAD_CAP ? club[SQUAD_COUNT] : 0;
}

static u32 limit(u32 c) {
    u8 *b = block();
    return b && (*(u32 *)(b + 28) & 0x100) ? 16 + (*(u32 *)(b + 24) >> c & 1) : 12;
}

u32 FC irs_squad(u32 c, struct line *out) {
    u8 *club = CLUB_AT(c);
    u32 n = 0;
    for (u32 i = 0; i < size(club); i++) {
        u8 *p = slot(c, count_of(club) + i);
        if (p) {
            out[n].p = p;
            out[n++].e = 0;
        }
    }
    return n;
}
