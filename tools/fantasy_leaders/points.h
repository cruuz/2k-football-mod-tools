// Full PPR scoring in one place, for every page that shows fantasy points: FANTASY LEADERS, and MyCareer's own pages.
// ppr_points(number, value, kicker) = what one number of a player is worth, in fiftieths of a point (a passing yard is two). Add it
// up over a game's or a season's numbers, then ppr_text() writes the sum with one decimal. `number` counts as the league's
// store of statistics does (tools/nfl2k5_history): 2 rushing yards, 3 rushing TD, 5 fumbles lost, 8 passing yards, 9 passing
// TD, 10 interceptions thrown, 12 receptions, 13 receiving yards, 14 receiving TD, 39 kick return TD, 42 punt return TD, 72
// two-point tries scored; a kicker: 25 extra points, 61 / 63 field goals up to 29 / 39 yards, 65 up to 49, 67 from 50.
#pragma once
static int ppr_points(unsigned number, int value, unsigned kicker) {
  static const struct { unsigned char number, kicker; short worth; } score[] = {
    {8, 0, 2}, {9, 0, 200}, {10, 0, -100}, {2, 0, 5}, {13, 0, 5}, {3, 0, 300}, {14, 0, 300}, {39, 0, 300}, {42, 0, 300}, {12, 0, 50}, {72, 0, 100}, {5, 0, -100},
    {61, 1, 150}, {63, 1, 150}, {65, 1, 200}, {67, 1, 250}, {25, 1, 50}};
  int sum = 0;
  for (unsigned i = 0; i < sizeof score / sizeof *score; i++) if (score[i].number == number && score[i].kicker == (kicker != 0)) sum += value * score[i].worth;
  return sum;
}
#ifndef PPR_COUNT_ONLY
static W *ppr_text(W *at, int fiftieths) {   // "27.4"
  U a = (U)(fiftieths < 0 ? -fiftieths : fiftieths), t = (a + 2) / 5;
  if (fiftieths < 0 && t) *at++ = '-';
  at = put_number(at, (int)(t / 10));
  *at++ = '.';
  return put_number(at, (int)(t % 10));
}
#endif
