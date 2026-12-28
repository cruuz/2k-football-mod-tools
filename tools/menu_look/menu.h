// Shared pieces of the full screen menus. USA Xbox, SSE1/MMX only, no globals outside the core's own state block.
// Coordinates are pixels of measure sheet 1: height 960, width page_w (1706 on a 16:9 build, 1280 on a 4:3 build).
// The core converts them to the game's units and keeps the letters' shape. Nobody multiplies by 2.666 himself.
#ifndef MENU_LOOK_H
#define MENU_LOOK_H
typedef unsigned U;
typedef unsigned short W;
typedef const W *Text;
#define FAST __attribute__((fastcall))
#define V(a) (*(volatile U *)(a))

// THREE levels of text and no more (UI_RULES, "Easy on the eyes"):
//   NOW    bright white: the selected row, the next game, the one big number. At most a fifth of the words on a page.
//   NORMAL light grey:   ordinary rows and values, words of the button bar.
//   OVER   dim grey:     what is over, doesn't count or can't be used; column heads, small labels.
// INK = letters on the white plate of the selected row.
#define NOW    0xfffcfcfc
#define NORMAL 0xffb9bfc7
#define OVER   0xffa3aab3
#define DONE   0xff757b84      // only what is over or lost: a played game, the loser's points, a row that cannot be used
#define WHITE NOW
#define QUIET NORMAL
#define DIM   OVER
#define INK   0xff0e0e10
#define PAPER 0xfffafafa
#define RULE  0xff33373d
#define ESPN_RED 0xffcc0000
enum { LEFT = 1, RIGHT = 2, MIDDLE = 3 };

typedef struct { float x0, y0, x1, y1; } Area;
extern const float page_w;                 // 1706 or 1280, set by the build
extern const Area title_area, foot_area, ticker_area;

// 1. Drawing. y of a text is the middle of its capitals, h their height, room the most width it may take
//    (0 = no limit); a longer text gets narrower, never cut. text() returns the width it took.
void  fill(float x0, float y0, float x1, float y1, U top, U bottom);
void  plate(float x0, float y0, float x1, float y1, float radius, U colour);
void  rule(float x0, float x1, float y);
float text(float x, float y, Text s, float h, float room, U colour, U align);
float text_width(Text s, float h);
W    *put(W *at, Text s);                   // copies, returns the end (a zero stands there)
W    *put_number(W *at, int n);
float number(float x, float y, int n, float h, U colour, U align);
#ifdef NO_LOADING_LOGOS          // a program without words of its own to write to, whose pages never stand there
#define loading_logos 0
#else
extern U loading_logos;                                     // 1 while a page between menu and game draws
#endif
void  logo(U team, float x, float y, float height);          // real club logo, middle at x,y; team = team record
void  button(U slot, float x, float y, float size);          // slot numbers of the game's own list, below
void  shield(float x, float y, float height);                // the real NFL shield, middle at x,y. page() sets it by itself
                                                             // beside a title with the word NFL when the page has no club
void  logo_faded(U team, float x, float y, float height);    // the same, half gone: a game that is over
void  mark(float x, float y, float height);                  // the real ESPN mark, a shape, needs no picture; x = its middle
void  slant(float x0, float x1, float y0, float y1, U colour);   // panel on the look's one slant; x at its LOWER edge
void  slope(float x0, float x1, float y0, float y1, U tl, U tr, U bl, U br);     // the same with a colour for each corner
void  tick(float x, float y0, float y1);                     // the red accent: small upright bar
void  heading(float x0, float x1, float y, Text words);      // section inside a page: red tick, words
U     club_colour(U team);
// 1a. The scorebar's own three pieces (measured from the running game): black glass with a thin light rim, club glow only at
//     the ends (0 = none); the club coloured holder that hangs from the top edge; the white capsule of the clock.
void  glass(float x0, float y0, float x1, float y1, U left, U right);
void  holder(float x, float y, float width, float height, U team, Text words, float letters);
void  capsule(float x, float y, float width, float height, Text words, float letters);      // x, y = its middle
U     wing_colour(U team);                                   // bar_colors.h: the scorebar's own measured colours
U wall_colour(U team);                         // the same for a whole wall or a large card: never pink
U club(void);                                  // the user's club in MyNFL, 0 elsewhere
// The league's running week, counted from 0 in the 22 rows of the schedule table (preseason 0 to 3, season 0 to 17, wild card 18 to
// Super Bowl 21, off-season 0). 0xE576B0 = one more than the stage's last; the game stops there for a moment, we stay on the last.
// Never 0xE576C0 for this: that is only the week the schedule page is TURNED to.
static inline U league_week(void) { U w = V(0xe576b4), end = V(0xe576b0); return end && w >= end ? end - 1 : w; }
// A box with TWO clubs asks here, never wing_colour() twice: when both colours lie too close, the visitor takes his second colour.
typedef struct { U wing[2], plate[2]; } Sides;               // 0 = visitor, 1 = home; a team of 0 gives no light
void  sides(U away, U home, Sides *out);
void  sides_by_code(U away, U home, Sides *out);             // the same by art code, for old clubs without a team record
#define NOBODY 0xffffffffu                                  // no club on this side, no light
U     art_code(U team);
void  holder_in(float x, float y, float width, float height, U colour, Text words, float letters);   // plate[] from sides()
//     (club_colour above = band colour of the in-game panels, band_colors.h)

