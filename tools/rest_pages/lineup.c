// Player Lineup, Scramble Starters and Fantasy Draft: one page with three modes. The eight places of a picture are the
// page's own (0xAE7C8C: column * 2 + row), the second eight in the draft are those of the other side (0xAE7D2C).
#include "rest.h"
#include "../menu_look/shown.h"
typedef struct { U kind, there, open, player, team; } Place;          // kind 1 = player, 2 = a whole defense, the rest = a picture for "still free"
#define PLACES(side) ((const volatile Place *)(0xae7c8c + 0xa0 * (side)))
#define GROUP    V(0xae7c54)
#define MODE     V(0xae7c58)
#define COLUMN   V(0xae7c60)
#define LINE     V(0xae7c64)
#define DRAFTING (V(0xae7c84) == 1)
#define CHOOSER  V(0xae8450)                                          // 1 = home
W *feet(W *b, U p);
static U side_team(U home) { return ((U (*)(void))(home ? 0x77b00 : 0x77b40))(); }
static Text nick(U team) { return (Text)V(team + 0x104); }

// What a free place of the draft wants, in the order of the page's own table 0xAE85C8.
static Text wanted(U kind) {
  static const Text word[] = {u"QUARTERBACK", u"TIGHT END", u"WIDE RECEIVER", u"KICKER", u"RUNNING BACK", u"BACK OR RECEIVER", u"DEFENSE"};
  return kind >= 12 && kind <= 18 ? word[kind - 12] : 0;
}
static void line_up(W *b, W *end, U p, U first) {
  Text n = (Text)V(p + (first ? 0x10 : 0x14));
  upper(b, n ? n : u"", end);
}
static float shrink(float x, float y, Text s, float h, float least, float room, U c) {       // a long name gets smaller first, narrower last
  while (h > least && text_width(s, h) > room) h -= 1;
  return text(x, y, s, h, room, c, LEFT);
}
static U card(const volatile Place *p, U team, float x0, float x1, float y0, float y1, U chosen, U ask) {
  float w = x1 - x0, high = y1 - y0;
  U kind = p->kind, who = p->there && kind == 1 ? p->player : 0, unit = p->there && kind == 2 ? p->team : 0;
  U side = w > 480, ready = 1;                                        // two cards a row: photo left, words right
  if (unit) team = unit;
  U light = who || unit ? wing_colour(team) : 0;
  glass(x0, y0, x1, y1, light, 0);
  if (chosen) plate(x0 - 5, y0 - 5, x1 + 5, y1 + 5, 14, 0xfff4f5f7), plate(x0, y0, x1, y1, 10, 0xff101114);
  float photo_side = high - 129 < w - 88 ? high - 129 : w - 88, floor = side ? y1 - 5 : y0 + 5 + photo_side, cut = who || side ? x0 + floor - y0 : x1 - 5, more = side ? 0 : (y1 - floor - 124) / 36, l = side ? cut + 28 : x0 + 20, r = x1 - 18, y = side ? y0 + high / 2 - 92 : floor + 28 + more * 7;     // the portraits are square, 128 points a side
  W b[40];
  if (!who && !unit) {
    Text need = wanted(kind);
    fill(x0 + 5, y0 + 5, cut, floor, 0xff24272c, 0xff15171a);
    if (need || kind == 19) text((x0 + 5 + cut) / 2, (y0 + 5 + floor) / 2, u"?", 96, 0, chosen ? NOW : 0xff50555d, MIDDLE);
    if (need) {
      shrink(l, floor + 40, need, 26, 19, r - l, chosen ? NOW : NORMAL);
      text(l, floor + 80, chosen ? u"PICK YOUR STARTER" : u"STILL OPEN", 18, r - l, OVER, LEFT);
    } else if (kind == 19) text(l, floor + 58, u"NOT SCRAMBLED YET", 19, r - l, OVER, LEFT);
    return 1;
  }
  if (unit) {
    fill(x0 + 5, y0 + 5, cut, floor, wall_colour(unit), 0xff101114);
    logo(unit, (x0 + 5 + cut) / 2, (y0 + 5 + floor) / 2, (floor - y0) * .8f);
    upper(b, nick(unit), b + 38);
    shrink(l, floor + 40, b, 32, 22, r - l, NOW);
    text(l, floor + 80, u"DEFENSE", 18, r - l, OVER, LEFT);
    return 1;
  }
  Area f = {x0 + 5, y0 + 5, cut, floor};
  if (ask) ready = photo(&f, who, team); else fill(f.x0, f.y0, f.x1, f.y1, wall_colour(team), 0xff101114);
  int best = shown_overall(who);
  line_up(b, b + 38, who, 1);
  text(l, y, b, side ? 22 : 18 + more * 2, r - l, NORMAL, LEFT);
  if (!side) {                                                        // beside the photo: his team's mark, his overall
    float m = (cut + x1) / 2, big = x1 - cut > 140;
    logo(team, m, y0 + (big ? 66 : 46), big ? 104 : 62);
    number(m, floor - (big ? 58 : 50), best, big ? 60 : 34, NOW, MIDDLE);
    text(m, floor - 16, big ? u"OVERALL" : u"OVR", big ? 17 : 15, 0, OVER, MIDDLE);
  }
  line_up(b, b + 38, who, 0);
  shrink(l, y + (side ? 40 : 32 + more * 6), b, side ? 42 : 32 + more * 4, side ? 28 : 22, r - l, NOW);
  W *e = b;
  e = put(put_number(put(e, u"NO. "), (int)(V(who + 0x20) >> 3 & 127)), u"  ");      // 0 is a number too
  put(e, spelled((Text)((U (FAST *)(U))0xe5fc0)(who)));
  text(l, y + (side ? 84 : 68 + more * 12), b, side ? 20 : 17 + more * 1.5f, r - l, OVER, LEFT);
  if (side) {
    fill(l, y + 112, r, y + 114, RULE, RULE);
    float wide = number(l, y + 152, best, 50, NOW, LEFT);
    text(l + wide + 14, y + 164, u"OVERALL", 20, 0, NORMAL, LEFT);
    e = put(feet(b, who), u"  ");
    e = put(put_number(e, *(volatile unsigned char *)(who + 0x2a) + 150), u" LB");
    U year = V(who + 0x24) >> 8 & 31;
    if (year == 1) put(e, u"  ROOKIE"); else if (year) put_number(put(e, u"  YEAR "), (int)year);
    text(l, y + 204, b, 18, r - l, OVER, LEFT);
  }
  return ready;
}
static void modes(float x0, float y0, float x1, float y1) {
  static const Text name[] = {u"PLAYER LINEUP", u"SCRAMBLE STARTERS", u"ESPN FANTASY DRAFT"};
  static const Text tell[] = {u"THE STARTERS OF BOTH TEAMS, GROUP BY GROUP", u"EVERY STARTER IN THE NFL GOES TO A RANDOM TEAM. YOUR ROSTERS COME BACK WHEN YOU LEAVE",
    u"PICK YOUR OWN STARTERS AND A DEFENSE. EACH PICK REPLACES THE TEAM'S REGULAR STARTER"};
  glass(x0, y0, x1, y1, 0, 0);
  U m = MODE < 3 ? MODE : 0;
  for (U i = 0; i < 3; i++) {
    float t = y0 + 8 + 68 * (float)i;
    if (i == m) plate(x0 + 8, t + 2, x1 - 8, t + 66, 10, 0xfff4f5f7);
    text(x0 + 26, t + 34, name[i], 21, x1 - x0 - 52, i == m ? INK : NORMAL, LEFT);
  }
  float y = y0 + 252;
  fill(x0 + 24, y - 24, x1 - 24, y - 22, RULE, RULE);
  in_lines(x0 + 26, y + 8, x1 - x0 - 48, tell[m], 18, OVER);
  // whose row is whose
  y = y1 - 128;
  fill(x0 + 24, y - 24, x1 - 24, y - 22, RULE, RULE);
  for (U h = 0; h < 2; h++) {
    U t = side_team(h);
    if (!t) continue;
    W b[32];
    float at = y + 18 + 56 * (float)h;
    logo(t, x0 + 52, at, 48);
    upper(b, nick(t), b + 30);
    text(x0 + 90, at - 12, b, 21, x1 - x0 - 112, NORMAL, LEFT);
    text(x0 + 90, at + 14, h ? u"HOME" : u"AWAY", 18, 0, OVER, LEFT);
  }
}
// During the draft: what the other side has picked so far, in the same eight places.
static void others(float x0, float y0, float x1, float y1, U over) {
  U team = side_team((CHOOSER == 1) == over);
  W b[48];
  glass(x0, y0, x1, y1, team ? wing_colour(team) : 0, 0);
  if (team) {
    logo(team, x0 + 62, y0 + 48, 68);
    upper(b, nick(team), b + 40);
    text(x0 + 108, y0 + 36, b, 22, x1 - x0 - 124, NOW, LEFT);
    text(x0 + 108, y0 + 64, u"PICKED SO FAR", 18, x1 - x0 - 124, OVER, LEFT);
  }
  float step = (y1 - y0 - 104) / 8;
  static const Text brief[] = {u"QB", u"TE", u"WR", u"K", u"RB", u"RB/WR", u"DEF"};
  for (U i = 0; i < 8; i++) {
    U k = i % 4 * 2 + i / 4, kind = V(0xae85c8 + 4 * i);
    const volatile Place *p = PLACES(!over) + k;
    float y = y0 + 98 + step * ((float)i + .5f);
    fill(x0 + 24, y - step / 2, x1 - 20, y - step / 2 + 2, RULE, RULE);
    text(x0 + 26, y, brief[kind - 12], 18, 62, OVER, LEFT);
    if (p->kind == 1 && p->player) line_up(b, b + 40, p->player, 0);
    else if (p->kind == 2 && p->team) upper(b, nick(p->team), b + 40);
    else put(b, u"OPEN");
    U got = (p->kind == 1 && p->player) || (p->kind == 2 && p->team);
    shrink(x0 + 96, y, b, 23, 18, x1 - x0 - 116, got ? NORMAL : 0xff4c5159);
  }
}
void lineup(U *menu) {
  static const Text title[] = {u"PLAYER LINEUP", u"SCRAMBLE STARTERS", u"ESPN FANTASY DRAFT"};
  // Who quits a draft halfway and opens Lineup again stands on Player Lineup's page while the mode still says Fantasy Draft (seen in the
  // running game: A started a draft there). The game's own end of a draft (0x34CC70) sets these four; so does this.
  if (menu[2 * menu[0x40]] == 0x55d2c8 && MODE == 2 && !DRAFTING) { V(0xae7c5c) = 1; COLUMN = ~0u; LINE = 0; MODE = 0; }
  U away = side_team(0), home = side_team(1), draft = DRAFTING, m = MODE < 3 ? MODE : 0;
  // When the draft changes sides the page counts half a second down (0xAE84E4 = 2, 0xAE84E8): the cards of the one leave, those
  // of the other come. The old page pushed both across the picture; here they go and come at the right, clear of the panel.
  float left_over = draft && V(0xae84e4) == 2 ? *(volatile float *)0xae84e8 * 2 : 1, away_by = 0;
  U over = left_over < .5f;
  if (left_over < 1) { away_by = over ? left_over * 2 : (1 - left_over) * 2; if (away_by < 0) away_by = 0; away_by *= away_by * (page_w - 380); }
  U home_picks = (CHOOSER == 1) != over;
  W sub[80], *e = sub;
  if (draft) {
    U t = side_team(home_picks);
    if (t) e = upper(e, nick(t), sub + 40);
    // two times the same club: the page adds which one it is, as the old one did
    if (away && home && ((U (FAST *)(U, U))0x30c40)(V(away + 0x104), V(home + 0x104)) == 1) e = put(e, home_picks ? u" (HOME)" : u" (AWAY)");
    e = put(e, u" ON THE CLOCK");
  } else if (away && home) { e = upper(e, (Text)V(away + 0x104), sub + 36); e = put(e, u" AT "); e = upper(e, (Text)V(home + 0x104), sub + 76); }
  *e = 0;
  Page p = {title[draft ? 2 : m], 0, 0, 0, PAGE_OWN_LIST, sub, 0, 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, y0 = b.list.y0, y1 = b.list.y1, low = draft ? y1 : y1 - 74, l = x0 + 318;
  if (draft) others(x0, y0, l - 14, low, over); else modes(x0, y0, l - 14, low);
  U free = !draft && m == 2 && !V(0xae7c88);                          // before the draft: the eight open places
  if (!draft) {
    static const Text group[] = {u"KEY PLAYERS", u"BACKFIELD", u"RECEIVERS", u"D-LINE", u"LINEBACKERS", u"SECONDARY", u"SPECIAL TEAMS"};
    glass(x0, low + 14, x1, y1, 0, 0);
    float step = (x1 - x0 - 16) / 7, y = (low + 14 + y1) / 2;
    if (free) text((x0 + x1) / 2, y, u"EIGHT PICKS FOR EACH TEAM, THE TWO SIDES TAKE TURNS", 19, 0, NORMAL, MIDDLE);
    else for (U i = 0; i < 7; i++) {
      float x = x0 + 8 + step * ((float)i + .5f);
      if (i == GROUP) plate(x - step / 2 + 3, low + 22, x + step / 2 - 3, y1 - 8, 8, 0xfff4f5f7);
      text(x, y, group[i], 19, step - 24, i == GROUP ? INK : NORMAL, MIDDLE);
    }
  }
  const volatile Place *place = PLACES(draft && over);
  U n = 0, ask = 1;
  for (U k = 0; k < 8; k++) if (place[k].there && k / 2 + 1 > n) n = k / 2 + 1;
  if (n) {
    float w = (x1 - l - 14 * (float)(n - 1)) / (float)n, h = (low - y0 - 14) / 2;
    for (U k = 0; k < 8; k++) if (place[k].there) {
      float x = l + away_by + (w + 14) * (float)(k / 2), y = y0 + (h + 14) * (float)(k & 1);
      U t = draft || free ? side_team(home_picks) : side_team(k & 1);
      if (x > page_w) continue;
      ask &= card(place + k, t, x, x + w, y, y + h, draft && left_over >= 1 && COLUMN == k / 2 && LINE == (k & 1), ask);
    }
  } else { Area a = {l, y0, x1, low}; empty(&a, u"NO PLAYERS IN THIS GROUP"); }
  // While the page's own first window stands (0xAE7C68, 0xAE7C80 = 1) the game takes only the A that closes it: no way back, no groups.
  U here = menu[2 * menu[0x40]], told = !draft && ((here == 0x55d4b8 && V(0xae7c68) == 1) || (here == 0x55d6a8 && V(0xae7c80) == 1));
  prompt(B_B, told ? u"" : u"BACK");
  if (draft) { prompt(B_A, u"PICK"); prompt(B_PAD, u"MOVE"); prompt(B_TRIGGERS, u""); }
  else {
    prompt(B_PAD, u"MODE");
    prompt(B_TRIGGERS, free || told ? u"" : u"GROUP");
    prompt(B_A, told ? u"CONTINUE" : m == 1 ? V(0xae7c6c) ? u"SCRAMBLE AGAIN" : u"SCRAMBLE" : m == 2 ? u"START DRAFT" : u"");
    prompt(B_START, m ? u"PLAYER LINEUP" : u"");
  }
  page_end();
  // the page's own first window; the core draws every window of the game in the look
  if (m == 1 && !draft) ((U (FAST *)(U, U, U))0x14dc40)(0xae83c4, 1, 0);
  else if ((m == 2 || draft) && V(0xae7c80)) ((U (FAST *)(U, U, U))0x14dc40)(0xae8408, 1, 0);
}
