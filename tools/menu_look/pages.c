// The large class: every menu, options page and table that has no art of its own. One function per kind of page stands in
// for the game's draw step; the game keeps cursor, input, texts and values. Pages with their own scene go on to the old
// drawing until somebody has redrawn them.
#include "menu.h"
#include "row_words.h"
#include "week.h"

typedef struct { U descriptor, focus; } Frame;
typedef struct { Frame frames[32]; U depth, dt, changed, *state; } Menu;
typedef struct { U unused, source, hidden, disabled, data[6]; Text text; } Item;

// While a cell draws itself, all printing of the game comes to cell_print (hooks.s: print_1, print_2). That way every
// about = the club whose name stands on the lit row, middle[] = where the columns of the last table stand.
// kind of cell keeps its own words and values, and only letters, place and colour are ours.
typedef struct { U on, lit; float x, y, k, x0, x1, y0, h, line; U colour, soft; } Cell;
// What an old page's own drawing code prints, kept with its place, so that the new page can show it. Part of it prints
// after our page (pass 8), so a picture shows what the one before has kept; 1/60 s late, and nothing is lost.
enum { OFF, CELL, KEEP, TAKE };      // TAKE: an old page's words for history.c
typedef struct { float x, y; U align; W s[30]; } Word;
#define WORDS 28
typedef struct { U words, man, team; Word word[WORDS]; } Kept;     // man: the player of the old strip with the three chips
typedef struct { Cell cell; W title[48]; U menu, first, chosen, page, now, strip, about, columns, rated; float middle[24]; Kept kept[2]; } Pages;     // menu: a list of entries, chosen: the row the cursor is on
Pages pages_state;
U covered, hidden;
#define cell pages_state.cell
#define SHOWN (pages_state.kept[pages_state.now ^ 1])     // of the picture before; [now] is being filled

// Trading Block. V(BLOCK_WORKS): 1 = A works on the things on the block, 0 = on the offers above them. The word of the page's own
// drawing pass (0x3491A0, three small portraits) holds the box of the player tables' program when that is on the disc.
#define ON_BLOCK 0x55a544
#define BLOCK_BOX 0x55a404
#define BLOCK_WORKS 0xcb8c58
#define BLOCK_TEAM ((U (FAST *)(U))0x2b8140)(*(volatile unsigned char *)0xcb8c60)      // the team shown
static U own_block(void) { return pages_state.page == ON_BLOCK && V(BLOCK_BOX) != 0x3491a0; }
#define TEAM_STATS 0x54cc3c
#define PLAYER_STATS 0x54a3e4
#define UNIT_X (640.f / page_w)
#define UNIT_Y (448.f / 960)
extern float column_width(U table, U column);      // 0x170AB0, table in ESI
extern void  table_layout(U table);                // 0x172120, table in ESI

static U club_called(Text s) {
  U league = V(0xb72918), at = league ? V(league + 0x1c) : 0;
  for (U i = 0; at && i < 32 && i < V(league + 0x18); i++, at += 500) {
    Text a = (Text)V(at + 0x104), b = s;
    while (a && *a && *a == *b) a++, b++;
    if (a && !*a && !*b) return at;
  }
  return 0;
}
extern void history_word(const float *style, Text s) __attribute__((weak));
void taking(U on) { cell.on = on ? TAKE : OFF; }
void FAST cell_print(const float *style, Text s) {
  if (cell.on == TAKE) { if (history_word) history_word(style, s); return; }
  U align = ((const U *)style)[25];
  if (cell.on == KEEP) {
    Kept *k = &pages_state.kept[pages_state.now];
    if (!s || !*s || k->words >= WORDS) return;
    Word *w = &k->word[k->words++];
    int i = 0;
    for (; s[i] && i < 29; i++) w->s[i] = s[i];
    w->s[i] = 0; w->x = style[4]; w->y = style[5]; w->align = align;
    return;
  }
  if (cell.lit && s && *s) { cell.lit = 0; pages_state.about = club_called(s); }
  if (s && s[0] == '|' && s[1] == 'C' && s[2] == 'O' && s[3] == 'M' && s[4] == 'B') {      // a rookie's stock: the game's three small pictures (green, red, yellow)
    float x = align == MIDDLE ? cell.x0 + (style[4] - cell.x) * cell.k : cell.x0 + 14, m = cell.y0 + cell.h / 2;
    U on = cell.colour == INK;
    if (s[5] == 'Y') fill(x - 10, m - 2, x + 10, m + 2, on ? 0xff555a62 : OVER, on ? 0xff555a62 : OVER);
    else if (s[5] == 'G') arrow(x, m, 0, -1, on ? 0xff13803a : 0xff30c050);
    else arrow(x, m, 0, 1, on ? ESPN_RED : 0xffff5a4d);
    return;
  }
  if (s && s[0] == 'F' && s[1] == '/' && s[2] == 'H' && !s[3]) s = u"FB";
  float x = cell.x0 + (style[4] - cell.x) * cell.k, y = cell.y0 + cell.h / 2, room = cell.x1 - cell.x0;
  if (cell.line > 30) {                                  // more than one line in a row; a single line stays on the row's middle
    float off = style[5] - cell.y + 9 - cell.line / 2;
    if (off > 6 || off < -6) y += off * cell.h / cell.line;
  }
  if (align == RIGHT) room = x - cell.x0; else if (align != MIDDLE) { align = LEFT; room = cell.x1 - x; }
  cell.on = OFF;                  // text() prints through the same function of the game: without this it calls itself for ever
  text(x, y, s, 24, room > 20 ? room : 20, cell.colour, align);
  cell.on = CELL;
}

static U same(Text a, Text b) { while (*a && *a == *b) a++, b++; return *a == *b; }
static U shared_scene(U descriptor) {
  Text s = (Text)V(descriptor + 0x18);
  return !s || same(s, u"spreadsheet") || same(s, u"options") || same(s, u"navigation") || same(s, u"navigation_sub") ||
         (descriptor == 0x589558 && !V(descriptor + 4) && same(s, u"null"));      // one Schedule: no scene and no old parts, so nothing to miss (Draft Board and Suggested Picks: tools/mynfl_pages)
}
// The franchise is called MyNFL everywhere (12/24).
Text named(Text s) {
  static const char old[] = "franchise";
  W *o = pages_state.title;
  int n = 0;
  if (!s) return u"";
  if (same(s, u"ProBowl Votes")) return u"PRO BOWL VOTES";
  if (same(s, u"Load Save")) return u"LOAD / SAVE";              // as the row that opens it says
  if (same(s, u"Save HistoricTeam")) return u"SAVE HISTORIC TEAM";
  while (*s && n < 46) {
    int i = 0;
    while (old[i] && (s[i] | 32) == old[i]) i++;
    if (!old[i]) { const char *m = "MyNFL"; while (*m && n < 46) o[n++] = *m++; s += i; }
    else o[n++] = *s++;
  }
  o[n] = 0;
  return o;
}

