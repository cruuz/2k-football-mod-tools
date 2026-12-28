// The three needs we write in words: the phone's sentence, its OUR NEEDS and the offseason page's DRAFT NEEDS. Not for the TEAM
// NEEDS page, the suggested players or the computer teams: those keep the game's own list as it is (0x31DEA0).
// That list goes by the team from round 2 on: how many it wants at a position, how many it has, how good they are on average. For
// round 1 it leaves the number out and weighs the positions by their worth on draft day: with the first five picks a quarterback
// comes first for all 32 teams. So before round 2 we ask for round 2.
// Then two things nobody would say: linebackers twice (one position on our discs), and a position of which one man starts while the
// team's best there is 88 or better.
#ifndef NEEDS_SHOWN_H
#define NEEDS_SHOWN_H
enum { NO_NEED = 17, SET_AT = 88 };
int shown_overall(U man);
static void needs_shown(U team, U round, U pick, U *out) {
  U order[17], n = 0;
  for (U i = 0; i < 17; i++) order[i] = NO_NEED;
  ((void (FAST *)(U, U, U, U *))0x31dea0)(team, round && round < 7 ? round : 1, round && round < 7 ? pick : 0, order);
  for (U i = 0; i < 3; i++) out[i] = NO_NEED;
  for (U i = 0; i < 17 && n < 3; i++) {
    U c = order[i] == 10 ? 11 : order[i], skip = c >= NO_NEED;
    for (U k = 0; k < n; k++) skip |= out[k] == c;
    if (!skip && 1u << c & (1u << 0 | 1u << 1 | 1u << 2 | 1u << 7 | 1u << 9 | 1u << 12))        // QB, K, P, RB, TE, C
      for (U k = 0; k < *(volatile unsigned char *)(team + 0x11c); k++) {
        U p = V(team + 4 * k);
        skip |= *(volatile unsigned char *)(p + 0x35) == c && shown_overall(p) >= SET_AT;
      }
    if (!skip) out[n++] = c;
  }
}
#endif
