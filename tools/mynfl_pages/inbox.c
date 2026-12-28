// The inbox (0x522A68): the letters on the left, the one under the cursor open on the right, so nobody has to go in and out to
// read. Senders, topics, letters, tables and what A, Y and RT lead to are the game's own (one record of 0x34 bytes a kind at
// 0xAECD00; 45 kinds); its input stays untouched: A opens (and marks as read), then the buttons lead to the pages named.
#include "league.h"
#define MODE V(0xcc1204)                           // 0 = the list, 1 = a letter is open
#define OPENED V(0xcc1210)
#define LETTERS V(0xcc0ff0)
#define NTH(i) ((U)*(volatile W *)(0xcc1214 + 2 * (i)))
#define CURSOR V(0xcc0ff4 + 0xbc)
#define LETTER(i) V(0xe40c90 + 12 * (i))           // 1 = read, 1..6 whom, 7..12 kind, 20..25 club
#define KIND_OF(i) (0xaecd00 + 0x34 * (LETTER(i) >> 7 & 63))
// What a letter's table lists is worked out by the kind's own function (+0x10): number and clubs at 0xCC1AB8, number and men
// at 0xCC1A14, their rounds at 0xCC1A28. The topics of the list write into the same words, so the letter keeps its own copy.
#define CLUBS mail_kept.clubs
#define CLUB_AT(i) mail_kept.club[i]
#define MEN mail_kept.men
#define MAN_AT(i) mail_kept.man[i]
enum { SENDER = 0x400b6227, TOPIC = 0x5962717f, BODY = 0xbd81059d };
extern const unsigned season_base;
extern Text name_of(U p, W *to);
struct { U key, clubs, club[4], men, man[4], round[4], wants[4]; } mail_kept;

// The game words a letter by its sender's record; several wordings of one letter take turns by the club's points.
static Text said(U what, U who, U turn) {
  U r = turn;
  __asm__ volatile("call *%3" : "+a"(r), "+c"(what), "+d"(who) : "r"(0x360230) : "memory", "cc");
  return (Text)r;
}
static U points(void) { return ((One)0xc6780)(CLUB) + ((One)0xc6720)(CLUB); }
static Text topic_of(U i) {
  U k = KIND_OF(i);
  return V(k + 4) ? (Text)((Pair)V(k + 4))(i, V(k)) : said(TOPIC, V(k), points());
}
static Text letter_of(U i) {
  U k = KIND_OF(i);
  *(volatile W *)0xcc1414 = 0;                       // two kinds add to the last words written instead of starting anew (0x361640, 0x361670)
  return V(k + 8) ? (Text)((Pair)V(k + 8))(i, V(k)) : said(BODY, V(k), points());
}
static void big(W *to, Text s, U n) {              // in capitals, without the old "! ... !"
  W *at = to;
  while (*s == '!' || *s == ' ') s++;
  for (; *s && n > 1; s++, n--) *at++ = *s >= 'a' && *s <= 'z' ? *s - 32 : *s;
  while (at > to && (at[-1] == ' ' || (at[-1] == '!' && at - to > 1 && at[-2] == ' '))) at--;
  *at = 0;
}
static U same(Text s, const char *w) { while (*w && *s == (W)*w) { s++; w++; } return !*w; }