// The game's page step (0xF3970) hands B and START on only when the page's flags say so; without them they do nothing.
static U takes(const Menu *m, U flag) { return V(m->frames[m->depth].descriptor + 0x28) & flag; }
// With the flag B goes one page back (0x6E400), from every page but the bottom one (depth 0). The main menu has no such flag. It stands at 1
// after the boot, at 0 after a league or MyCareer was left: FEATURES was at 1 then and lost its BACK.
static void back(const Menu *m) { if (m->depth && takes(m, 0x10)) prompt(B_B, u"BACK"); }
// The words the bar needs when the page itself names none.
static void usual_buttons(const Menu *m, U slot, Text s) {
  if (!((Text)m->state[0x5ac / 4 + slot])) prompt(slot, s);
  back(m);
}
#define MENU_EDGE (page_w * .5f)
// What the page itself does on a button: its first action's kind and function, 0 = nothing.
static U on_button(U d, U event, U *what) {
  for (const U *l = (const U *)V(d + 4); l && l[0]; l += 2) if (l[0] == event) { const U *a = (const U *)l[1]; *what = a[0] == 1 ? a[1] : a[0] ? 1 : 0; return a[0]; }
  *what = 0;
  return 0;
}
static void unless_named(const Menu *m, U slot, Text s) { if (!((Text)m->state[0x5ac / 4 + slot])) prompt(slot, s); }
extern U FAST acts_a(const Menu *), FAST acts_y(const Menu *);          // hooks.s
#define MATCHUP 0x4faa90               // Defensive Matchup: two men in one strip
static U device(Text s) { if (s) for (U i = 0; i < 40 && s[i]; i++) if (s[i] == '[') return 1; return 0; }      // "Xbox Hard Disk [50000+ blocks]"
static U formation(U d) { return d == 0x5160b8 || d == 0x516258; }      // Substitution, Select Replacement Player
// The eleven pages with a play beside the list (play_panel.c): three of the offense's audibles, three of the defense's, three of
// the no huddle offense, Edit Playbook, Add Plays. play_pages = 0 (hooks.s) gives all of them, and only them, back to the game.
extern const U play_pages;
static U play_list(U d) {
  static const U page[] = {0x517bc8, 0x518350, 0x5184f0, 0x517d68, 0x518690, 0x518830, 0x517f08, 0x5189d0, 0x518b70, 0x5193b0, 0x5195f0};
  for (U i = 0; i < sizeof page / sizeof *page; i++) if (page[i] == d) return 1;
  return 0;
}
U play_page(U d) { return play_pages && play_list(d) && page_w > 1500; }
// The lists of saves: every column has one action for A and for Y (+0x20, +0x38 of a column, 0x170C70 finds the lit one). Y chooses the
// save there, it sorts nothing, so SORT would be wrong.
U y_is_a(U t) {
  U c = V(t) < V(t + 0xa0) ? V(t + 0xc0) : 0, at = V(V(t + 0x3c) + V(t + 0xbc) * 4);
  if (V(t + 0xbc) >= V(t + 0xa4) || c >= V(t + 0xa0) || !at) return 0;
  U column = V(at + c * 0x2c);
  return column && V(column + 0x20) && V(column + 0x20) == V(column + 0x38);
}
static void table_buttons(const Menu *m, U t) {
  U d = m->frames[m->depth].descriptor, a, start, card, sheets = 0, owners = V(t + 0xb0);
  Text two = (Text)V(t + 0xf0), one = (Text)V(t + 0xf8);
  on_button(d, 0xc, &a); on_button(d, 0xb, &start); on_button(d, 0x12, &card);
  U idle = d == TEAM_STATS || d == PLAYER_STATS;      // a game's own statistics: the page lists A and the right click, but its step never calls them (seen in a game)
  // Defensive Matchup, defender column: A takes the next defender (0x120120), Y the one before (0x120170). In DOUBLE both switch the box.
  U defender = d == MATCHUP && V(t + 0xc0) == 2;
  if (V(t + 0xa4) && !idle && acts_a(m)) unless_named(m, B_A, defender ? u"NEXT PLAYER" : u"SELECT");
  if (start && start != a && takes(m, 0x40)) unless_named(m, B_START, start == 0x2c8650 ? u"PAUSE" : d == 0x5195f0 ? u"STORE PLAYS" : u"CONTINUE");
  if (V(t + 0xa4) && formation(d)) unless_named(m, B_A, d == 0x5160b8 ? u"REPLACE" : u"SELECT");       // the page's own step takes A (0x26B6A0)
  if (V(t + 0xa4) && !idle && (card == 0x320ec0 || card == 0x320e50 || card == 0x320f30 || card == 0x26b310)) unless_named(m, B_RIGHT_CLICK, u"PLAYER CARD");
  if (V(t + 0xa4) && acts_y(m) && !y_is_a(t) && (d != MATCHUP || defender)) unless_named(m, B_Y, defender ? u"PREVIOUS PLAYER" : d == 0x5193b0 ? u"REMOVE" : u"SORT");      // Edit Playbook: its own action asks and takes the row out (0x162FC0)
  if (V(t + 0x58)) for (const U *s = (const U *)(V(t + 0x58) + 0xf4); *s; s++) sheets++;      // Cheats: an options page without a sheet
  // With the word at +0x64C set the same step swaps the pairs: white and black turn the sheets, the triggers the owners.
  U turn = m->state[0x64c / 4] ? B_WHITE_BLACK : B_TRIGGERS, other = turn == B_TRIGGERS ? B_WHITE_BLACK : B_TRIGGERS;
  if (sheets > 1) unless_named(m, turn, sheets > 15 ? u"POSITION" : two && (U)*two - '0' < 10u ? u"QUARTER" : two && *two == 'R' && two[1] == 'o' ? u"ROUND" : sheets > 5 ? u"CATEGORY" : u"LIST");
  U beside = V(t - 0x65c + 0xa80);                // pages side by side (count at +4): white and black go to the next one (0xF2840)
  if (beside && V(beside + 4) > 1) unless_named(m, other, u"CHANGE PAGE");
  else if (d == 0x5160b8) unless_named(m, other, V(0xc3a244) ? u"PACKAGE" : u"FORMATION");
  else if (owners > 1 && (!own_block() || V(BLOCK_WORKS))) unless_named(m, other, one && one[0] && one[1] == 'F' && one[2] == 'C' ? u"CONFERENCE" : device(one) || device(two) ? u"DEVICE" : u"TEAM");
  if (d == 0x5193b0) prompt(B_B, u"BACK");             // it leaves (with the question about saving), its flags don't say so
  else back(m);
}
// Eight rows or fewer grow until they fill the list down to the foot; a very short list stops at 150 a row.
static float tall(U n, float room, float usual, float tight) {
  float step = room / (float)n;
  return n > 8 ? step < usual ? tight : usual : step > 150 ? 150 : step;
}
static float letters(float step) { return step > 100 ? 38 : step > 80 ? 34 : step > 64 ? 30 : step > 50 ? 28 : 24; }
static void rows(const Body *b, Menu *m) {
  U *st = m->state, focus = m->frames[m->depth].focus, n = 0, at = 0;
  const Item *item = (const Item *)(st + 4), *shown[64];
  for (U i = 0; i < st[2] && n < 64; i++) if (!item[i].hidden) { if (i == focus) at = n; shown[n++] = item + i; }
  if (!n) { empty(&b->list, u"NOTHING TO CHOOSE HERE"); return; }
  float x1 = b->list.x1, y = b->list.y0 + 12, step = tall(n, b->list.y1 - 12 - y, 60, 48), h = letters(step);
  U fit = (U)((b->list.y1 - y) / step), first = n <= fit || at <= fit / 2 ? 0 : at - fit / 2;
  if (n > fit && first > n - fit) first = n - fit;
  for (U i = first; i < n && i < first + fit; i++, y += step) {
    Row look = row(72, x1, y, y + step, shown[i]->disabled ? ROW_DONE : ROW_COMING, i == at);
    text(104, y + step / 2, shown[i]->text, h, x1 - 130, shown[i]->disabled && i == at ? look.soft : look.text, LEFT);
  }
  more_rows(b, first, n - first > fit ? n - first - fit : 0);
}

