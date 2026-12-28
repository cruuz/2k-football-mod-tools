// Team Select for two sides: seven records with one drawing (0x52728C from the main menu and six more). The two clubs stand mask
// to mask, below them the scorebar's glass with names, ratings and uniforms. The game keeps every button, the club lists, random
// team, uniforms, VIPs and the way on; only the drawing is ours. The change from helmet to uniform is the game's own clock too.
#include "../controller_assign/pieces.h"
#define DT (*(const float *)((U)menu + 0x104))
#define KIND(side) V(0xae2b5c + 12 * !(side))                 // the game's word: 0 = helmet, 1 = uniform; its places are home, visitors
#define SHOWN(side) (*(const volatile float *)(0xae2b60 + 12 * !(side)))  // 1 = helmet, 0 = uniform, between: one goes over into the other
#define COUNT(side, i) (0xae2b70 + 0x2c * (3 * !(side) + (i)))     // +0 the number that runs, +4 where it runs to
#define ROLLS(side) V((side) ? 0xacf680 : 0xacf684)               // random team: steps still to come
#define MODE V(0xacf614)
#define ONLINE CALL0(0x128c70)
// Two archives of our own: the helmets of the 32 clubs (512 x 256), and what is 256 x 256: whole uniforms, helmets of the other teams.
#define HELMETS u"BIGHELMETS"
#define KITS u"BIGKITS"
#define KIT_WIDE 330                                            // of 540 high; as rendered
#define STAND 644                                               // the uniforms end here, behind the plate with the controllers
#define KEPT 8                                                  // pictures in memory: both sides', their neighbours', the ones that go
#define ROOM (12u << 20)
#define CLUBS 40
// Written by the build when the pictures are on the disc (mod_editor/core/nfl2k5_team_select.py, install_pictures): whether they are, and
// the number + 1 of the helmet picture for club (file number), side (visitors, home), style. 0 = that kit has none.
const volatile U big_there = 0;
const volatile unsigned short big_helmet[CLUBS][2][16] = {{{0}}};
#define FROM(group, name) (((U (FAST *)(Text, U, Text))0x449e0)(group, 0x52545854, name))
#define IN(group, name) (((U (FAST *)(Text, U, Text))0x42ff0)(group, 0x52545854, name))
typedef struct { U team, style, got, there; } Found;
static struct { U here, open, slot[9], kits[9]; struct { W name[14]; } now[2][3], asked; float kit_form; U rated[2], turn; Found (*once)[2]; } s;
// asked: the picture large() looked for. now: what each side showed last, the large helmet, the uniform, the helmet beside it; by name,
// because all historic teams come into the same record. kit_form: 0 = helmets, 1 = uniforms
// rated, turn: whose ratings are worked out, and which one is next. once: what large() found in this picture; the page asks for the same
// two or three times, and the game goes through the whole archive by name for each. Only while Team Select draws its two sides, else 0.

