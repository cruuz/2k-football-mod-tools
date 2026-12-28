/* Shared, word for word, with the wide pages of tools/roster_table/reserve_facts.c, which show the same men and numbers. The pay of a man who comes from a practice squad. */
/* the league minimum for his years, as the economy owner computes it (floor_of), up to the next step a contract can hold: that is what he really costs */
static const u16 minimums[8] = {885 / 5, 1005 / 5, 1075 / 5, 1145 / 5, 1215 / 5, 1215 / 5, 1215 / 5, 1300 / 5};   /* steps of 5,000 dollars, by years: data/nfl2k5_franchise_economy.json */
SHARED u32 FC minimum(const u8 *p) {
    u32 years = p[0x25] & 31, season = G(LEAGUE_SEASONS);
    return (minimums[years < 7 ? years : 7] + (season < 4 ? season : 4) * 9 + 7) / 8 * 10;       /* a contract is stored in steps of 40,000 dollars, ten units */
}