// The cells that are a picture and no word (the game draws them with its own small art, which our page covers).
#define CHECK_BOX 0x16f8a0             // +0xC: 0 empty, 1 checked, 2 locked
#define CLUB_CELL 0x341ff0             // Power Rankings: the small helmet of the club in the table's own list at +0x40
#define PLAYOFF_CLUB 0x368740          // Playoff Picture: the same, 0 = nobody yet
#define MOVE_CLUB 0x369460             // Transactions: the club of the move, or the page's own club (+0x68)
#define VIP_CELL 0x31fd00              // the VIP beside a team in a new MyNFL: two arrows while there is another one to take
extern void strip(U *);
static void line_to(float x0, float x1, float y0, float y1, float thick, U c) {      // a stroke from x0,y0 to x1,y1, as deep as a surface
  static const float surface_at[] = {30, 14, 6, 3};        // as core.c has it: a page with a strip of its own stands one level nearer
  U mat[40], level = in_front(0);
  in_front(level);
  float z = surface_at[level & 3], at[4][4] = {{x0, y0 - thick, z, 1}, {x0, y0 + thick, z, 1}, {x1, y1 - thick, z, 1}, {x1, y1 + thick, z, 1}};
  strip(mat);
  for (U i = 0; i < 4; i++) {
    at[i][0] *= UNIT_X; at[i][1] *= UNIT_Y;
    ((void (FAST *)(U))0x2cbe0)(c);
    ((void (FAST *)(float *))0x2ca70)(at[i]);
  }
  ((void (*)(void))0x2ca00)();
}
static void check_box(float x, float m, U kind, U on) {      // x = its left edge, 28 wide
  if (kind > 2) return;
  plate(x, m - 14, x + 28, m + 14, 4, on ? 0xff50555c : 0xff8b929a);
  plate(x + 2, m - 12, x + 26, m + 12, 3, 0xff17191c);
  if (kind == 1) { line_to(x + 6, x + 12, m, m + 6, 3, NOW); line_to(x + 12, x + 23, m + 6, m - 7, 3, NOW); }
  if (kind == 2) { plate(x + 9, m - 8, x + 19, m + 2, 4, 0xff8b929a); plate(x + 11, m - 6, x + 17, m + 2, 3, 0xff17191c); plate(x + 7, m - 1, x + 21, m + 8, 2, 0xff8b929a); }
}
static U move_club(U t, U row) {               // as 0x369460 finds it: 0x368BE0 (EAX = kind, EDX = row, club on the stack) gives the move, its club at +8
  U own = V(t + 0x68), move = V(t + 0x64);
  __asm__ volatile("push %2; call *%3" : "+a"(move), "+d"(row) : "r"(own), "r"(0x368be0) : "ecx", "cc", "memory");
  return own ? own : move ? V(move + 8) : 0;
}
static U other_vip(U row) { U yes; __asm__ volatile("call *%1" : "=a"(yes) : "r"(0x31fb00), "S"(row) : "ecx", "edx", "cc", "memory"); return yes; }

// One line of a longer text, cut between two words; gives what is left. Every word is measured once (text_width reads 63 letters).
static Text line(Text s, W *out, int most, float h, float room) {
  int n = 0, cut = 0;
  float wide = 0;
  for (;; n++) {
    W c = s[n];
    int end = !c || c == '\n' || c == '\r' || n == most;
    out[n] = 0;
    if (end || c == ' ') {
      wide += text_width(out + cut, h);
      if (cut && ((n == most && c) || wide > room)) { n = cut; break; }
      if (end) break;
      cut = n;
    }
    out[n] = c;
  }
  out[n] = 0;
  s += n;
  if (*s == '\r') s++;
  if (*s == '\n') s++;
  while (*s == ' ') s++;
  return s;
}
// Transactions: a move is one sentence, a trade of six players and six picks has some 450 letters. Every row is as tall as its own
// sentence (the game makes all as tall as the longest), its text comes from the page's own function 0x3690D0. No colour = only counted.
#define MOVE_LINE 32
static U move_text(U t, U row, float x, float y, float room, U colour) {
  W s[128];
  U lines = 0, kind = V(t + 0x64), own = V(t + 0x68);
  Text at = ((Text (FAST *)(U, U, U))0x3690d0)(kind, own, row);
  for (; *at && lines < 12; lines++) {
    at = line(at, s, 120, 24, room);
    if (colour) text(x, y + lines * MOVE_LINE, s, 24, room, colour, LEFT);
  }
  return lines;
}
static float move_height(U t, U row, float room) { return 16 + MOVE_LINE * move_text(t, row, 0, 0, room, 0); }

static void grid(const Body *b, const Area *a, U t, U *menu) {
  table_layout(t);
  U numbers = menu[2 * menu[64]] == TEAM_STATS;            // the two clubs' numbers white, what they are grey
  U n = V(t + 0xa4), all = V(t + 0xa0), fixed = V(t), cursor = V(t + 0xbc), active = V(t + 0x50) && V(t + 0x80);
  U from = V(t + 0xc4), column[24], columns = 0;
  float wide = a->x1 - a->x0, width[24], sum = 0;
  if (from < fixed) from = fixed;
  for (U i = 0; i < all && columns < 24; i++) {
    U c = i < fixed ? i : i - fixed + from;
    if (c >= all) break;
    float w = column_width(t, c);
    if (columns && (sum + w) * 2.1f > wide && columns >= V(t + 0x2c)) break;
    column[columns] = c; width[columns++] = w; sum += w;
  }
  if (!columns) { empty(a, u"NOTHING HERE YET"); return; }
  float k = wide / sum;
  if (k > 3.6f) k = 3.6f;
  float right = a->x1, y = a->y0 + 14, pad = *(int *)(t + 0xcc) * .5f, line = 0;
  U heads = V(t + 0x74) && V(t + 0x48);
  pages_state.columns = columns; pages_state.rated = 0;
  for (U i = 0; i < columns; i++) pages_state.middle[i] = (i ? pages_state.middle[i - 1] + (width[i - 1] + width[i]) * k / 2 : a->x0 + width[0] * k / 2);
  if (heads) {
    float x = a->x0;
    U before = LEFT, named = 0;                            // words right behind right-aligned numbers get some air
    for (U i = 0; i < columns; i++) {
      U def = n ? V(V(V(t + 0x3c)) + column[i] * 0x2c) : 0, align = def ? V(def + 4) : LEFT;
      float x0 = x + pad * k + (align == LEFT && before == RIGHT ? 14 : 0), x1 = x + (width[i] - pad) * k;
      before = align;
      U on = V(t + 0x70) && V(t + 0xc0) == column[i];
      Text head = ((Text *)V(t + 0x48))[column[i]];
      if (head && *head) named = 1;
      if (head && same(head, u"RTG")) pages_state.rated = 1;
      text(align == RIGHT ? x1 : align == MIDDLE ? (x0 + x1) / 2 : x0, a->y0 + 30, head, 20, x1 - x0,
           on ? NOW : OVER, align == RIGHT || align == MIDDLE ? align : LEFT);
      x += width[i] * k;
    }
    if (named) heads_line(a->x0 - 24, right + 8, a->y0 + 48);      // the combine's lower tables have headings without a word
    y = a->y0 + 54;
    if (V(t + 0x70) && V(t + 0x4c)) hint(b, ((Text *)V(t + 0x4c))[V(t + 0xc0)]);      // the spelled out heading
  }
  if (!n) { Area under = {a->x0, y, a->x1, a->y1}; empty(&under, u"NOTHING HERE YET"); return; }     // its headings stay, as on the old page
  for (U i = 0; i < n && i < 32; i++) { float h = ((float (FAST *)(U, U))0x16f330)(t, i); if (h > line) line = h; }
  float step = line > 30 ? line * 2.143f : 48;
  U fit = (U)((a->y1 - y) / step);
  if (!fit) fit = 1;
  U first = n <= fit || cursor <= fit / 2 ? 0 : cursor - fit / 2;
  if (n > fit && first > n - fit) first = n - fit;
  U moves = V(V(V(t + 0x3c)) + 0x20) == MOVE_CLUB && columns > 1;
  float words = a->x0 + width[0] * k + pad * k, room = right - 20 - words;
  if (moves) {                                             // rows of their own heights: the lit one, half a list above it, then what fits
    float free = a->y1 - y, half = free / 2, h;
    U last = cursor < n ? cursor : 0;
    for (first = last++, free -= move_height(t, first, room); first && free > half && (h = move_height(t, first - 1, room)) <= free; first--) free -= h;
    for (; last < n && (h = move_height(t, last, room)) <= free; last++) free -= h;
    for (; first && (h = move_height(t, first - 1, room)) <= free; first--) free -= h;
    fit = last - first;
  }
  for (U r = first; r < n && r < first + fit; r++, y += step) {
    if (moves) step = move_height(t, r, room);
    U on = active && r == cursor && !(own_block() && V(BLOCK_WORKS));
    float x = a->x0;
    Row look = row(a->x0 - 24, right + 8, y, y + step, ROW_COMING, on);
    U before = LEFT;
    cell.lit = on;
    for (U i = 0; i < columns; i++) {
      U c = V(V(t + 0x3c) + 4 * r) + column[i] * 0x2c;
      U draw = V(c + 0x20);
      U align = V(c) && V(V(c) + 4) == RIGHT ? RIGHT : V(c) && V(V(c) + 4) == MIDDLE ? MIDDLE : LEFT;
      float x0 = x + pad * k + (align == LEFT && before == RIGHT ? 14 : 0);
      before = align;
      cell.x = x0 * UNIT_X; cell.y = y * UNIT_Y; cell.k = k; cell.x0 = x0; cell.x1 = x + (width[i] - pad) * k;
      cell.y0 = y; cell.h = step; cell.line = line; cell.colour = numbers && i != 1 && !on ? NOW : look.text;
      V(t + 0xb8) = column[i]; V(t + 0xb4) = r;
      if (draw == CHECK_BOX) check_box(align == MIDDLE ? (cell.x0 + cell.x1) / 2 - 14 : align == RIGHT ? cell.x1 - 28 : x0, y + step / 2, V(c + 0xc), on);
      else if (draw == MOVE_CLUB || ((draw == CLUB_CELL || draw == PLAYOFF_CLUB) && V(t + 0x40))) {
        float mid = (cell.x0 + cell.x1) / 2, half = (draw == MOVE_CLUB ? 48 : step) * .4f, m = y + step / 2;
        U who = draw == MOVE_CLUB ? move_club(t, r) : V(V(t + 0x40) + 4 * r);
        if (on && who) plate(mid - 26, m - half, mid + 26, m + half, 4, 0xff111316);
        if (who) logo(who, mid, m, 2 * half);
      }
      else if (moves) move_text(t, r, words, y + 8 + MOVE_LINE / 2, room, look.text);
      else if (V(c) && draw) {
        if (draw == VIP_CELL && on && other_vip(r)) { arrow(x0 - 20, y + step / 2 - 9, 0, -1, INK); arrow(x0 - 20, y + step / 2 + 9, 0, 1, INK); }
        cell.on = CELL;
        ((void (FAST *)(U, U, float, float, float, U, U, U, U))draw)(t, c, cell.x, cell.y, step * UNIT_Y, V(t + 0x50), on, r, column[i]);
        cell.on = OFF;
      }
      x += width[i] * k;
    }
  }
  more_rows(b, first, n - first > fit ? n - first - fit : 0);
  U moving = columns - (fixed < columns ? fixed : columns), rest = all - fixed;
  if (moving && moving < rest && n <= fit)
    more_columns(b, column[columns - 1] == all - 1 ? (rest + moving - 1) / moving - 1 : (from - fixed) / moving, (rest + moving - 1) / moving);
}

