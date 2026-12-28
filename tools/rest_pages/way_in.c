// The way to the Playoff Tree. The game never had one: nothing in it names that page. While the field is known, X on the
// Playoff Picture opens it and B leads back. From the Super Bowl's week on the game hides the Playoff Picture's row on
// ESPN.com; the tree takes that place, up to the change of year.
#include "rest.h"
#define TREE 0x589ad8
#define STAGE() (((U (*)(void))0xc4bb0)())                    // 9 = the playoffs
typedef struct { U kind; Text name; U page, rest[8]; U (FAST *shown)(U *, U *); U last; } MenuRow;
typedef struct { U kind; void (FAST *call)(U *); U rest[7]; } Action;

static void FAST tree_button(U *menu) {
  U *place = (U *)((U (FAST *)(U *))0x6e2d0)(menu), now = STAGE() == 9;
  place[0x5ac / 4 + B_X] = now ? (U)u"Playoff Tree" : 0;
  if (!now) return;
  for (U pad = 0; pad < 8; pad++)
    if (GAME1(0x709b0, pad) && ((U (FAST *)(U *, U, U))0xf3780)(menu, pad, 0) & 0x400) { ((void (FAST *)(U *, U))0x6e390)(menu, TREE); return; }
}
// What the page does every picture: its own first action, then ours.
const Action tree_actions[] = {{1, (void (FAST *)(U *))0xf32c0, {0}}, {1, tree_button, {0}}, {0, 0, {0}}};

static const MenuRow tree_entry = {0, u"Playoff Tree", TREE, {0}, 0, 0};
// Stands where the game's row function (0x2C28D0) hides the row. Row = the menu's copy: +4 its definition, +8 hidden, +0x28 the name.
void FAST tree_row(U *row) {
  U now = STAGE() == 9;
  row[2] = !now;
  if (now) { row[1] = (U)&tree_entry; row[10] = (U)tree_entry.name; }
}