// 1b. Rows. Every list says what a row IS, the core says how it looks.
enum { ROW_COMING, ROW_DONE, ROW_NEXT };   // COMING = any ordinary row; NEXT = the one that counts now (red tick)
typedef struct { U text, soft; U faded; } Row;               // letters, secondary words, 1 = logos with logo_faded
Row   row(float x0, float x1, float y0, float y1, U state, U selected);   // draws plate and tick, returns the colours
void  heads_line(float x0, float x1, float y);               // red line under the column heads

// 2. Page. Draws title bar, body, foot bar and ticker strip and returns the free areas.
//    side: 0 = the list has the whole width. A 4:3 build never has a side panel: panel.x0 == panel.x1, don't draw it.
//    STRIP keeps 36 pixels under the list for hint() / more_rows() / more_columns().
//    sub stands behind the title after the red slanted line: the club, the week. fact: right end, one short thing.
enum { PAGE_SIDE = 1, PAGE_TICKER = 2, PAGE_RED = 4, PAGE_OPEN = 8, PAGE_STRIP = 16,
       PAGE_BARE = 64,         // neither title band nor ground, the page draws both (a photo up to the upper edge)
       PAGE_OWN_LIST = 256,    // no glass of the list, the page lays its own panels
       PAGE_OWN_SIDE = 32 };   // the page draws the glass of its side panel itself
#define SAFE_X 96.f   // OPEN: no ground (film, wall)
typedef struct { Text title; U team; Text fact, fact2; U flags; Text sub; float edge, foot; } Page;
//    edge: right end of the list when the wall stays free behind it, 0 = whole width. foot: lower end of the list when
//    more panels of the page stand under it, 0 = down to the button bar.
typedef struct { Area list, panel, strip; } Body;             // list and panel are the glass itself, edge to edge; letters from list.x0 + 24
#ifdef TWO_CLUBS
extern U two_clubs[2];                     // set before page(), 0 after page_end(): the light of the wall's two ends
#endif
Body  page(U *menu, const Page *p);
U     lift(U colour);                      // a colour of the sheet as the game needs it, for shapes of your own
void  whole_picture(void);                 // the look's own camera, for windows that are no page
void  usual_camera(void);
U     in_front(U level);                    // the console tests depth: a surface NEVER covers letters or logos already drawn. What has
                                            // to cover them goes in level 2 (signs over running words) or 3 (bands and question windows). Returns the level before,
                                            // put that back: U was = in_front(2); ...; in_front(was);
void  backdrop(void);                       // the whole picture as wall, for a window without a page behind it
void  arrow(float x, float y, float dx, float dy, U colour);   // small triangle pointing to dx, dy
void  page_end(void);                      // always the last call: foot bar, ticker, then the menu's own camera again

// 3. Foot bar. page() draws it from the game's own list (menu state + 0x5AC). A page only fills missing slots.
//    Call it between page() and page_end(), every picture; it lives for that picture only and never touches the
//    game's own list. u"" hides a button that does nothing here. Order, sizes and what goes first when it is too long: the core, by the sheet.
enum { B_X = 1, B_LEFT_STICK, B_RIGHT_STICK, B_LEFT_CLICK, B_RIGHT_CLICK, B_PAD, B_A, B_Y, B_START, B_B, B_LINK,
       B_TRIGGERS, B_RT, B_LT, B_WHITE_BLACK, B_NEXT_SUB, B_PREV_SUB };
//    The game's old words become the one word list of notes/menus.md by themselves; B always reads BACK and stands last.
void  prompt(U slot, Text words);

// 3b. Signs. All in the strip under the list.
void  hint(const Body *b, Text words);                       // left: the spelled out heading, what the row does
void  more_rows(const Body *b, U above, U below);            // right: "4 MORE" with an arrow; draws nothing for 0, 0
void  more_columns(const Body *b, U column_page, U pages);   // right: "PAGE 1 OF 3" with an arrow to each side that goes on
void  empty(const Area *where, Text sentence);               // a page without rows says why: "NO GAMES PLAYED YET"