// Does the page's own list of actions (definition + 4) hold drawing passes (9, 7, 8)? Then it has old parts of its own: 84 of
// the 213 pages. They still run, for whatever else they do; their words come to us and our page lies in front of the rest.
// Substitution and Select Replacement Player: the picture of the formation above the table says who stands where. Ours (eleven.c);
// the game's own (0x26B5C0, message 8) lies behind our page and is off (nfl2k5_menu_look.py, "eleven").
#define UNDER_FORMATION 512
extern void eleven(const Area *, U chosen, U slot);
static U extras(U d) {
  if (formation(d)) return 0;
  for (const U *l = (const U *)V(d + 4); l && l[0]; l += 2) if (l[0] - 7 < 3) return 1;
  return 0;
}
static U ours(Menu *m);
void FAST watch(Menu *m) {                 // before the first pass of a page (hooks.s)
  U d = m->frames[m->depth].descriptor;
  hidden = d && covered == d;              // no page open: nothing to look at
  covered = 0;                             // page() says so again if it still draws there
  Kept *k = &pages_state.kept[pages_state.now ^= 1];
  k->words = k->man = 0;
  if (pages_state.page != d) SHOWN.words = SHOWN.man = 0, look_again();   // another page's words
  pages_state.page = d;
  pages_state.about = 0;
  // Only where a page of ours stands in their place: one of the three engines draws it, or we did in the last picture. A page
  // the game draws by itself (0xF3DA0: call screen, Coach Matchup) has no scene either and would lose its words (mnall1, 12/24).
  U by = d ? V(d + 8) : 0;
  cell.on = (hidden || by == 0xf3e90 || by == 0xf3fc0 || by == 0xf40f0) && extras(d) && ours(m) ? KEEP : OFF;
}
// The old strip's three chips (logo, number, position) at the edge of a table: his box says all of it (hooks.s: chips).
void FAST keep_man(U player, U team) { Kept *k = &pages_state.kept[pages_state.now]; k->man = player; k->team = team; }
// The kept words as one lit box: their own order and columns, our letters.
#define LINE 34
static U lines_of(void) {
  Word *w = SHOWN.word;
  U n = SHOWN.words, lines = 0;
  for (U i = 1; i < n; i++) for (U j = i; j && (w[j].y < w[j - 1].y - 5 || (w[j].y < w[j - 1].y + 5 && w[j].x < w[j - 1].x)); j--) {
    Word t = w[j]; w[j] = w[j - 1]; w[j - 1] = t;
  }
  for (U i = 0; i < n; i++) lines += !i || w[i].y > w[i - 1].y + 5;
  return lines;
}
// Three rows and more of several words each belong under the columns of the table above them (training: before, now, change).
static U under_columns(void) { U n = SHOWN.words, lines = lines_of(); return lines > 2 && n >= lines * 4 && pages_state.columns > n / lines - 1 ? lines : 0; }
static float strip_height(void) {                        // of everything the old parts say, 0 = nothing
  U rows = under_columns(), lines = lines_of();
  return own_block() ? 158 : rows ? 28 + rows * LINE + (SHOWN.man ? 48 : 0) : SHOWN.man ? 178 : lines ? 24 + (lines < 3 ? 3 : lines) * LINE : 0;
}
static float pair(float x, float y, Text name, Text value) {      // returns where the next one starts
  if (name) x += text(x, y, name, 19, 0, OVER, LEFT) + 12;
  return x + text(x, y, value, 21, 0, NORMAL, LEFT) + 40;
}
static Text health(U p) {               // health as the old strip has it (0x68CA0); college: 0x6E11D
  return ((U (FAST *)(void))0x64bf0)() == 1 && !(V(p + 0x20) & 0x40000000) ? u"UNKNOWN" : ((Text (FAST *)(U))0x13e4c0)(p);
}
extern W *feet(W *, U);                                    // player_box.c
static void facts(const Area *a) {
  U team;
  if (own_block()) {
    ((void (FAST *)(const Area *))V(BLOCK_BOX))(a);
    if (V(BLOCK_WORKS)) {                               // A: a thing on the block, or an empty slot of the person's own team (0x349520)
      prompt(B_PAD, V(0xcb8c50) > 1 ? u"CHOOSE" : u"");
      prompt(B_A, *(volatile unsigned char *)0xcb8c61 || BLOCK_TEAM == ((U (*)(void))0x13ec80)() ? u"SELECT" : u"");
    }
    return;
  }
  Word *w = SHOWN.word;
  U n = SHOWN.words, rows = under_columns();
  if (rows) {
    float y = a->y0 + 14 + LINE / 2, x0 = pages_state.middle[0];
    U k = 0, p = SHOWN.man;
    glass(a->x0, a->y0, a->x1, a->y1, 0, 0);
    if (p) {                                     // whose numbers they are, in one line
      float x = a->x0 + 24, at = y + 2;
      W b[40];
      for (int i = 0; i < 2; i++) x += text(x, at, (Text)V(p + 0x10 + 4 * i), 24, 0, NOW, LEFT) + (i ? 34 : 10);
      x = pair(x, at, 0, ((Text (FAST *)(U))0xe5fc0)(p));
      if (V(p + 0x20) >> 3 & 127) { put_number(b, V(p + 0x20) >> 3 & 127); x = pair(x, at, u"NO.", b); }
      feet(b, p); x = pair(x, at, 0, b);
      put(put_number(b, *(volatile unsigned char *)(p + 0x2a) + 150), u" LB"); x = pair(x, at, 0, b);
      U year = V(p + 0x24) >> 8 & 31;
      if (year) { put_number(put(b, u"YEAR "), year); x = pair(x, at, 0, year == 1 ? u"ROOKIE" : b); }
      x = pair(x, at, u"HEALTH", health(p));
      if (V(p) && V(V(p))) pair(x, at, u"COLLEGE", (Text)V(V(p)));
      rule(a->x0 + 24, a->x1 - 24, y + 27);
      y += 48;
    }
    for (U i = 0; i < n; i++) {
      U first = !i || w[i].y > w[i - 1].y + 5, last = y > a->y1 - LINE - 14;
      if (first) { if (i) y += LINE; k = 0; last = y > a->y1 - LINE - 14; }
      if (first) text(a->x0 + 24, y, w[i].s, 21, x0 * 2, last ? NOW : OVER, LEFT);
      else text(pages_state.middle[k], y, w[i].s, 23, 0, last ? NOW : NORMAL, MIDDLE);
      if (++k >= pages_state.columns) k = pages_state.columns - 1;
    }
    return;
  }
  if (SHOWN.man) {      // number, position, height, weight and years stand in his box already; the rest in two lines under his name
    Area in;
    // a table with RTG shows the rating of today, with his injury: the box shows the same number, not the healthy man's
    Person who = {SHOWN.man, SHOWN.team, 0, 0, shown_overall(SHOWN.man), u"OVERALL", 0};
    if (pages_state.rated && overall_now(SHOWN.man) != who.big) { who.big = overall_now(SHOWN.man); who.big_word = u"RATING TODAY"; }
    person_box(a, &who, &in);
    float x = in.x0, y = in.y0 + 16;
    U p = SHOWN.man, school = V(p) ? V(V(p)) : 0;
    x = pair(x, y, u"HEALTH", health(p));
    if (school) x = pair(x, y, u"COLLEGE", (Text)school);
    for (U i = 0; i < n; i++) {
      Text t = w[i].s, v = i + 1 < n ? w[i + 1].s : 0;
      if (same(t, u"SALARY")) t = u"TEAM SALARY";              // the club's, beside its cap room; not his own
      U two = v && w[i + 1].y < w[i].y + 5 && w[i + 1].y > w[i].y - 5 && w[i + 1].x - w[i].x < 140;
      float wide = two ? text_width(t, 19) + 12 + text_width(v, 21) : text_width(t, 21);
      if (x + wide > in.x1) { x = in.x0; y += 32; }
      x = pair(x, y, two ? t : 0, two ? v : t);
      i += two;
    }
    return;
  }
  float l = 1e6, r = -1e6, y = a->y0 + 12 + LINE / 2, x0;
  team = pages_state.about;                      // a mark only for the club on the lit row; what else the words are about nobody knows
  x0 = a->x0 + (team ? 170 : 34);
  U light = team ? team : club();                // unknown: the color of the page's own club, as beside its lists
  glass(a->x0, a->y0, a->x1, a->y1, light ? wing_colour(light) : 0xff2f7bf0, 0);
  if (team) logo(team, a->x0 + 90, (a->y0 + a->y1) / 2, a->y1 - a->y0 > 130 ? 104 : a->y1 - a->y0 - 26);
  for (U i = 0; i < n; i++) { if (w[i].x < l) l = w[i].x; if (w[i].x > r) r = w[i].x; }
  float k = r > l + 40 ? (a->x1 - x0 - 260) / (r - l) : 1;
  if (k > 3) k = 3;
  U pair_of = pages_state.page == MATCHUP, side = 0;
  if (pair_of) y -= LINE / 2;                    // the first line is empty then
  for (U i = 0; i < n; i++) {
    U first = !i || w[i].y > w[i - 1].y + 5, last = i + 1 == n || w[i + 1].y > w[i].y + 5;
    if (i && first) y += LINE;
    if (pair_of && w[i].x < 44) {                // number and position of each man come without a place, all at 0: side by side over his name (88 and 520, 0x6DB9C)
      U number = *w[i].s - '0' < 10u;
      text(x0 + ((side ? 520 : 88) - l) * k + (number ? -5 : 5), y + 4 * LINE, w[i].s, 22, 0, NOW, number ? RIGHT : LEFT);
      side += !number;
      continue;
    }
    text(x0 + (w[i].x - l) * k, y, w[i].s, 22, last ? 0 : (w[i + 1].x - w[i].x) * k - 16, first && !last ? OVER : NOW, w[i].align == RIGHT ? RIGHT : w[i].align == MIDDLE ? MIDDLE : LEFT);
  }
}