// ---- one letter -------------------------------------------------------------------------------------------------------
static float paragraph(Text s, float x, float y, float room, float end) {
  enum { HIGH = 24, STEP = 33 };
  W line[128];
  U n = 0;
  float used = 0, blank = text_width(u"n n", HIGH) - text_width(u"nn", HIGH);
  while (y < end) {
    U breaks = 0;
    for (; *s == ' ' || *s == '\n'; s++) breaks |= *s == '\n';
    if (n && (breaks || !*s)) { line[n] = 0; text(x, y, line, HIGH, room, NORMAL, LEFT); n = 0; y += STEP; }
    if (!*s) break;
    if (breaks) y += STEP * .4f;
    W word[48];
    U k = 0;
    while (*s && *s != ' ' && *s != '\n') {
      if (same(s, "2004-2005")) {                  // the welcome letter still names the game's first season
        W *e = put_number(put_number(word + k, season_base + V(0xe576b8)), 0);
        e[-1] = '-'; k = (U)(put_number(e, season_base + V(0xe576b8) + 1) - word); s += 9;
      } else if (k < 38) word[k++] = *s++;
      else s++;
    }
    word[k] = 0;
    float w = text_width(word, HIGH);
    if (n && (used + blank + w > room || n + k > 125)) { line[n] = 0; text(x, y, line, HIGH, room, NORMAL, LEFT); n = 0; y += STEP; }
    if (n) { line[n++] = ' '; used += blank; } else used = 0;
    for (U i = 0; i < k; i++) line[n++] = word[i];
    used += w;
  }
  return y;
}
static float cell(float z, float y, Text head, Text value, U c) {        // a value with its name above it, right aligned at z
  float a = text_width(head, 17), b = text_width(value, 26);
  text(z, y - 19, head, 17, 0, OVER, RIGHT);
  text(z, y + 11, value, 26, 0, c, RIGHT);
  return z - (a > b ? a : b) - 44;
}
static void years_left(W *s, U n) { put(put_number(s, n), n == 1 ? u" YEAR" : u" YEARS"); }
static void men(U kind, U from, float x0, float x1, float y, float end) {
  U n = MEN < 4 ? MEN : 4;
  if (!n) return;
  float step = n == 1 ? 132 : (end - y) / n < 96 ? (end - y) / n : 96, side = step - 16;
  for (U i = 0; i < n; i++, y += step) {
    U p = MAN_AT(i);
    if (!p) continue;
    U club = kind == 27 || kind == 28 ? from : kind == 18 || kind == 21 || kind == 20 ? 0 : CLUB;
    W s[64], v[24];
    Area face = {x0, y + 8, x0 + side, y + 8 + side};
    float x = x0 + side + 22, z = x1, mid = y + step / 2;
    if (i) rule(x0, x1, y);
    if (photographed(p)) photo(&face, p, club);
    else if (club) logo(club, x0 + side / 2, mid, side * .7f);
    else x = x0;
    if (kind == 1 || kind == 28) { put_number(v, weeks_out(p)); z = cell(z, mid, weeks_out(p) == 1 ? u"WEEK" : u"WEEKS", v, NOW); }
    if (kind == 18 || kind == 21) z = cell(z, mid, u"PROJECTED", (Text)V(0xaed624 + 4 * (mail_kept.round[i] & 7)), NOW);
    if (kind == 27) { years_left(v, V(p + 0x24) & 15); z = cell(z, mid, u"CONTRACT", v, NOW); }
    if (kind == 19 || kind == 20) {
      MONEY(mail_kept.wants[i], v);
      z = cell(z, mid, u"WANTS", v, NOW);
    }
    if (kind == 19 || kind == 27) { MONEY(((One)0xe6380)(p), v); z = cell(z, mid, u"SALARY", v, NOW); }
    if (kind == 25) { put_number(v, ((One)0xe6520)(p)); z = cell(z, mid, u"VOTES", v, NOW); }
    if (kind != 1 && kind != 28 && kind != 30 && kind != 18 && kind != 21) { put_number(v, shown_overall(p)); z = cell(z, mid, u"OVERALL", v, NOW); }
    text(x, mid - 17, name_of(p, s), n == 1 ? 30 : 25, z - x, NOW, LEFT);
    W *e = put(s, spot(B(p + 0x35)));
    if ((kind == 1 || kind == 28) && hurt(p)) { e = put(e, u",  "); big(e, injury_name(p), 40); }
    if (kind == 30) { e = put(e, u",  "); big(e, (Text)((One)0x361ec0)(i), 58); }
    text(x, mid + 17, s, 20, z - x, NORMAL, LEFT);
  }
}
static void clubs(U kind, float x0, float x1, float y, float end) {
  static const Text heads[] = {u"ROAD", u"HOME", u"PA", u"PF", u"PCT", u"RECORD"}, ranks[] = {u"LAST WEEK", u"RANKING", u"RECORD"};
  static const short places[] = {0, 108, 206, 286, 372, 496}, wide[] = {0, 170, 330};
  U n = CLUBS < 4 ? CLUBS : 4, own = kind == 43, cols = own ? 3 : 6;
  if (!n || !CLUB_AT(0)) return;
  Records all;
  More more[32];
  count(&all); look(more);
  text(x0, y + 12, u"TEAM", 18, 0, OVER, LEFT);
  for (U c = 0; c < cols; c++) text(x1 - (own ? wide : places)[c], y + 12, (own ? ranks : heads)[c], 18, 0, OVER, RIGHT);
  heads_line(x0, x1, y + 28);
  y += 30;
  for (U i = 0; i < n && y + 52 <= end; i++, y += 52) {
    U t = CLUB_AT(i), j = t ? index_of(t) : NONE, c = t == CLUB ? NOW : NORMAL;
    if (j == NONE) continue;
    const More *m = more + j;
    W s[6][16];
    if (i) rule(x0, x1, y);
    club_name(t, x0, y + 26, 300, c);
    if (own) {
      U place = 1, last = V(0xe41c5c + 4 * j);
      for (U k = 0; k < 32; k++) place += F(0xe41bdc + 4 * k) > F(0xe41bdc + 4 * j);
      if (last) put_number(s[0], last); else put(s[0], u"-");
      put_number(s[1], place); record(s[2], &all, j);
    } else {
      three(s[0], m->road); three(s[1], m->home); put_number(s[2], m->against); put_number(s[3], m->points);
      percent(s[4], all.n[j]); record(s[5], &all, j);
    }
    for (U k = 0; k < cols; k++) text(x1 - (own ? wide : places)[k], y + 26, s[k], 23, 0, c, RIGHT);
  }
}
static void outlook(float x0, float x1, float y) {  // the owner's letters: how he sees the season and how long the coach is signed
  W s[48];
  big(s, (Text)((One)0xc4240)(CLUB), 47);
  rule(x0, x1, y);
  text(x0, y + 34, u"SEASON OUTLOOK", 20, 0, OVER, LEFT); text(x1, y + 34, s, 26, 560, NOW, RIGHT);
  rule(x0, x1, y + 68);
  years_left(s, B(0xe42163 + 4 * index_of(CLUB)));
  text(x0, y + 102, u"YOUR CONTRACT", 20, 0, OVER, LEFT); text(x1, y + 102, s, 26, 0, NOW, RIGHT);
}
static void letter(U i, const Area *b) {
  U k = KIND_OF(i), kind = LETTER(i) >> 7 & 63, open = MODE == 1, club = kind == 27 || kind == 28 ? ((One)0xc4c50)(LETTER(i) >> 20 & 63) : CLUB;
  U key = (LETTER(i) ^ i << 24 ^ V(0xe40c94 + 12 * i) * 31 ^ MODE << 30) | 1;
  if (mail_kept.key != key) {                       // the game does this when a letter is opened; here also for the one under the cursor
    mail_kept.key = key;
    if (V(k + 0x10)) ((Pair)V(k + 0x10))(i, 0);
    CLUBS = V(0xcc1ab8); MEN = V(0xcc1a14);
    for (U q = 0; q < 4; q++) { CLUB_AT(q) = V(0xcc1abc + 4 * q); MAN_AT(q) = V(0xcc1a18 + 4 * q); mail_kept.round[q] = V(0xcc1a28 + 4 * q); }
    if (kind == 19 || kind == 20) for (U q = 0; q < MEN && q < 4; q++) mail_kept.wants[q] = ((U (FAST *)(U, U, U, U, U))0x2bd440)(MAN_AT(q), 1, 1, 1, 3) & 0xffff;
  }
  float x0 = b->x0 + 28, x1 = b->x1 - 28, y = b->y0 + 128, mid = b->y0 + 56;
  W s[96];
  glass(b->x0, b->y0, b->x1, b->y0 + 112, open || kind == 27 || kind == 28 ? wing_colour(club) : 0, 0);
  if (kind == 24 || kind == 25) shield(x0 + 44, mid, 84);
  else if (kind == 26 || kind == 43) mark(x0 + 74, mid, 34);
  else logo(club, x0 + 50, mid, 88);
  float x = x0 + (kind == 26 || kind == 43 ? 170 : 122);
  big(s, topic_of(i), 95);
  text(x, mid - 14, same(s, "ERROR") ? u"LAST GAME" : s, 32, x1 - x, NOW, LEFT);
  big(s, said(SENDER, V(k), 0), 95);
  text(x, mid + 24, s, 21, x1 - x, NORMAL, LEFT);
  glass(b->x0, b->y0 + 122, b->x1, b->y1, 0, 0);
  text(x0, y + 26, u"Coach,", 24, 0, NORMAL, LEFT);
  y = paragraph(letter_of(i), x0, y + 26 + 38, x1 - x0, b->y1 - 24) + 4;
  if (!V(k + 12) || !CLUB) return;
  if (kind >= 31 && kind <= 40) outlook(x0, x1, y);
  else if (kind == 0 || kind == 22 || kind == 23 || kind == 43 || kind == 44) clubs(kind, x0, x1, y, b->y1 - 12);
  else men(kind, club, x0, x1, y, b->y1 - 12);
}
static void link(U slot, U at, W *to) {              // "... |LINK|Team Standings|LINK| ...": the page's name on its button
  to[0] = 0;
  if (V(at + 4) == 0x3616f0) put(to, u"ROSTER & CONTRACTS");        // these two pages have a new name of their own
  else if (V(at + 4) == 0x3617f0) put(to, u"COACHING GAMEPLAN");
  else if (V(at) && V(at + 4)) {
    Text s = (Text)V(at);
    while (*s && !same(s, "|LINK|")) s++;
    if (*s) s += 6;
    U n = 0;
    for (; *s && *s != '|' && n < 30; s++) to[n++] = *s >= 'a' && *s <= 'z' ? *s - 32 : *s;
    to[n] = 0;
  }
  prompt(slot, to);
}

