// GAME MANUAL (Extras): the notebook of 2004 as a page. Part of profile.c. The game reads the file, splits it into pages and turns them
// as before (0x371290, 0x3716B0); its words, with the small buttons in them, stay letter for letter. We only lay the lines and draw.
#define MANUAL 0x5840d8
#define LEAF V(0xcc3a50)               // the page that is open, 0 = the chapters
#define LEAVES V(0xcc3cb4)             // one more than the last page
#define CHAPTER_ROW V(0xcc3b3c)        // the cursor among the chapters
#define CHAPTERS 14
extern float raw_width(Text);
typedef struct { U chapter, first, rows; } Leaf;
typedef struct { U block; int rows; U row, words, first; } Chapter;
typedef struct { Text s; unsigned short n, y; } Line;
// The game keeps room for 1000 pages (12 bytes each, all zero when the manual opens) and fills 185: our lines stand behind them.
typedef struct { U leaf, n, size, on; Line line[40]; } Laid;
#define laid (*(Laid *)(V(0xcc3cb8) + 12 * 600))

// |B| |/B| = bold, |U| |/U| = underlined, the way the manual marks the setting a new disc starts with. Every other |WORD| is a small button.
static U mark_(Text s) { return *s != '|' ? 0 : s[2] == '|' && (s[1] == 'B' || s[1] == 'U') ? 3 : s[1] == '/' ? 4 : 0; }
// One line, piece by piece from mark to mark: its width, and drawn if it has a place. The game itself measures only up to the first mark's end.
static float pieces(float x, float y, Text s, U n, float h, U draw) {
  float w = 0;
  for (U i = 0; i < n;) {
    U k = mark_(s + i), to = 0;
    if (k) {
      if (draw) laid.on = k == 4 ? laid.on & ~(s[i + 2] == 'B' ? 1 : 2) : laid.on | (s[i + 1] == 'B' ? 1 : 2);
      i += k;
      continue;
    }
    W b[164];
    do {
      if (s[i] == '|') do b[to++] = s[i++]; while (s[i] != '|');
      b[to++] = s[i++];
    } while (i < n && !mark_(s + i));
    b[to] = 0;
    float more = raw_width(b) * h * .039f;
    if (draw) {
      name(x + w, y, b, h, more + 4, laid.on ? NOW : NORMAL, LEFT);
      if (laid.on & 2) fill(x + w, y + h * .72f, x + w + more, y + h * .72f + 2, NOW, NOW);
    }
    w += more;
  }
  return w;
}
enum { INDENT = 1, DOT = 2, TITLE = 4, MARK = 8 };      // the low bits of Line.y
// The lines of a page in letters of one size; how far down they reach. The heading under a chapter's title says the title again: left out.
static float lay(const Leaf *l, float h, float room) {
  const Chapter *c = (const Chapter *)0xcc3b88 + l->chapter;
  float y = 0, step = h * 1.6f;
  laid.n = 0;
  for (U i = 0; i < l->rows; i++) {
    const U *r = (const U *)(c->row + 12 * (l->first + i));
    U k = r[0] & 0xff;
    Text s = (Text)(c->words + 2 * r[1]);
    if (k == 'b') y += step * .55f;
    if (k != 't' && k != 'p') continue;
    U what = k == 't' ? TITLE : 0;
    float tall = what == TITLE ? step * 1.9f : step;
    if (*s == '|' && s[2] == 'U') { what = INDENT | DOT; s += 8; }          // |BULLET|
    if (mark_(s) == 3 && s[3] == '=' && s[4] == '>') { what = INDENT | MARK; s += 6; }      // |B|=> , a heading inside a part: a red bar for its arrow
    while (*s == ' ') s++;
    while (*s) {
      Text end = 0, at = s;
      do {                                       // word by word, as long as they fit
        while (*at == ' ') at++;
        while (*at && *at != ' ') at++;
        if (at - s > 160 || (end && pieces(0, 0, s, at - s, h, 0) > room - (what & INDENT) * 28)) break;
        end = at;
      } while (*at);
      if (!end) end = s + 160;
      if (laid.n < 40) laid.line[laid.n++] = (Line){s, end - s, (U)(y + tall / 2) << 4 | what};
      y += tall;
      what &= ~(DOT | MARK);
      for (s = end; *s == ' '; s++) ;
    }
  }
  return y;
}
// A chapter's name in the program, up to the small mark one of them still carries.
static Text chapter_name(W *b, U i) {
  Text s = (Text)V(0x58d900 + 4 * i);
  U n = 0;
  while (s[n] && s[n] != '|' && n < 39) { b[n] = s[n]; n++; }
  b[n] = 0;
  return b;
}
static void manual_page(U *menu) {
  U reads = LEAF, at = V(0xcc3cb8), open = reads ? ((Leaf *)at)[reads].chapter : CHAPTER_ROW, shown = reads ? reads : ((Chapter *)0xcc3b88)[open].first;
  W fact[32], b[40];
  put_number(put(put_number(put(fact, u"PAGE "), reads), u" OF "), LEAVES - 1);
  Page p = {u"GAME MANUAL", 0, reads ? fact : 0, 0, PAGE_TICKER | PAGE_OWN_LIST, reads ? chapter_name(b, open) : 0, 0, 0};
  page(menu, &p);
  float cut = X0 + 430, x = cut + 14 + 44, room = S1 - 44 - x, top = TOP + 34, step = (LOW - TOP - 66) / CHAPTERS;
  glass(X0, TOP, cut, LOW, 0, 0);
  section(X0 + 28, cut - 28, TOP + 32, u"CHAPTERS");
  for (U i = 0; i < CHAPTERS; i++) {
    float y = TOP + 58 + step * i;
    Row r = row(X0, cut, y, y + step, reads && i == open ? ROW_NEXT : ROW_COMING, !reads && i == open);
    W each[40];
    text(X0 + 46, y + step / 2, chapter_name(each, i), 23, cut - X0 - 76, reads && i == open ? NOW : r.text, LEFT);
  }
  glass(cut + 14, TOP, S1, LOW, 0, 0);
  if (laid.leaf != shown) {
    laid.leaf = shown;
    for (laid.size = 26; lay((Leaf *)at + shown, laid.size, room) > LOW - top - 24 && laid.size > 16;) laid.size--;
  }
  laid.on = 0;
  for (U i = 0; i < laid.n; i++) {
    const Line *l = laid.line + i;
    float y = top + (l->y >> 4), in = (l->y & INDENT) * 28;
    if (l->y & DOT) fill(x + 5, y - 4, x + 13, y + 4, ESPN_RED, ESPN_RED);
    if (l->y & MARK) { fill(x + 5, y - laid.size * .42f, x + 11, y + laid.size * .42f, ESPN_RED, ESPN_RED); laid.on |= 1; }
    laid.on |= l->y & TITLE;
    pieces(x + in, y, l->s, l->n, l->y & TITLE ? laid.size * 1.6f : laid.size, 1);
    laid.on &= 3;
  }
  prompt(B_A, reads ? u"" : u"OPEN");
  prompt(B_TRIGGERS, u"TURN PAGE");
  prompt(B_B, reads ? u"CHAPTERS" : u"BACK");
  prompt(B_START, u"");
  page_end();
}
