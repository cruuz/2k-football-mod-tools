// The mark of a historic team, for every page that shows the team before a game. LOGOS has one mark for each uniform of a club, and a
// historic team takes that of its own uniform, for its name is of that year too. Washington's old mark stands in place 10 (its others
// are today's W without the option). The Saints keep today's: their old lily is dark on dark.
// Two are not readable as they are: readable.h.
#include "readable.h"
#define MARK_OF(group, name) (((U (FAST *)(Text, U, Text))0x449e0)(group, 0x52545854, name))
#define MARK_IN(group, name) (((U (FAST *)(Text, U, Text))0x42ff0)(group, 0x52545854, name))
// 1 = this team has a mark of its own; *picture = the mark, 0 while it is on its way.
static U own_mark(Text group, U team, U *picture) {
  W name[24];
  U club = art_code(team), style = club == 29 ? 10 : *(const volatile unsigned char *)(team + 0x192);
  if (V(team + 0x128) != 4 || !V(team + 0x10c) || club > 31 || club == 17) return 0;
  put_number(put(put(put(name, u"logo_"), (Text)V(team + 0x10c)), u"_"), (int)style);
  if (!MARK_IN(group, name)) return 0;
  *picture = MARK_OF(group, name);
  if (*picture) readable(*picture, club == 18 && 0x4c >> style & 1 ? WHITE_MARK : club == 14 && style == 14 ? ANCHOR_MARK : 0);
  return 1;
}