// 4. Ticker. The core draws the strip and the ESPN mark at its left end (x 96 to 184), then calls the one registered
//    drawer every frame with the area right of it (from x 206): category name, then the entries. Owner a2da8.
extern U hidden __attribute__((weak));       // 1 while such a page is being drawn again
extern U covered __attribute__((weak));      // the page whose whole picture we drew last time (pages.c): its 2004 wallpaper needn't be drawn
void ticker_draw(const Area *strip, U frame) __attribute__((weak));   // not linked = no strip, the body ends lower

// 5. Side panel. Call once a frame. rested counts frames since the row last changed, so a panel can wait
//    with anything that reads the disc (photos: rested >= 8).
typedef struct { U key, rested; } Follow;
void  follow(Follow *f, U key);
void  look_again(void);

// 6. Photos. Never stretched: the picture is square, the field cuts it. Any field shape is right. The game's own archive reads them by itself: photo() asks, draws the club field at once and the face as
//    soon as it is there, and returns 1 then. Never waits. Ask for the next one only when the one before returned 1.
//    Works only on pages where the game has its portrait archive open; elsewhere the field stays empty.
U     photo(const Area *field, U player, U team);

// 6a. The rating as a ring (ring.c, link it like shown.c): OVR and the number inside, the ring clockwise from 12 o'clock as far as the
//     rating, colour by rating. x, y = its middle, radius = its outer edge, 26 and more; it draws 2 pixels beyond. It lays its own dark
//     disc, so it stands on glass and on every club's colour. second = what an injured man is worth today, -1 = none: bright up to
//     there, faint up to rating. Nothing but these words goes in; it only reads the level of in_front().
void  rating_ring(float x, float y, float radius, int rating, int second);
//     A program without room for it calls the menus' one instead (label ring_for of nfl2k5_menu_look), with its own level of in_front():
//     #define RING_ELSEWHERE before this file, and ring_place, which the build writes; 0 = a disc without menu_look: draw your number.
void  ring_for(float x, float y, float radius, int rating, int second, U level);
#ifdef RING_ELSEWHERE
extern const U ring_place;
#define rating_ring(x, y, radius, rating, second) ((void (*)(float, float, float, int, int, U))ring_place)(x, y, radius, rating, second, 0)
#define RING_THERE ring_place
#else
#define RING_THERE 1
#endif

// 6a. The lit box with one player (player_box.c), for the foot or the side of a page. 150 to 240 high, from 1100 wide.
//     above = words of the holder, 0 = his position in words; below = capsule, 0 = none. facts, if given, comes back as
//     the free part under his name, for the page's own two or three calm lines. Built with -DPERSON_RING his overall is the ring of 6a.
typedef struct { U player, team; Text above, below; int big; Text big_word; Text more; } Person;      // team 0 = league; big -1 = no number; more = one word group behind YEAR, 0 = none
void  person_box(const Area *box, const Person *who, Area *facts);
void  player_box(const Area *box, U player, U team, Text above, Text below, Area *facts);   // his overall is the number

// 6b. The large class (pages.c) for pages with a scene of their own. Both optional, defined by the page owner.
//     own_page: 1 = draw this page by the large class. It may set team, fact, sub, title and flags of p.
//     own_side: draws into b->panel when PAGE_SIDE was set; the table then stays inside b->list.
U     own_page(U *menu, U descriptor, Page *p) __attribute__((weak));
U     own_parts(U *menu, U descriptor, const Body *b, Area *parts) __attribute__((weak));      // a page of two or more tables: where each one stands (parts comes as the whole list); 1 = done
void  own_side(U *menu, U descriptor, const Body *b) __attribute__((weak));

// 6c. The matchup box of the schedule for any page of MyNFL: the club's next open game with records and date, team ratings
//     below (430 high); whole = 1 also the players to watch down to the end of the area, 2 = only if the portraits are open there.
//     Returns 0 when there is no game left, nothing drawn then.
U     next_match(const Area *where, U team, U whole) __attribute__((weak));

// 7. Table. The page keeps the game's own cursor and input; the table only draws.
typedef struct { Text head; float width; U align; } Column;
typedef struct {
  const Column *columns; U count, fixed;   // the first `fixed` columns stay, the others go page by page
  U rows, first, cursor, column_page;
  float row_height, letters;               // sheet: 58 / 46 / 38 and 20 / 20 / 18
  Text (*cell)(U row, U column, U *colour, W *buffer);   // buffer: 48 letters, colour preset to WHITE
  void (*extra)(U row, const Area *cell, U selected);    // logos, check marks; may be 0
} Table;
U     table(const Table *t, const Area *where);            // returns the number of column pages
#endif
