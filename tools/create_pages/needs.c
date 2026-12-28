// The five player tables of Create Team, Team Needs, the combine and the free agents' wire. They need nothing of their
// own: the core's large class draws them with the game's rows, columns, sorting and buttons. For the common own_page().
#include "create.h"
U create_table(U descriptor, Page *p) {
  switch (descriptor) {
    case 0x571E58: p->title = u"CREATE TEAM"; p->sub = u"CHOOSE PLAYERS"; return 1;
    case 0x582EA0: case 0x583040: case 0x583230: case 0x583470: return 1;
  }
  return 0;
}