// The scores run below every page of MyNFL, not only below the desk; never in a game and never at the main menu.
static U scores_run(void) { return ticker_draw && V(0xe576a0) == 2 && !V(0xa83a10) && !((U (*)(void))0x64be0)() ? PAGE_TICKER : 0; }
static float lowest(void) { return scores_run() ? 836 : 880; }     // where the last box of a page ends; the foot bar starts higher above the ticker
static Body begin(Menu *m, float edge, float rows, Text sub, Text fact) {     // rows = height of all rows, 0 = not known
  U d = m->frames[m->depth].descriptor, own = own_block() ? BLOCK_TEAM : club();
  float strip_h = strip_height();
  cell.on = OFF;
  U scores = scores_run();
  if (rows == 770 && scores) rows = 726;
  U strip = !rows || 110 + rows > lowest();                // a short list ends behind its last row
  Page p = {named((Text)V(d)), own, fact, 0, (strip ? PAGE_STRIP : 0) | scores, sub, edge, strip ? 0 : 110 + rows};
  if (own_page) own_page((U *)m, d, &p);
  if (p.flags & PAGE_SIDE) p.edge = 0;
  if (extras(d)) in_front(1);
  if (p.flags & PAGE_SIDE && page_w > 1500) strip_h = 0;               // such a page has the man on its own panel
  if (!p.foot && !p.edge && strip_h) p.foot = lowest() - strip_h - 14; else strip_h = 0;
  if (p.foot > lowest()) p.foot = lowest();
  Body b = page((U *)m, &p);
  if (formation(d)) b.list.y0 = UNDER_FORMATION;
  pages_state.strip = strip_h && !edge ? (U)p.foot : 0;                // drawn by finish(), when the table's columns and lit row are known
  return b;
}
// Beside a list nothing stays empty. Old words of the page first; then in MyNFL the club's next game; else what the chosen
// row does; else the club or the shield.
static const char *words_for(const Item *item, U descriptor) {
  if (!item || !item->text) return 0;
  if (descriptor == 0x503054 && item->source) {        // Penalty Settings: every row says the same thing
    if (item != (const Item *)pages_state.first) return *(const U *)item->source == 4 ? "How often the officials call it. At 0 they never do." : "On: the officials call it.";
    return "Off: no penalties at all.";
  }
  for (U i = 0; i < sizeof(row_words) / sizeof(*row_words); i++) {
    const char *a = row_words[i][0];
    Text b = item->text;
    while (*a && *b && (*a | 32) == (*b | 32)) a++, b++;
    if (!*a && !*b) return row_words[i][1];
  }
  return 0;
}
// A list of clubs: the club on the lit row, large, with what the old page says about it.
static void club_box(Area *a, U team) {
  Word *w = SHOWN.word;
  U n = SHOWN.words;
  float mid = (a->x0 + a->x1) / 2, top = a->y0 + (a->y1 - a->y0 - 372 - (float)(n / 2) * 44) / 2, y = top + 384;
  glass(a->x0, a->y0, a->x1, a->y1, wing_colour(team), 0);
  logo(team, mid, top + 150, 270);
  text(mid, top + 322, (Text)V(team + 0x104), 40, a->x1 - a->x0 - 80, NOW, MIDDLE);
  for (U i = 0; i + 1 < n; i += 2, y += 44) {
    text(a->x0 + 60, y, w[i].s, 26, 0, OVER, LEFT);
    text(a->x1 - 60, y, w[i + 1].s, 30, 0, NOW, RIGHT);
  }
}
U page_now(void) { return pages_state.page; }
extern float play_edge(U d);
extern void play_place(U d, float low, Area *), play_field(const Area *, Area *), play_box_empty(const Area *);
// Under the field what the old page says there: the audibles with their buttons, or what the book holds. The play itself is drawn
// when the old page comes to it (play_box), after us.
static void play_rows(U d) {
  Area a, f;
  U lines = lines_of(), n = SHOWN.words, at = 0;
  Word *w = SHOWN.word;
  play_place(d, lowest(), &a);
  play_field(&a, &f);
  glass(a.x0, a.y0, a.x1, a.y1, 0, 0);
  play_box_empty(&a);
  float y = f.y1 + 34;
  for (U i = 0; i < lines && at < n && y < a.y1 - 14; i++) {
    U end = at + 1, k = 0;
    while (end < n && w[end].y <= w[end - 1].y + 5) end++;
    Text s = w[at].s;
    while (s[k] && s[k] != ':') k++;
    if (s[k]) {                                       // PACKAGES: 23 / 26
      W name[30];
      put(name, s);
      name[k] = 0;
      text(a.x0 + 24, y, name, 21, 0, OVER, LEFT);
      text(a.x1 - 24, y, s + k + 1 + (s[k + 1] == ' '), 23, 0, NOW, RIGHT);
      y += 40;
    } else if (end - at > 1 && d != 0x5193b0 && d != 0x5195f0) {      // a button and its play
      text(a.x0 + 40, y, s, 24, 0, NOW, MIDDLE);
      text(a.x0 + 76, y, w[at + 1].s, 23, a.x1 - a.x0 - 100, NOW, LEFT);
      y += 44;
    }
    at = end;
  }
}
static void finish(Menu *m, const Body *b) {
  U d = m->frames[m->depth].descriptor;
  if (play_page(d)) { play_rows(d); page_end(); cell.on = KEEP; in_front(0); return; }
  if (own_side && b->panel.x1 > b->panel.x0) own_side((U *)m, d, b);
  if (pages_state.strip) { Area a = {72, pages_state.strip + 14, page_w - 72, lowest()}; facts(&a); pages_state.strip = 0; }
  if (b->list.x1 < page_w * .8f && b->panel.x1 <= b->panel.x0) {
    Area a = {b->list.x1 + 30, 110, page_w - 72, 0};
    U own = club(), lines = lines_of(), light = own ? wing_colour(own) : 0xff2f7bf0;
    const Item *item = (const Item *)pages_state.chosen;
    const char *say = words_for(item, d);
    float mid = (a.x0 + a.x1) / 2;
    if (pages_state.about) { a.y1 = lowest(); club_box(&a, pages_state.about); }
    else if (SHOWN.words) { a.y1 = a.y0 + (lines > 6 ? 24 + lines * LINE : 240); facts(&a); }
    else if (pages_state.menu && own && V(0xe576a0) == 2 && a.x1 - a.x0 > 600 && next_match && next_match((a.y1 = lowest(), &a), own, 2)) ;
    else if (say) {
      W all[100], s[64];
      U n = 0;
      while (say[n] && n < 99) { all[n] = say[n]; n++; }
      all[n] = 0;
      n = 0;
      for (Text t = all; *t; n++) t = line(t, s, 62, 30, a.x1 - a.x0 - 80);
      a.y1 = b->list.y1;
      if (a.y1 < a.y0 + 300) a.y1 = a.y0 + 300;
      float words = a.y0 + 128 + n * 48, high = a.y1 - words;
      glass(a.x0, a.y0, a.x1, a.y1, light, 0);
      if (high > 120) { if (high > 330) high = 330; if (own) logo(own, mid, (words + a.y1) / 2, high * .8f); else shield(mid, (words + a.y1) / 2, high * .8f); }
      heading(a.x0 + 32, a.x1 - 32, a.y0 + 46, item->text);
      float y = a.y0 + 104;
      for (Text t = all; *t; y += 48) { t = line(t, s, 62, 30, a.x1 - a.x0 - 80); text(a.x0 + 32, y, s, 30, a.x1 - a.x0 - 64, NOW, LEFT); }
    } else {
      a.y1 = b->list.y1 < a.y0 + 300 ? a.y0 + 300 : b->list.y1;
      glass(a.x0, a.y0, a.x1, a.y1, light, 0);
      if (own) { logo(own, mid, (a.y0 + a.y1) / 2 - 40, 240); text(mid, (a.y0 + a.y1) / 2 + 130, (Text)V(own + 0x104), 28, a.x1 - a.x0 - 80, NOW, MIDDLE); }
      else {                                       // in a game the shield's picture isn't open: the network's mark, a shape (scrimmage settings behind the pause)
        U game = V(0xa83a10);
        (game ? mark : shield)(mid, (a.y0 + a.y1) / 2, game ? 72 : 240);
      }
    }
  }
  page_end();
  if (extras(d)) cell.on = KEEP;               // for what the old parts print after us
  in_front(0);
}
// 0 = the page keeps its old drawing.
static U game_stats(U d) { return d == TEAM_STATS || d == PLAYER_STATS; }
static U ours(Menu *m) {
  U d = m->frames[m->depth].descriptor;
  if (play_list(d) && !play_pages) return 0;
  Page p = {0};
  return shared_scene(d) || game_stats(d) || (own_page && own_page((U *)m, d, &p));
}
typedef void (FAST *Old)(Menu *);
#define OLD(a) ((Old)(a))(m)

