// The picture between "SKIP" and the first view of the field: who plays whom, where, and how strong they are. The game keeps
// its own time for it (its old scene goes on running unseen, 0xF4A9A).
#include "rest.h"
#define HOME V(0xe5fe68)
#define AWAY V(0xe5fe6c)
#define PLACE V(0xe5fe64)                // the stadium's row: +0 name, +8 city
#define LEAGUE (V(0xe576a0) == 2)         // a game of MyNFL
#define ONLINE V(0xbb7f4c)
#define NICK(t) ((Text)V((t) + 0x104))
extern const U rating_calls[3];
typedef float (FAST *Rating)(U);

#include "../menu_look/bar_colors.h"
static U second_colour(U team) { U n = art_code(team); return n < sizeof bar_colors / sizeof *bar_colors ? bar_colors[n].wing2 : 0; }
static U surface(U team) {
  U c = wall_colour(team), own = club_colour(team), v = 0xff000000;
  if ((c >> 16 & 255) < 2 * (c >> 8 & 255) || (c >> 16 & 255) < 2 * (c & 255) || (own >> 16 & 255) < 2 * (own >> 8 & 255)) return c;       // no red
  if ((c >> 8 & 255) > (c & 255) + 24) return c;       // orange
  for (int i = 0; i < 24; i += 8) { U k = (own >> i & 255) * 290 >> 8; v |= (k > 255 ? 255 : k) << i; }
  return v;
}
static U apart(U a, U b) {
  int d = 0;
  for (int i = 0; i < 24; i += 8) { int k = (int)(a >> i & 255) - (int)(b >> i & 255); d += k < 0 ? -k : k; }
  return (U)d;
}
static U alike(U a, U b) { return apart(a, b) < 112; }
// Two clubs at the ends of a strip: each in its own deep colour (the bands of the in-game panels: navy, cardinal), the darkest
// raised until they show on the glass. Too close: the visitor takes the first of the scorebar's colours that is far enough away.
static U at_most(U c, U top) {
  U most = 0, v = 0xff000000;
  for (int i = 0; i < 24; i += 8) if ((c >> i & 255) > most) most = c >> i & 255;
  if (most <= top) return c;
  for (int i = 0; i < 24; i += 8) v |= (c >> i & 255) * top / most << i;
  return v;
}
static U raised(U c) {
  U most = 0, v = 0xff000000;
  for (int i = 0; i < 24; i += 8) if ((c >> i & 255) > most) most = c >> i & 255;
  if (!most || most >= 0x78) return c;
  for (int i = 0; i < 24; i += 8) v |= (c >> i & 255) * 0x78 / most << i;
  return v;
}
void deep_sides(U away, U home, Sides *s) {
  U n = away ? art_code(away) : ~0u;
  s->wing[0] = away ? raised(club_colour(away)) : 0;
  s->wing[1] = home ? raised(club_colour(home)) : 0;
  if (!away || !home || away == home || !alike(s->wing[0], s->wing[1]) || n >= sizeof bar_colors / sizeof *bar_colors) return;
  U other[] = {bar_colors[n].plate, at_most(bar_colors[n].wing, 0xa0), bar_colors[n].plate2, at_most(bar_colors[n].wing2, 0xa0)}, best = 0;
  for (U i = 0; i < 4; i++) {
    U c = raised(other[i]), far = apart(c, s->wing[1]);
    if (far > best) { best = far; s->wing[0] = c; }
    if (far >= 130) break;
  }
}
// Who changes colour is the shared rule's word, sides(): the visitor. What stays in its first colour takes, on a surface this
// large, the club's own red: the scorebar's reads as pink. Washington keeps its burgundy as the visitor too, the home club changes.
#define WASHINGTON 29
void versus_colours(const U *team, Sides *c) {
  U own[2] = {surface(team[0]), surface(team[1])};
  sides(team[0], team[1], c);
  if (team[0] == team[1]) return;
  U k = c->wing[0] != wing_colour(team[0]) || alike(own[0], own[1]) ? 0 : 2;         // 0: the visitor changes
  if (!k && art_code(team[0]) == WASHINGTON) k = 1;
  for (U i = 0; i < 2; i++) if (i != k) c->wing[i] = own[i]; else { U s = second_colour(team[i]); c->wing[i] = s ? s : 0xffc3cad2; }
}
#include "../team_select/old_mark.h"
extern void crest(U, float, float, float, float, U);
// A team's mark: a historic team's own, else today's.
static void team_mark(U team, float x, float y, float h) {
  U t;
  if (!own_mark(u"LOADINGLOGOS", team, &t)) logo(team, x, y, h);
  else if (t) crest(t, (x - h / 2) * 640 / page_w, (x + h / 2) * 640 / page_w, (y - h / 2) * 448 / 960, (y + h / 2) * 448 / 960, ~0u);
}
void versus(void) {
  static const Text words[] = {u"OFFENSE", u"DEFENSE", u"OVERALL"};
  U team[] = {AWAY, HOME};
  if (!team[0] || !team[1]) return;
  float mid = page_w / 2, x0 = 72, x1 = page_w - 72, y0 = 92, base = 636, y1 = 868;
  W b[96];
  Sides c;
  loading_logos = 1;
  versus_colours(team, &c);
  backdrop();
  glass(x0, y0, x1, y1, c.wing[0], c.wing[1]);
  for (U k = 0; k < 2; k++) {
    float x = k ? x1 - 330 : x0 + 330;
    team_mark(team[k], x, y0 + 226, 370);
    upper(b, NICK(team[k]), b + 90);
    text(x, y0 + 446, b, 64, 560, NOW, MIDDLE);
    // over the network the game showed who plays here
    Text who = ONLINE ? (Text)((U (*)(void))(k ? 0x1291f0 : 0x129220))() : 0;
    W *e = b;
    *b = 0;
    if (LEAGUE) {
      e = put_number(e, (int)season_count(team[k], 0)); *e++ = '-';
      e = put_number(e, (int)season_count(team[k], 1));
      U ties = season_count(team[k], 2);
      if (ties) { *e++ = '-'; e = put_number(e, (int)ties); }
      e = put(e, u", ");
    }
    if (who) upper(e, who, b + 90); else put(e, k ? u"HOME" : u"VISITORS");
    text(x, y0 + 504, b, 24, 480, NORMAL, MIDDLE);
  }
  text(mid, y0 + 236, LEAGUE ? week_between(league_week()) : u"AT", 58, 0, NOW, MIDDLE);
  U row = PLACE;
  if (row) {
    upper(b, (Text)V(row), b + 90);
    holder_in(mid, y0 + 1, 560, 54, 0xffb00d12, b, 27);
    upper(b, (Text)V(row + 8), b + 90);
    if (*b) text(mid, y0 + 88, b, 21, 480, NORMAL, MIDDLE);
  }
  if (LEAGUE) {
    week_put(b, league_week());
    capsule(mid, y0 + 330, week_room(b, 26, 220), 52, b, 26);
  }
  // the ratings Team Select shows, side by side
  plate(x0 + 2, base, x1 - 2, y1 - 2, 9, 0xff0d0e10);
  fill(x0 + 2, base, x1 - 2, base + 20, 0xff0d0e10, 0xff0d0e10);
  mark(mid, 914, 34);
  for (U i = 0; i < 3; i++) {
    int v[2];
    float y = base + 44 + 72 * (float)i;
    for (U k = 0; k < 2; k++) v[k] = (int)(((Rating)rating_calls[i])(team[k]) * 100);
    text(mid, y, words[i], 24, 240, NORMAL, MIDDLE);
    for (U k = 0; k < 2; k++) {
      float side = k ? 1 : -1, from = mid + side * 150, full = 420, len = full * (float)(v[k] < 0 ? 0 : v[k] > 100 ? 100 : v[k]) / 100;
      fill(side < 0 ? from - full : from, y - 9, side < 0 ? from : from + full, y + 9, 0xff24272c, 0xff24272c);
      fill(side < 0 ? from - len : from, y - 9, side < 0 ? from : from + len, y + 9, c.wing[k], c.wing[k]);
      number(from + side * (full + 60), y, v[k], 40, v[k] >= v[!k] ? NOW : OVER, MIDDLE);
    }
  }
  usual_camera();
  loading_logos = 0;
}
// The loader keeps four cards (0xF531F): two helmets for the studio before, and both clubs' logos, asked for while the studio
// still shows, so they are there when this picture opens.
void versus_ask(void) {
  for (U k = 0; k < 2; k++) {
    W name[24];
    U team = k ? HOME : AWAY, own;
    if (!team || !V(team + 0x10c) || own_mark(u"LOADINGLOGOS", team, &own)) continue;
    put(put(put(name, u"logo_"), (Text)V(team + 0x10c)), u"_0");
    ((U (FAST *)(Text, U, Text))0x449e0)(u"LOADINGLOGOS", 0x52545854, name);
  }
}
// Entries of the show's table (0xF4ECC). Studio: ask, then the game's own code. Kickoff: our picture; camera kept and put back
// as the game does it, and its old scene still sets the time.
__asm__(".text\n.globl versus_early, versus_scene\n"
        "versus_early: call versus_ask\n push $0xf4c54\n ret\n"
        "versus_scene: lea 0x10(%esp), %ecx\n mov $0x2ad80, %eax\n call *%eax\n call versus\n push $0xf4d34\n ret\n");
