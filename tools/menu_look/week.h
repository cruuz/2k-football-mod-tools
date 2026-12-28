// The one place that names a week of the league, for every page, the ticker and GameCast. Nobody else prints "WEEK n":
// tests/mod_editor/test_b82_week_names.py reads the sources for it. Include it behind menu.h.
//   preseason   the first row of the schedule holds one game, the Hall of Fame Game: HALL OF FAME WEEK, then PRESEASON WEEK 1,
//               2, 3 as the league counts them. A first row with more games is an ordinary first week.
//   season      WEEK 1 to 17 or 18, by the season's length at 0x5151C4 (0xE576B0 is only the row limit of the part of the year)
//   playoffs    the round's name
#ifndef WEEK_H
#define WEEK_H
#define WEEK_LENGTH (*(volatile unsigned char *)0x5151c4 ? (U)*(volatile unsigned char *)0x5151c4 : 17u)
#define WEEK_GAME(g) (*(volatile unsigned char *)(0xe57c40 + (g) * 8))       // first row's state of game g: 7 = no more games
#define WEEK_USE static __attribute__((unused))
WEEK_USE U week_preseason(void) { return *(volatile U *)0xe576a4 == 7; }
// In front of a team's record in a title: in the preseason the games counted there are the preseason's, and the title says so.
WEEK_USE W *week_record(W *at) { return week_preseason() ? put(at, u"PRESEASON ") : at; }
WEEK_USE U week_hall(void) { return week_preseason() && WEEK_GAME(0) != 7 && WEEK_GAME(1) == 7; }
// The rounds of the playoffs, 0 = wild card, and the round that row w is, 0 = none. SportsCenter says the same words.
WEEK_USE Text week_playoffs(U k) {
  static const Text rounds[] = {u"WILD CARD", u"DIVISIONAL", u"CHAMPIONSHIP", u"SUPER BOWL", u"PRO BOWL"};
  return k > 4 ? 0 : rounds[k];
}
WEEK_USE Text week_round(U w) { return week_preseason() ? 0 : week_playoffs(w - WEEK_LENGTH); }
// The number the league gives row w, 0 = the Hall of Fame week.
WEEK_USE U week_number(U w) { return w + !week_hall(); }
WEEK_USE W *week_put(W *at, U w) {
  Text round = week_round(w);
  if (round) return put(at, round);
  if (!week_number(w)) return put(at, u"HALL OF FAME WEEK");
  return put_number(put(at, week_preseason() ? u"PRESEASON WEEK " : u"WEEK "), (int)week_number(w));
}
// In a narrow column or a capsule under the word WEEK: HOF, 1, 2 ...
WEEK_USE W *week_short(W *at, U w) { return week_number(w) ? put_number(at, (int)week_number(w)) : put(at, u"HOF"); }
// The game's text for a play that counted (0x1341A0). It cuts a field goal's yards off (53.61 = 53), while SportsCenter and the season's
// statistics round them: 54 (a98f9, 12/25). Only type 6; the digits are raised in the game's own buffer, which it writes anew each time.
WEEK_USE Text big_play(U g, U k) {
  W *s = (W *)((U (__attribute__((fastcall)) *)(U, U))0x1341a0)(g, k);
  const U *play = (const U *)(0xe5968c + (g * 5 + k) * 28);
  float yards = *(const float *)(play + 3);
  int n = 0;
  if (play[0] != 6 || yards - (float)(int)yards < .5f) return s;
  while ((U)(s[n] - '0') < 10u) n++;
  while (n > 0 && s[n - 1] == '9') s[--n] = '0';
  if (n > 0) s[n - 1]++;
  return s;
}
// In a sentence of the game's own: Hall of Fame Week, Preseason Week 2, Week 9, Wild Card.
WEEK_USE W *week_sentence(W *at, U w) {
  W *end = week_put(at, w);
  for (W *p = at + 1; p < end; p++) if (p[-1] != ' ' && *p >= 'A' && *p <= 'Z') *p += 32;
  if (!week_number(w) && !week_round(w)) at[5] = 'o';
  return end;
}
// A club without a game in row w: only two clubs play in the Hall of Fame week, so for all others that is no bye.
WEEK_USE Text week_off(U w) { return week_number(w) ? u"BYE WEEK" : u"NO GAME"; }
// How wide the holder or capsule round the words has to be: as wide as it was, or as long words need.
WEEK_USE float week_room(Text words, float letters, float least) { float w = text_width(words, letters) + 40; return w > least ? w : least; }
// Nobody is at home in the Hall of Fame Game, the Super Bowl and the Pro Bowl: VS stands between the two clubs, everywhere else AT.
WEEK_USE U week_neutral(U w) { return week_preseason() ? !week_number(w) : w - WEEK_LENGTH - 3 < 2; }
WEEK_USE Text week_between(U w) { return week_neutral(w) ? u"VS" : u"AT"; }
#endif