// Stand in for the three calls of a draw step each (0xF3F10, 0xF4040, 0xF4170).
void FAST menu_step(Menu *m) {
  if (!ours(m)) { OLD(0xf2810); OLD(0xf2f70); OLD(0x150260); return; }
  U *st = m->state, n = 0;
  const Item *item = (const Item *)(st + 4);
  for (U i = 0; i < st[2]; i++) n += !item[i].hidden;
  pages_state.menu = 1;
  pages_state.chosen = m->frames[m->depth].focus < st[2] ? (U)(item + m->frames[m->depth].focus) : 0;
  Body b = begin(m, MENU_EDGE, n > 8 ? n * 60 + 24 : n ? 770 : 0, 0, 0);
  rows(&b, m);
  usual_buttons(m, B_A, u"SELECT");
  finish(m, &b);
}
// An options page: name on the left, value between two arrows or a slider. The cells of the table know their row.
typedef struct {
  U kind; Text label; U unused;
  float (*high)(void), (*low)(void), (*current)(void);
  U right, left;
  Text (*value)(void);
} Setting;
static void settings(const Body *b, U t, float edge) {
  U n = V(t + 0xa4), cursor = V(t + 0xbc);
  float y = b->list.y0 + 8, step = tall(n, b->list.y1 - 8 - y, 56, 48), mid = edge - 230, h = letters(step) - 2;
  U fit = (U)((b->list.y1 - y) / step), first = n <= fit || cursor <= fit / 2 ? 0 : cursor - fit / 2;
  if (n > fit && first > n - fit) first = n - fit;
  for (U r = first; r < n && r < first + fit; r++, y += step) {
    const Item *item = (const Item *)V(V(V(t + 0x3c) + 4 * r) + 0x28);
    const Setting *s = (const Setting *)item->source;
    U on = r == cursor;
    float m = y + step / 2;
    Row look = row(72, edge, y, y + step, item->disabled ? ROW_DONE : ROW_COMING, on);
    text(104, m, item->text, h, mid - 330, look.text, LEFT);
    if (!s) continue;
    if (on && !item->disabled) { arrow(mid - 190, m, -1, 0, INK); arrow(mid + 190, m, 1, 0, INK); }
    // A two-way switch says ON or OFF, as the old page does; its value() gives other words in five rows of the MyNFL settings.
    if (s->kind == 5) { text(mid, m, ((U (*)(void))(void *)s->current)() & 0xff ? u"ON" : u"OFF", h - 2, 340, look.text, MIDDLE); continue; }
    if (s->kind != 4) {
      Text v = s->value ? s->value() : 0;
      float big = h - 2, wide = v ? text_width(v, big) : 0;    // long words (the drills of MyNFL) get smaller letters before they get narrow ones
      if (wide > 340) big = big * 340 / wide < 21 ? 21 : big * 340 / wide;
      if (v) text(mid, m, v, big, 340, look.text, MIDDLE);
      continue;
    }
    float low = s->low(), high = s->high(), part = high > low ? (s->current() - low) / (high - low) : 0;
    part = part < 0 ? 0 : part > 1 ? 1 : part;
    fill(mid - 160, m - 4, mid + 100, m + 4, on ? 0x40000000 : 0xff33373d, on ? 0x40000000 : 0xff33373d);
    fill(mid - 160, m - 4, mid - 160 + 260 * part, m + 4, look.text, look.text);
    number(mid + 160, m, (int)(part * 100 + .5f), h - 4, look.text, RIGHT);
  }
  more_rows(b, first, n - first > fit ? n - first - fit : 0);
}