// The large picture of this kit, helmet (kind 0) or whole uniform (1). *there = the disc has one; 0 = none or still on its way.
static U large(U kind, U side, U team, U style, U *there) {
  static const Text word[] = {u"helm_", u"unif_"};
  U c = team ? art_code(team) : CLUBS, n = !kind && c < CLUBS && style < 16 ? big_helmet[c][side][style] : 0;
  W *name = s.asked.name;
  *there = 0;
  if (!s.open || !team || !V(team + 0x10c)) return 0;
  if (n) put_number(put(name, u"big_"), (int)n - 1); else card_name(name, word[kind], side, team, style);
  if (s.once && s.once[kind][side].team == team && s.once[kind][side].style == style) { *there = s.once[kind][side].there; return s.once[kind][side].got; }
  *there = n ? 1 : IN(KITS, name);
  U got = *there ? FROM(n ? HELMETS : KITS, name) : 0;
  if (s.once) s.once[kind][side] = (Found){team, style, got, *there};
  return got;
}
// What one side shows: the large helmet, and the uniform with its helmet beside it. While a picture is on its way the one before stays;
// a uniform changes together with its helmet, so the two are always one kit.
static U again(U side, U k) { return s.now[side][k].name[0] ? FROM(s.now[side][k].name[0] == 'b' ? HELMETS : KITS, s.now[side][k].name) : 0; }
static void look(U side, U team, U style, U dressed, U *helmet, U *there, U *kit, U *beside) {
  U has;
  *beside = *helmet = large(0, side, team, style, there);
  if (*helmet) s.now[side][0] = s.asked;
  else if (*there) *helmet = again(side, 0);
  *kit = dressed ? large(1, side, team, style, &has) : 0;
  if (*kit && (*beside || !*there)) {
    s.now[side][1] = s.asked;
    if (*beside) s.now[side][2] = s.now[side][0]; else s.now[side][2].name[0] = 0;
  } else if (dressed && s.now[side][1].name[0]) { *kit = again(side, 1); *beside = again(side, 2); }
}
static void pictures_open(void) {
  if (s.open || !s.here || !big_there || V(0xb04eac) < ROOM) return;          // also drawn below a question: nothing is opened then
  s.open = 1;
  ((U (FAST *)(Text, Text, U *, U, U, U))0x441b0)(HELMETS, u"helmets.iff", s.slot, CALL0(0x38fb0), KEPT, 0);
  ((U (FAST *)(Text, Text, U *, U, U, U))0x441b0)(KITS, u"bigkits.iff", s.kits, CALL0(0x38fb0), KEPT, 0);
}
static void pictures_close(void) {
  if (s.open) { ((void (FAST *)(Text))0x432f0)(HELMETS); ((void (FAST *)(Text))0x432f0)(KITS); }
  for (U *p = (U *)&s; p < (U *)(&s + 1);) *p++ = 0;
}
static U seen(U c, U n) { return (c & 0xffffff) | n << 24; }
// Soft round light or shadow: full in the middle, gone at the edge. A net of small surfaces, each going from corner to corner. One strip,
// row by row: as a call for each surface these nets were two thirds of all the page's drawing calls. Between two rows the last and the
// first corner stand twice, which draws nothing.
static void soft(float x, float y, float rx, float ry, U c, U n) {
  enum { ACROSS = 8, DOWN = 6 };
  U m[40];
  strip(m);
  for (int r = 0; r < DOWN; r++) for (int i = 0; i <= ACROSS; i++) for (int k = 0; k < 2; k++) {
    float dx = 2.f * (float)i / ACROSS - 1, dy = 2.f * (float)(r + k) / DOWN - 1, f = 1 - dx * dx - dy * dy;
    U a = seen(c, f > 0 ? (U)((float)n * f * f) : 0);
    corner(x + rx * dx, y + ry * dy, a);
    if ((r && !i && !k) || (r < DOWN - 1 && i == ACROSS && k)) corner(x + rx * dx, y + ry * dy, a);
  }
  ((void (*)(void))0x2ca00)();
}
static void draw_part(U t, float x0, float y0, float x1, float y1, U tint, float u0, float u1, float v0, float v1, float depth) {
  picture_part(t, x0 * 640 / page_w, x1 * 640 / page_w, y0 * 448 / 960.f, y1 * 448 / 960.f, tint, u0, u1, v0, v1, depth);
}
#include "old_mark.h"
static U club_mark(U team) {
  W name[24];
  U own;
  if (own_mark(u"LOGOS", team, &own)) return own;
  if (!V(team + 0x10c)) return 0;
  put(put(put(name, u"logo_"), (Text)V(team + 0x10c)), u"_0");
  return PICTURE(name);
}
// The half's ground: the club's colour from its end into the dark middle, its large mark in it.
static void ground(U side, U team, U colour) {
  static const unsigned char step[] = {0, 22, 44, 70, 100}, part_of[] = {200, 176, 126, 56, 8};
  float edge = side ? page_w : 0, wide = page_w / 2 * (side ? -1 : 1);
  U m[40];
  strip(m);
  for (int n = 0; n < 5; n++) {                            // from left to right
    int i = side ? 4 - n : n;
    float at = edge + wide * step[i] * .01f;
    corner(at, 98, part(colour, part_of[i]));
    corner(at, 890, part(colour, part_of[i] / 3));
  }
  ((void (*)(void))0x2ca00)();
  U t = team ? club_mark(team) : 0;
  float x = side ? page_w - 130 : 130, h = 640, y = 400, top = y - h / 2, v = (98 - top) / h;
  if (t) draw_part(t, x - h / 2, top < 98 ? 98 : top, x + h / 2, y + h / 2, 0x48ffffff, 0, 1, top < 98 ? v : 0, 1, 30);
}
// f: 1 = the helmet, 0 = the uniform, between: on the way from one to the other.
static void hero(U side, U team, U style, U colour, float f) {
  float d = side ? 1 : -1, x = page_w / 2 + d * 383, y = 382, w = 580, h = 540;
  U there, t, kit, beside, none, clear = (U)(255 * f), over = clear << 24 | 0xffffff, under = (255 - clear) << 24 | 0xffffff;
  look(side, team, style, clear < 255, &t, &there, &kit, &beside);
  if (clear) {
    soft(x, y + h / 2 - 6, 300, 44, 0, clear * 150 >> 8);
    soft(x, y, 420, 380, colour, clear * 120 >> 8);
    if (t) draw_part(t, x - w / 2, y - h / 2, x + w / 2, y + h / 2, over, 0, 1, 0, 1, 25);
    else if (!there) {                                     // no large one of this kit: the game's own picture, or the club's mark
      U c = card(0, side, team, style, &none);
      if (c) for (U i = 0; i < 25; i++) {                // the game's card ends straight below the helmet: here its lower end runs out
        float at = (float)i / 24, top = i ? .70f + .30f * (at - 1.f / 24) : 0, end = .70f + .30f * at, high = 157 / 256.f, all = 700 * high;
        at = 1 - at * at * (3 - 2 * at);
        draw_part(c, x - 350, y - 215 + all * top, x + 350, y - 215 + all * end, (U)((float)clear * at) << 24 | 0xffffff, 0, 1, high * top, high * end, 25);
      }
      else if (none) { U m = club_mark(team); if (m) draw_part(m, x - 220, y - 220, x + 220, y + 220, over, 0, 1, 0, 1, 25); }
    }
  }
  if (clear < 255) {                                       // the whole uniform towards the middle, its helmet beside it
    float kx = x - d * 98, hx = x + d * 180, hy = 516, k = .47f, low = STAND;
    soft(kx, y, 330, 380, colour, (255 - clear) * 120 >> 8);
    soft(hx, hy + h * k / 2 - 4, 150, 22, 0, (255 - clear) * 150 >> 8);
    if (kit) draw_part(kit, kx - KIT_WIDE / 2, low - h, kx + KIT_WIDE / 2, low, under, 0, 1, 0, 1, 25);
    if (beside) draw_part(beside, hx - w * k / 2, hy - h * k / 2, hx + w * k / 2, hy + h * k / 2, under, 0, 1, 0, 1, 24);
  }
}
// Both sides always show the same: a uniform button of either side brings both uniforms until the last of the two clocks (the
// game's, only read) has run out, and a uniform without a picture keeps both helmets. While a uniform is on its way the form stays as it
// is; the change itself never jumps. 1 = helmets, 0 = uniforms.
static float together(const U *team, const U *style) {
  float a = SHOWN(0), b = SHOWN(1), f = (b < a ? b : a) * 2.5f - .75f;   // the game takes a second, the pictures change within 0.4 of it
  U there;
  f = f < 0 ? 0 : f > 1 ? 1 : f;
  for (U i = 0; i < 2; i++) {
    if (!team[i]) f = 1;
    else if (!large(1, i, team[i], style[i], &there)) f = !there ? 1 : f == 1 ? 1 : s.kit_form > .5f ? 0 : 1;
    if (f == 1) break;
  }
  f = 1 - f;
  s.kit_form = f > s.kit_form + .1f ? s.kit_form + .1f : f < s.kit_form - .1f ? s.kit_form - .1f : f;
  return s.kit_form < .004f ? 1 : s.kit_form > .996f ? 0 : 1 - s.kit_form;
}
// When both sides stand: the clubs beside this one and the uniforms beside this one, so the next press shows its picture at once.
static void neighbours(U side, U team, U style) {
  U list = CALL0(0x2c0d60), there;
  for (int i = 0; i < 2; i++) {
    U next = list ? ((U (FAST *)(U, U))(i ? 0x77950 : 0x778c0))(team, list) : 0;
    if (next) large(0, side, next, *(unsigned char *)(next + 0x192), &there);
  }
  if (KIND(side) != 1) return;
  large(1, side, team, style + 1, &there);
  if (style) large(1, side, team, style - 1, &there);
}
static void ratings(U side, U rated, float x, U align, U other) {
  U kind = V(rated + 0x128);
  for (U i = 0; i < 3; i++) {
    float y = 740 + 49 * (float)i;
    if (kind == 2 || kind == 4) { text(x, y, u"--", 30, 0, OVER, align); continue; }
    int v = (int)(*(const volatile float *)COUNT(side, i) * 100), w = (int)(*(const volatile float *)COUNT(!side, i) * 100);
    v = v > 100 ? 100 : v < 0 ? 0 : v;
    number(x, y, v, 38, other && w > v ? OVER : NOW, align);
  }
}
static void club_bar_text(float x, U side, U team, float room) {
  U align = side ? RIGHT : LEFT;
  W b[64];
  big(b, (Text)V(team + 0x138), b + 60);
  fit(x, 734, b, 22, 18, room, NORMAL, align);
  big(b, (Text)V(team + 0x104), b + 60);
  fit(x, 778, b, 46, 28, room, NOW, align);
}
static void club_bar(U side, U team, U awake) {
  float edge = side ? page_w - 72 : 72, d = side ? -1 : 1, x = edge + d * 178, room = 384;
  U align = side ? RIGHT : LEFT;
  W b[64];
  if (!team) return;
  U m;
  float mx = edge + d * 92;
  if (!own_mark(u"LOGOS", team, &m)) logo(team, mx, 789, 132);
  else if (m) draw_part(m, mx - 66, 789 - 66, mx + 66, 789 + 66, ~0u, 0, 1, 0, 1, 25);
  club_bar_text(x, side, team, room);
  big(b, (Text)CALL0(side ? 0xe3700 : 0xe3720), b + 60);
  float l = side ? x - (awake ? 88 : 0) : x + (awake ? 88 : 0), most = room - (awake ? 88 : 0);
  if (awake) { button(B_PREV_SUB, side ? x - 76 : x, 838, 34); button(B_NEXT_SUB, side ? x - 38 : x + 38, 838, 34); }
  fit(l, 838, b, 22, 18, most, KIND(side) == 1 ? NOW : NORMAL, align);
}
// Who plays: every connected pad on its side with its VIP, in the middle while it has none.
static U pads(void) {
  U on[8], n = 0, here[3] = {0, 0, 0}, done[3] = {0, 0, 0}, vips = CALL0(0x13f980);
  float y = 670;
  for (U i = 0; i < 8; i++) if (((U (FAST *)(U, U))0x709b0)(i, 0)) { on[n++] = i; here[PAD(i, 0) % 3]++; }
  U crowd = here[1] > 2 || here[2] > 2;
  for (U side = 0; side < 2; side++) if (!here[side ? 1 : 2]) text(side ? page_w - 92 : 92, y, u"COMPUTER", 20, 0, NORMAL, side ? RIGHT : LEFT);
  for (U k = 0; k < n; k++) {
    U i = on[k], at = PAD(i, 0) % 3, most = PAD(i, 0x18) == 1, m = done[at]++;
    W b[64], *e = b;
    if (!at) {                                             // in the middle, with the two ways he can go
      float x = page_w / 2 + (PAD_X(i) - 320) / 40 * 120, py = 424 + 56 * (float)m;
      pad_shape(x - 14, py, 54, 0xfffcfcfc, 0xff2a2c30);
      put(put_number(b, (int)i + 1), most ? u" MAX" : u"");
      float w = fit(x + 24, py, b, 22, 18, 100, NOW, LEFT);
      if (V(0xb9c4a4) == 1) arrow(x - 62, py, -1, 0, NOW);
      if (V(0xb9c4a0) == 1) arrow(x + 42 + w, py, 1, 0, NOW);
      continue;
    }
    U home = at == 1;
    float room = (crowd ? 750 : 540) / (float)here[at], x = home ? page_w - 92 - room * (float)m : 92 + room * (float)m, d = home ? -1 : 1;
    Text name;
    __asm__ volatile("call *%1" : "=a"(name) : "r"(0xed380), "a"(i) : "ecx", "edx", "memory", "cc");
    e = put_number(e, (int)i + 1);
    if (name && name[0] && name[0] != '<') {                // a wide name among many pads ends in dots before it gets too narrow to read
      *e++ = ' '; *e++ = ' ';
      W *from = e;
      float space = (room - 110) * 1.25f - text_width(most ? u"1  , MAX" : u"1  ", 18);
      e = big(e, name, b + 40);
      if (here[at] > 1 && text_width(from, 18) > space) {
        do *--e = 0; while (e > from + 1 && text_width(from, 18) > space - 12);
        e = put(e, u"..");
      }
    }
    else if (here[at] == 1) { e = put(e, u"  NO VIP"); }
    if (most) e = put(e, here[at] == 1 ? u",  MAX PASSING" : u", MAX");
    if (CALL0(0x128c70) && ((U (FAST *)(U))0x128c80)(i)) put(e, e == b + 1 ? u"  READY" : u",  READY");          // Xbox Live: this side has accepted the teams
    pad_shape(x + d * 28, y, 52, 0xfffcfcfc, 0xff2a2c30);
    float w = fit(x + d * 66, y, b, 22, 18, room - 110, NOW, home ? RIGHT : LEFT);
    if (vips) { arrow(x + d * (w + 92), y - 10, 0, -1, NOW); arrow(x + d * (w + 92), y + 10, 0, 1, NOW); }
  }
  return crowd;
}
static void team_select(U *menu) {
  U team[2] = {CALL0(0x77b40), CALL0(0x77b00)}, style[2] = {CALL0(0xe30f0), CALL0(0xe3010)}, awake[2] = {0, 0}, there = 1;
  Sides c;
  float mid = page_w / 2;
  W b[64];
  // Where the ratings run to, then the game's own clock for them and for helmet and uniform in turn; both were part of the old drawing.
  // A rating goes through the whole roster: at once for a new club, then one of the six in each picture, in case the roster changes.
  Found once[2][2];
  for (U i = 0; i < 2; i++) once[0][i].team = once[1][i].team = 0;
  s.once = once;
  s.turn = s.turn < 5 ? s.turn + 1 : 0;
  for (U i = 0; i < 2; i++) for (U k = 0; k < 3 && team[i]; k++) {
    U kind = V(team[i] + 0x128);
    if (s.rated[i] == team[i] && s.turn != i * 3 + k && kind != 2 && kind != 4) continue;
    *(volatile float *)(COUNT(i, k) + 4) = kind == 2 || kind == 4 ? -1 : ((Rating)rating_calls[k])(team[i]);
  }
  __asm__ volatile("call *%0" : : "r"(0x31f0a0), "S"(menu) : "eax", "ecx", "edx", "memory", "cc", "st", "st(1)", "st(2)", "st(3)");
  s.rated[0] = team[0]; s.rated[1] = team[1];
  pictures_open();
  two_colours(team, &c);
  for (U i = 0; i < 8; i++) if (((U (FAST *)(U, U))0x709b0)(i, 0) && PAD(i, 0) - 1 < 2) awake[PAD(i, 0) == 1] = 1;
  Page p = {u"TEAM SELECT", 0, 0, 0, PAGE_OWN_LIST, 0, 0, 0};
  page(menu, &p);
  for (U i = 0; i < 2; i++) ground(i, team[i], c.wing[i]);
  float shown = together(team, style);
  for (U i = 0; i < 2; i++) if (team[i]) {
    U have;
    hero(i, team[i], style[i], c.wing[i], shown);
    for (U k = 0; k < 2; k++) if (!large(k, i, team[i], style[i], &have) && have) there = 0;
  }
  s.once = 0;
  if (there) for (U i = 0; i < 2; i++) if (team[i] && !ROLLS(i)) neighbours(i, team[i], style[i]);
  if (shown < 1) {                                          // the plate the uniforms stand behind
    U n = (U)(255 * (1 - shown));
    fill(72, STAND, page_w - 72, 704, seen(0x16181b, n), seen(0x0b0c0d, n));
    fill(72, STAND, page_w - 72, STAND + 2, seen(0x8a9097, n * 3 / 4), seen(0x8a9097, n * 3 / 4));
  }
  capsule(mid, 330, 98, 52, u"AT", 28);
  if (!pads() && V(0xe5fe64)) {
    big(b, (Text)V(V(0xe5fe64)), b + 60);
    fit(mid, 670, b, 22, 18, 400, NORMAL, MIDDLE);
  }
  glass(72, 700, page_w - 72, 878, c.wing[0], c.wing[1]);
  static const Text words[] = {u"OFFENSE", u"DEFENSE", u"OVERALL"};
  for (U i = 0; i < 3; i++) text(mid, 740 + 49 * (float)i, words[i], 22, 0, NORMAL, MIDDLE);
  U both = 1;
  for (U i = 0; i < 2; i++) if (!team[i] || V(team[i] + 0x128) == 2 || V(team[i] + 0x128) == 4) both = 0;
  for (U i = 0; i < 2; i++) if (team[i]) {
    club_bar(i, team[i], awake[i]);
    ratings(i, team[i], i ? mid + 118 : mid - 118, i ? LEFT : RIGHT, both);
  }
  prompt(B_A, u"CONTINUE");
  U any = awake[0] | awake[1];
  prompt(B_TRIGGERS, any ? u"TEAM" : u"");
  prompt(B_WHITE_BLACK, any ? u"UNIFORM" : u"");
  prompt(B_LEFT_STICK, u"SIDE");
  prompt(B_LEFT_CLICK, u"MAX PASSING");
  prompt(B_RIGHT_STICK, any && CALL0(0x13f980) ? u"VIP" : u"");
  prompt(B_RIGHT_CLICK, V(0xb9c4ac) && CALL0(0x13f980) ? u"VIP RECORDS" : u"");
  prompt(B_Y, MODE != 1 && MODE != 7 && MODE != 9 ? u"OPTIONS" : u"");
  prompt(B_B, u"BACK");
  if (any && !ONLINE) {                                       // both buttons of a pair at once: the bar has no picture for that
    float x = page_w - 230;
    x -= text(x, 50, u"RANDOM TEAM", 20, 0, NORMAL, RIGHT) + 12;
    button(B_NEXT_SUB, x - 32, 50, 30); text(x - 42, 50, u"+", 20, 0, NORMAL, MIDDLE); button(B_PREV_SUB, x - 82, 50, 30);
    x -= 118;
    x -= text(x, 50, u"RANDOM NFL TEAM", 20, 0, NORMAL, RIGHT) + 12;
    button(B_RT, x - 32, 50, 30); text(x - 42, 50, u"+", 20, 0, NORMAL, MIDDLE); button(B_LT, x - 82, 50, 30);
  }
  page_end();
  two_clubs[0] = two_clubs[1] = 0;
}
// MyNFL's start, one club beside the list of all 32 (0x589D80): which of them the user plays, and each one's VIP.
#define TAKEN(i) (((U (FAST *)(U))0x31fcf0)(i))
#define LINES 13
static void club_list(U *menu) {
  U list = ((U (FAST *)(U *))0xf31b0)(menu), n = list ? V(list + 0xa4) : 0, at = n ? ((U (FAST *)(U))0x170510)(list) : 0, team[2] = {0, 0}, there;
  if (at >= n) at = 0;
  const volatile U *rows = n ? (const volatile U *)V(list + 0x40) : 0;
  if (n) team[1] = rows[at];
  U first = at > LINES / 2 ? at - LINES / 2 : 0;
  if (first + LINES > n) first = n > LINES ? n - LINES : 0;
  Sides c;
  W b[64];
  pictures_open();
  two_colours(team, &c);
  two_clubs[0] = 0xff30363e;
  Page p = {u"TEAM SELECT", 0, 0, 0, PAGE_OWN_LIST, u"MyNFL", 0, 0};
  page(menu, &p);
  ground(0, 0, 0xff30363e);
  if (team[1]) {
    U style = *(unsigned char *)(team[1] + 0x192);
    ground(1, team[1], c.wing[1]);
    hero(1, team[1], style, c.wing[1], 1);
    if (large(0, 1, team[1], style, &there) || !there) for (int d = -1; d < 2; d += 2) {
      U k = at + (U)d;
      if (k < n) large(0, 1, rows[k], *(unsigned char *)(rows[k] + 0x192), &there);
    }
  }
  glass(72, 118, 812, 878, 0, 0);
  if (n > LINES) {                                           // where in the list this is
    float y0 = 128 + 740 * (float)first / (float)n;
    fill(804, 128, 807, 868, 0xff2a2c30, 0xff2a2c30);
    fill(804, y0, 807, y0 + 740 * LINES / (float)n, NORMAL, NORMAL);
  }
  for (U i = first; i < n && i < first + LINES; i++) {
    float y = 154 + 56 * (float)(i - first);
    U on = i == at, mine = TAKEN(i), t = rows[i];               // 0 the computer, 1 the user, 2 fixed (a lock in the old box)
    Row q = row(84, 796, y - 27, y + 27, ROW_COMING, on);
    plate(108, y - 14, 136, y + 14, 5, on ? 0xff2a2c30 : 0xff8a9097);
    plate(111, y - 11, 133, y + 11, 3, on ? 0xfffafafa : 0xff17181b);
    U m = on ? INK : NOW;
    if (mine == 2) {
      plate(117, y - 9, 127, y + 3, 5, m);
      plate(119, y - 7, 125, y + 3, 3, on ? 0xfffafafa : 0xff17181b);
      fill(115, y - 1, 129, y + 9, m, m);
    } else if (mine) {                                       // the hook of the box
      for (int k = 0; k < 5; k++) fill(114 + (float)k * 2, y - 1 + (float)k * 1.6f, 118 + (float)k * 2, y + 4 + (float)k * 1.6f, m, m);
      for (int k = 0; k < 7; k++) fill(122 + (float)k * 2, y + 5 - (float)k * 2.4f, 126 + (float)k * 2, y + 10 - (float)k * 2.4f, m, m);
    }
    if (on) plate(158, y - 23, 214, y + 23, 7, 0xff17181b);     // white marks (Jets) would vanish on the white row
    logo(t, 186, y, 44);
    big(b, (Text)V(t + 0x104), b + 60);
    fit(234, y, b, 26, 20, 300, on ? q.text : mine ? NOW : q.soft, LEFT);
    if (!mine) continue;
    Text name = ((Text (FAST *)(U))0x1926a0)(((U (FAST *)(U))0x192660)(((U (FAST *)(U))0xc4ce0)(i)));
    if (name && name[0] && name[0] != '<') big(b, name, b + 40); else if (on) put(b, u"NO VIP"); else continue;
    fit(on ? 738 : 772, y, b, 20, 18, 210, q.text, RIGHT);
    if (on) { arrow(760, y - 9, 0, -1, INK); arrow(760, y + 9, 0, 1, INK); }
  }
  if (team[1]) {
    float x0 = 872, x1 = page_w - 72;
    glass(x0, 700, x1, 878, 0, c.wing[1]);
    club_bar_text(x1 - 178, 1, team[1], 296);
    logo(team[1], x1 - 92, 789, 132);
    static const Text words[] = {u"OFFENSE", u"DEFENSE", u"OVERALL"};
    U kind = V(team[1] + 0x128);
    for (U i = 0; i < 3; i++) {
      float y = 740 + 49 * (float)i;
      text(x0 + 28, y, words[i], 22, 0, NORMAL, LEFT);
      if (kind == 2 || kind == 4) { text(x0 + 254, y, u"--", 30, 0, OVER, RIGHT); continue; }
      int v = (int)(((Rating)rating_calls[i])(team[1]) * 100);
      number(x0 + 254, y, v > 100 ? 100 : v < 0 ? 0 : v, 38, NOW, RIGHT);
    }
  }
  prompt(B_A, n ? u"SELECT" : u"");
  prompt(B_RIGHT_STICK, n && TAKEN(at) ? u"VIP" : u"");
  prompt(B_B, u"BACK");
  page_end();
  two_clubs[0] = two_clubs[1] = 0;
}
// Stands in that page's record for 0xF40F0, the handler of pages with a list.
U FAST club_page(U *menu, U message) {
  if (message == 7 || message == 9) return 1;
  if (message == 8) { club_list(menu); return 1; }
  if (message == 5 || message == 2) pictures_close();
  if (message == 3) s.here = 1;
  return ((U (FAST *)(U *, U))0xf40f0)(menu, message);
}
// Stands in the records for 0xF3DA0, the handler of pages without rows.
U FAST select_page(U *menu, U message) {
  if (message == 7 || message == 9) return 1;            // the old scene, the old title bar and foot
  if (message == 8) { team_select(menu); return 1; }
  if (message == 5 || message == 2) pictures_close();
  if (message == 3) s.here = 1;
  return ((U (FAST *)(U *, U))0xf3da0)(menu, message);
}
// In the records' own actions for the old drawing and what lay below it.
U FAST nothing(U a, U b) { (void)a; (void)b; return 1; }