// ---- the page ---------------------------------------------------------------------------------------------------------
static void inbox(U *menu) {
  U n = LETTERS, fresh = 0, open = MODE == 1, at = 0;
  if (!CLUB) return;
  for (U i = 0; i < n; i++) { fresh += !(LETTER(NTH(i)) & 1); if (open && NTH(i) == OPENED) at = i; }
  if (!open) at = CURSOR < n ? CURSOR : 0;
  W fact[16], links[3][32];
  put(put_number(fact, fresh), u" NEW");
  Page p = {u"INBOX", CLUB, fresh ? fact : 0, 0, PAGE_OWN_LIST | PAGE_TICKER, NICK(CLUB)};
  Body b = page(menu, &p);
  Area list = {72, b.list.y0, 640, b.list.y1}, right = {654, b.list.y0, page_w - 72, b.list.y1};
  prompt(B_WHITE_BLACK, u""); prompt(B_X, u""); prompt(B_PAD, u"");
  prompt(B_B, u"BACK");
  if (!n) {
    Area all = {72, b.list.y0, page_w - 72, b.list.y1};
    glass(all.x0, all.y0, all.x1, all.y1, 0, 0);
    prompt(B_A, u"");
    empty(&all, u"NO MESSAGES");
    page_end();
    return;
  }
  glass(list.x0, list.y0, list.x1, list.y1, 0, 0);
  U fit = (U)((list.y1 - list.y0 - 48) / 78), first = at < fit / 2 || n <= fit ? 0 : at - fit / 2 > n - fit ? n - fit : at - fit / 2;
  float y = list.y0 + 8;
  for (U i = first; i < n && i < first + fit; i++, y += 78) {
    U m = NTH(i), read = LETTER(m) & 1;
    Row look = row(list.x0 + 6, list.x1 - 6, y, y + 78, ROW_COMING, i == at);
    W s[96];
    if (i > first && i != at && i != at + 1) rule(list.x0 + 24, list.x1 - 24, y);
    if (!read) plate(list.x0 + 22, y + 22, list.x0 + 36, y + 36, 7, ESPN_RED);
    big(s, topic_of(m), 95);
    text(list.x0 + 52, y + 29, same(s, "ERROR") ? u"LAST GAME" : s, 25, list.x1 - list.x0 - 76, i == at ? look.text : read ? NORMAL : NOW, LEFT);
    big(s, said(SENDER, V(KIND_OF(m)), 0), 95);
    text(list.x0 + 52, y + 57, s, 18, 420, look.soft, LEFT);
  }
  U below = n - first > fit ? n - first - fit : 0;
  W s[24];
  if (below || first) {
    put(put_number(s, below ? below : first), below ? u" MORE" : u" ABOVE");
    text(list.x1 - 48, list.y1 - 22, s, 18, 0, OVER, RIGHT);
    arrow(list.x1 - 34, list.y1 - 22, 0, below ? 1 : -1, OVER);
  }
  letter(open ? OPENED : NTH(at), &right);
  if (open) {
    U k = KIND_OF(OPENED) + 0x14;
    link(B_A, k, links[0]); link(B_Y, k + 8, links[1]); link(B_RT, k + 16, links[2]);
  } else prompt(B_A, u"READ");
  page_end();
}
U FAST inbox_page(U *menu, U msg) {
  if (msg == 1 || msg == 3) mail_kept.key = 0;
  if (msg == 7) { ((Pair)0x14d310)((U)menu, msg); inbox(menu); return 1; }
  if (msg == 8) return 1;
  return ((Pair)0xf3da0)((U)menu, msg);
}