// GameCast Stats of a real game, out of the pause menu and at its end: Team Stats and Player Stats. The score head is the one of
// GameCast Live; the points of every quarter come from the call the old page makes (0x278CFC).
extern U gamecast_head(void);
typedef float (FAST *TeamStat)(U team, U what, U quarter);
static int points(U team, U quarter) { return (int)(((TeamStat)0xcb2d0)(team, 0x5b, quarter) + .5f); }     // 0 = all, 5 = overtime
static void quarters(const Area *a, U upright) {
  static const W *const name[] = {u"1ST QUARTER", u"2ND QUARTER", u"3RD QUARTER", u"4TH QUARTER", u"OVERTIME", u"TOTAL"};
  static const W *const brief[] = {u"1ST", u"2ND", u"3RD", u"4TH", u"OT", u"TOTAL"};
  U team[] = {((U (*)(void))0x2791b0)(), ((U (*)(void))0x279190)()};
  if (!team[0] || !team[1]) return;
  glass(a->x0, a->y0, a->x1, a->y1, 0, 0);
  if (upright) {
    float c[] = {a->x1 - 172, a->x1 - 66}, y = a->y0 + 150, step = (a->y1 - 12 - y) / 6;
    heading(a->x0 + 24, a->x1 - 24, a->y0 + 30, u"SCORING BY QUARTER");
    for (U k = 0; k < 2; k++) logo(team[k], c[k], a->y0 + 100, 64);
    for (U i = 0; i < 6; i++, y += step) {
      if (i == 5) rule(a->x0 + 24, a->x1 - 24, y);
      text(a->x0 + 28, y + step / 2, name[i], 22, 230, i == 5 ? NOW : OVER, LEFT);
      for (U k = 0; k < 2; k++) number(c[k], y + step / 2, points(team[k], (i + 1) % 6), i == 5 ? 34 : 28, i == 5 ? NOW : NORMAL, MIDDLE);
    }
    return;
  }
  float x = a->x0 + 420, step = (a->x1 - 60 - x) / 5;
  for (U i = 0; i < 6; i++) {
    text(x + i * step, a->y0 + 22, brief[i], 18, 0, OVER, MIDDLE);
    for (U k = 0; k < 2; k++) number(x + i * step, a->y0 + 56 + k * 36, points(team[k], (i + 1) % 6), 24, i == 5 ? NOW : NORMAL, MIDDLE);
  }
  for (U k = 0; k < 2; k++) {
    logo(team[k], a->x0 + 52, a->y0 + 56 + k * 36, 32);
    text(a->x0 + 92, a->y0 + 56 + k * 36, (Text)V(team[k] + 0x104), 24, 270, NORMAL, LEFT);
  }
}
static void stats(Menu *m, U d, U t, Text sheet) {
  U wide = d == PLAYER_STATS || page_w < 1500;
  Page p = {u"NFL GAMECAST", 0, d == PLAYER_STATS ? sheet : 0, 0, PAGE_OWN_LIST | PAGE_STRIP, d == PLAYER_STATS ? u"PLAYER STATS" : u"TEAM STATS", 0, wide ? 742 : 0};
  cell.on = OFF;
  pages_state.menu = pages_state.chosen = pages_state.strip = 0;
  in_front(1);
  Body b = page((U *)m, &p);
  float x0 = b.list.x0, x1 = b.list.x1, foot = 880;
  gamecast_head();
  Area under = {wide ? x0 : x1 - 500, wide ? foot - 124 : 262, x1, foot};
  b.list.y0 = 262;
  if (!wide) b.list.x1 = under.x0 - 16;
  b.strip.x1 = b.list.x1 - 16;
  glass(b.list.x0, b.list.y0, b.list.x1, wide ? 742 : foot, 0, 0);
  Area a = {b.list.x0 + 24, b.list.y0 - 10, b.list.x1 - 24, b.list.y1};
  if (t) {
    U two = d == TEAM_STATS, team[] = {((U (*)(void))0x2791b0)(), ((U (*)(void))0x279190)()};
    if (two) a.y0 += 46;
    table_buttons(m, t);
    grid(&b, &a, t, (U *)m);
    for (U k = 0; two && k < 2; k++) if (team[k]) text(pages_state.middle[2 * k], b.list.y0 + 20, (Text)V(team[k] + 0x104), 20, 200, OVER, MIDDLE);
    if (two) heads_line(b.list.x0, b.list.x1 - 16, b.list.y0 + 38);
  } else empty(&b.list, u"NO STATISTICS YET");
  quarters(&under, !wide);
  page_end();
  in_front(0);
}

static void tables(Menu *m) {
  U *st = m->state, n = st[0x658 / 4], t = (U)st + 0x65c;
  if (n == 1 && V(t + 0xa4) && V(V(V(t + 0x3c)) + 0x20) == 0x27ba30) {
    float edge = page_w > 1500 ? 1100 : page_w - 72;
    U cursor = V(t + 0xbc), rows = V(t + 0xa4);
    pages_state.menu = 0;
    pages_state.first = V(V(V(t + 0x3c)) + 0x28);
    pages_state.chosen = cursor < rows ? V(V(V(t + 0x3c) + 4 * cursor) + 0x28) : 0;
    Body b = begin(m, edge, rows > 8 ? rows * 56 + 16 : 770, 0, 0);
    settings(&b, t, b.list.x1);
    usual_buttons(m, B_PAD, u"CHANGE");
    U start;
    if (on_button(m->frames[m->depth].descriptor, 0xb, &start), start && takes(m, 0x40)) unless_named(m, B_START, u"CONTINUE");
    finish(m, &b);
    return;
  }
  // A table says on top what it shows: +0xE8 its own title, +0xF8 and +0xF0 the two things one can switch (club, position).
  Text name = n ? (Text)V(t + 0xe8) : 0, one = n ? (Text)V(t + 0xf8) : 0, two = n ? (Text)V(t + 0xf0) : 0;
  U d = m->frames[m->depth].descriptor;
  if (game_stats(d)) { stats(m, d, n ? t : 0, two); return; }
  if (!name || !*name) { name = one; one = 0; }
  if (!name || !*name) { name = two; two = 0; }
  U single = n == 1 && V(t + 0xa0) == 1 && page_w > 1500;           // a list of names and nothing else: like a menu, with a box beside it
  pages_state.menu = single;
  pages_state.chosen = 0;
  Body b = begin(m, play_page(d) ? play_edge(d) : single ? MENU_EDGE : 0, play_page(d) ? (V(t + 0xa4) * 48 + 30 > 770 ? 1e4f : 770) : single ? V(t + 0xa4) * 48 + (V(t + 0x74) && V(t + 0x48) ? 80 : 30) : 0, name, two && *two ? two : one);
  if (n) table_buttons(m, t); else usual_buttons(m, 0, 0);
  Area a = {b.list.x0 + 24, b.list.y0 - 10, b.list.x1 - 24, b.list.y1};
  Area parts[4] = {a, a, a, a};
  if (n - 1 < 4 && own_parts && own_parts((U *)m, d, &b, parts)) {        // the page's owner says where each table stands; no width = not drawn
    for (U i = 0; i < n; i++) if (parts[i].x1 > parts[i].x0) grid(&b, parts + i, t + i * 0x108, (U *)m);
    finish(m, &b);
    return;
  }
  if (n < 2) {
    if (formation(d)) {                      // the lit row's player; on the second page the place that gets a new one
      Area top = {b.list.x0 + 10, 120, b.list.x1 - 10, UNDER_FORMATION - 12};
      U at = V(t + 0xbc);
      eleven(&top, n && at < V(t + 0xa4) ? V(V(t + 0x40) + 4 * at) : 0, d == 0x516258 ? V(0xc39f00) : 11);
    }
    if (n) grid(&b, &a, t, (U *)m);
    finish(m, &b);
    return;
  }
  float l = 1e6, r = -1e6, top = 1e6, low = -1e6;
  for (U i = 0; i < n; i++) {
    const float *box = (const float *)(t + i * 0x108 + 0x90);
    if (box[0] < l) l = box[0];
    if (box[1] < top) top = box[1];
    if (box[2] > r) r = box[2];
    if (box[3] > low) low = box[3];
  }
  for (U i = 0; i < n; i++) {
    const float *box = (const float *)(t + i * 0x108 + 0x90);
    float kx = (a.x1 - a.x0) / (r - l), ky = (a.y1 - a.y0) / (low - top);
    Area part = {a.x0 + (box[0] - l) * kx, a.y0 + (box[1] - top) * ky, a.x0 + (box[2] - l) * kx - (box[2] < r - 1 ? 40 : 0), a.y0 + (box[3] - top) * ky};
    grid(&b, &part, t + i * 0x108, (U *)m);
  }
  finish(m, &b);
}
void FAST options_step(Menu *m) {
  if (!ours(m)) { OLD(0xf2810); OLD(0xf2f70); OLD(0x27c440); return; }
  tables(m);
}
void FAST table_step(Menu *m) {
  if (!ours(m)) { OLD(0xf2810); OLD(0xf2f70); OLD(0x27ca90); return; }
  tables(m);
}

