// A club's way through the playoffs, for every page that lists its games. Include it behind week.h.
// The table of games holds both clubs of a playoff game as numbers from the first day on, and a club nobody knows yet is number
// 0, which is a real club: the 49ers. So no page may take a club from a playoff game without asking PLAYOFF_KNOWN first.
// The order is the game's own (0x2A7E50, 0x247690): rows 0 to 3 behind the season, first round 2-7, 3-6, 4-5, the AFC's three
// before the NFC's three; second round number 1 at home against the lowest seed left, then the other two. Without the step for
// 14 teams (nfl2k5_playoffs14) the first round is 4-5, 3-6 per conference and numbers 1 and 2 rest: a fifth game tells which.
#ifndef PLAYOFFS_H
#define PLAYOFFS_H
#define PLAYOFF_BYTE(a) (*(volatile unsigned char *)(a))
#define PLAYOFF_GAME(w, g, k) PLAYOFF_BYTE(0xe57c40 + ((w) * 17 + (g)) * 8 + (k))              // 0 = state (3 played, 7 none), 1 = home club, 2 = visitor
#define PLAYOFF_KNOWN(w, g, visitor) PLAYOFF_BYTE(0xe57954 + ((w) * 17 + (g)) * 2 + (visitor))
#define PLAYOFF_NFC(i) (*(volatile U *)(0xe576d4 + 4 * (i)) < 4)                                // a club's division: 0 to 3 NFC, 4 to 7 AFC
// Is club i in game g of row w? 0 no, 1 at home, 2 as visitor.
WEEK_USE U playoff_side(U i, U w, U g) {
  for (U k = 1; k < 3; k++) if (PLAYOFF_GAME(w, g, 0) != 7 && PLAYOFF_GAME(w, g, k) == i && PLAYOFF_KNOWN(w, g, k - 1)) return k;
  return 0;
}
WEEK_USE U playoff_firsts(void) { return PLAYOFF_GAME(WEEK_LENGTH, 4, 0) == 7 ? 2 : 3; }         // first-round games of a conference
// 1 to 7, 0 = not in the playoffs.
WEEK_USE U playoff_seed(U i) {
  U n = playoff_firsts();
  for (U g = 0; g < 2 * n; g++) {
    U k = playoff_side(i, WEEK_LENGTH, g), home = n == 3 ? g % 3 + 2 : 4 - g % 2;
    if (k) return k == 1 ? home : 9 - home;                       // 2-7, 3-6, 4-5: nine together
  }
  for (U g = 0; g < 4; g++) if (playoff_side(i, WEEK_LENGTH + 1, g) == 1) return g % 2 + 1;       // no first-round game, so he rested
  return 0;
}
WEEK_USE U playoff_lost(U i, U w) {
  for (U g = 0; g < 6; g++) {
    U k = playoff_side(i, w, g);
    if (!k || PLAYOFF_GAME(w, g, 0) != 3) continue;
    int s[2] = {0, 0};
    for (U q = 0; q < 10; q++) s[q / 5] += PLAYOFF_BYTE(0xe587f0 + (w * 17 + g) * 10 + q);      // the home club's five quarters first
    return s[k - 1] < s[2 - k];
  }
  return 0;
}
// What stands in row w of a club that has no game there.
WEEK_USE Text playoff_row(U i, U w) {
  U r = w - WEEK_LENGTH, seed = playoff_seed(i);
  if (!seed) return r ? u"NO GAME" : u"MISSED THE PLAYOFFS";
  if (!r) return u"FIRST-ROUND BYE";
  for (U q = 0; q < r; q++) if (playoff_lost(i, WEEK_LENGTH + q)) return q + 1 == r ? u"ELIMINATED" : u"NO GAME";
  return u"TO BE DECIDED";
}
// A club of the game that nobody knows yet.
WEEK_USE Text playoff_unknown(U w, U g, U visitor) {
  return visitor && w == WEEK_LENGTH + 1 && !(g & 1) && PLAYOFF_KNOWN(w, g, 0) ? u"LOWEST SEED LEFT" : u"TO BE DECIDED";
}
// The round in the narrow column under WEEK.
WEEK_USE Text playoff_short(U w) {
  static const Text names[] = {u"WC", u"DIV", u"CONF", u"SB"};
  return w - WEEK_LENGTH < 4 ? names[w - WEEK_LENGTH] : u"";
}
#endif