// Every wait of the game (30 places call 0x14E4B0, 0x12531D has words of its own) runs through the window loop with the check
// 0x14D780. No box: the ground of the page before, a foot band with the ESPN mark and the words, a red light that walks along
// the band's edge as long as the game is alive. Uses only shapes, our mark and the fonts loaded once at the start of the
// program, because at some of these places the menus' files are already closed.
#define WAITING 0x14d780
static void band(Text s, U stop) {
  float at = 72, room = stop ? 300 : 0;
  in_front(3);                               // over the ticker's own label, which stands in level 2
  fill(0, 890, page_w, 960, 0xff242527, 0xff0d0d0e);
  fill(0, 890, page_w, 892, 0xb0c8ccd2, 0xb0c8ccd2);
  // the game's processor clock of this picture: once along in 2.9 seconds
  float run = (float)(int)(V(0xbd7f88) >> 15 & 0xffff) / 65536 * (page_w + 300) - 300, l = run < 0 ? 0 : run, r = run + 300 > page_w ? page_w : run + 300;
  if (r > l) fill(l, 889, r, 893, ESPN_RED, ESPN_RED);
  mark(at + 54, 926, 28);
  at += 126;
  slant(at, at + 7, 908, 944, ESPN_RED);
  if (s) text(at + 32, 926, s, 26, page_w - at - 110 - room, NOW, LEFT);
  if (stop) { button(B_B, page_w - 262, 926, 28); text(page_w - 224, 926, u"STOP SIM", 22, 0, OVER, LEFT); }
  in_front(0);
}
static void waiting(const U *q, U page_behind) {
  float x = ((const float *)q)[11];                          // a window set outside the picture is meant not to be seen
  if (page_behind && (x >= 640 || x < 0)) return;
  if (!page_behind) backdrop();
  whole_picture();
  band((Text)V(0xbd7f90), 0);
}
// While weeks, a season or free agency are simulated the game shows one picture a game itself (0x177990): the page, a message
// bar with the words and "Stop Sim" at the foot. Ours: the same band as for every wait. The words come from sim_text (hooks.s).
// B is asked for only through the page's own block (menu + 0x10C, 0xC7BB4): a page without one can't be stopped, so nothing says so.
Text sim_words;
void FAST sim_band(U page_behind, U stop) {
  char camera[0x2c0];
  void *kept = (void *)(((U)camera + 15) & ~15u);
  ((void (FAST *)(void *))0x2ad80)(kept);
  usual_camera();
  if (!page_behind) backdrop();
  whole_picture();
  band(sim_words, stop && page_behind && V(page_behind + 0x10c));
  ((void (FAST *)(void *))0x2ac80)(kept);
}
// Three sentences of the game that name a week and can come up in every part of the season (tools/menu_look/week.h). They stand in
// place of its calls of 0x4A410 (words, room, form, values): 0xC7AD8 while games are simulated, 0x1359CC START on the schedule. The third is
// the topic of the letter both clubs get after a week (0x27EB80), in place of the call of 0x4A400 at 0x36152D; for the
// Super Bowl (row 20, with 18 weeks 21: nfl2k5_season_length) the game has a form of its own without a number.
typedef const struct { U week; Text guest, host; } Simulated;
void FAST sim_line(W *out, U room, Text form, Simulated *v) {
  (void)room; (void)form;
  W *e = put(week_sentence(put(out, u"Simulating "), v->week - 1), u", ");
  put(put(put(e, v->guest), week_neutral(v->week - 1) ? u" vs " : u" at "), v->host);
}
void FAST week_question(W *out, U room, Text form, const U *week) {
  (void)room; (void)form;
  put(week_sentence(out, *week - 1), u" - What do you want to do?");
}
void FAST week_letter(W *out, Text form, const int *v) {
  U row = WEEK_LENGTH + 3;
  if (form != (Text)0xeb6ba4) row = (U)*v++ - 1;
  W *e = put(week_sentence(out, row), u" Results. ");
  *e++ = (W)v[0]; *e++ = ' ';
  e = put_number(e, v[1]); *e++ = '-'; put_number(e, v[2]);
}
// Question and notice windows of the whole game: stands in for the one call of 0x14DC40 in the window's loop (0x14E314).
typedef struct { Text text; U id; } Answer;
typedef struct { U closed, style, align; Text text; const Answer *answers; U selected, callback, cancel; } Question;
void FAST question(const Question *q, U plain, U unused) {      // the third one lies on the stack and the callee takes it off
  char camera[0x2c0];
  void *kept = (void *)(((U)camera + 15) & ~15u);
  if (!q || q->closed) return;
  ((void (FAST *)(void *))0x2ad80)(kept);
  usual_camera();
  if (q->callback == WAITING) { waiting((const U *)q, plain); ((void (FAST *)(void *))0x2ac80)(kept); return; }
  if (!plain) backdrop();          // no page behind The game draws a 2004 wallpaper of club names there
  whole_picture();
  W s[64];
  U lines = 0, n = 0;
  float w = 820, x = (page_w - w) / 2;
  for (Text t = q->text; t && *t && lines < 12; lines++) t = line(t, s, 62, 24, w - 96);
  if (q->answers) while (q->answers[n].text) n++;
  float step = n > 9 ? 44 : 52, high = 56 + lines * 38 + (n ? 20 + n * step + 62 : 20), y = 480 - high / 2;
  in_front(3);
  fill(0, 0, page_w, 960, 0x8c000000, 0x8c000000);
  glass(x, y, x + w, y + high, 0, 0);
  heads_line(x + 24, x + w - 24, y + 44 + lines * 38);
  y += 30;
  for (Text t = q->text; t && *t && lines; lines--, y += 38) { t = line(t, s, 62, 24, w - 96); text(page_w / 2, y + 19, s, 24, w - 60, NOW, MIDDLE); }
  y += 20;
  for (U i = 0; i < n; i++, y += step) {
    Row look = row(x + 24, x + w - 24, y, y + step, ROW_COMING, i == q->selected);
    text(page_w / 2, y + step / 2, q->answers[i].text, 26, w - 120, look.text, MIDDLE);
  }
  if (n) {
    float at = x + 48;
    y += 34;
    button(B_A, at, y, 28);
    at += 38 + text(at + 38, y, u"SELECT", 20, 0, OVER, LEFT) + 32;
    if (q->cancel) { button(B_B, at, y, 28); text(at + 38, y, u"BACK", 20, 0, OVER, LEFT); }
  }
  in_front(0);
  ((void (FAST *)(void *))0x2ac80)(kept);
}
