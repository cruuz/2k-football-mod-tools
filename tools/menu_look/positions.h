// THE list of position words. Every page takes them from here; tests/mod_editor/test_b82_position_words.py finds any other.
// Codes are the game's (player + 0x35). Our discs keep all linebackers at one position, so 10 and 11 say the same.
#ifndef POSITIONS_H
#define POSITIONS_H
#include "menu.h"
#define POSITIONS 17
//                                 0      1     2     3      4      5      6      7      8      9      10     11     12    13    14    15     16
#define POSITION_SHORT          {u"QB", u"K", u"P", u"WR", u"CB", u"FS", u"SS", u"RB", u"FB", u"TE", u"LB", u"LB", u"C", u"G", u"T", u"DT", u"EDGE"}
#define POSITION_LONG           {u"QUARTERBACK", u"KICKER", u"PUNTER", u"WIDE RECEIVER", u"CORNERBACK", u"FREE SAFETY", u"STRONG SAFETY", \
  u"RUNNING BACK", u"FULLBACK", u"TIGHT END", u"LINEBACKER", u"LINEBACKER", u"CENTER", u"GUARD", u"TACKLE", u"DEFENSIVE TACKLE", u"EDGE RUSHER"}
#define POSITION_MANY           {u"QUARTERBACKS", u"KICKERS", u"PUNTERS", u"WIDE RECEIVERS", u"CORNERBACKS", u"FREE SAFETIES", u"STRONG SAFETIES", \
  u"RUNNING BACKS", u"FULLBACKS", u"TIGHT ENDS", u"LINEBACKERS", u"LINEBACKERS", u"CENTERS", u"GUARDS", u"TACKLES", u"DEFENSIVE TACKLES", u"EDGE RUSHERS"}
#define POSITION_FEW            {u"QBS", u"KICKERS", u"PUNTERS", u"WRS", u"CBS", u"FS", u"SS", u"RBS", u"FBS", u"TES", u"LBS", u"LBS", u"CENTERS", \
  u"GUARDS", u"TACKLES", u"DTS", u"EDGES"}
__attribute__((unused)) static Text position_short(U code) { static const Text w[] = POSITION_SHORT; return code < POSITIONS ? w[code] : u""; }
__attribute__((unused)) static Text position_long(U code)  { static const Text w[] = POSITION_LONG;  return code < POSITIONS ? w[code] : u""; }
__attribute__((unused)) static Text position_many(U code)  { static const Text w[] = POSITION_MANY;  return code < POSITIONS ? w[code] : u""; }
__attribute__((unused)) static Text position_few(U code)   { static const Text w[] = POSITION_FEW;   return code < POSITIONS ? w[code] : u""; }
static inline U same_word(Text a, Text b) { while (*a && *a == *b) a++, b++; return *a == *b; }
// A short word of the game in full. Its own tables still know a few of the words of 2004.
__attribute__((unused)) static Text position_spelled(Text s) {
  static const Text brief[] = POSITION_SHORT, old[] = {u"HB", u"F/H", u"DE", u"OLB", u"ILB"};
  static const unsigned char now[] = {7, 8, 16, 10, 11};
  if (!s) return u"";
  for (U i = 0; i < POSITIONS; i++) if (same_word(s, brief[i])) return position_long(i);
  for (U i = 0; i < sizeof now; i++) if (same_word(s, old[i])) return position_long(now[i]);
  return s;
}
// The same, short: OLB reads LB. 0 = not one of the old words.
__attribute__((unused)) static Text position_renewed(Text s) {
  static const Text old[] = {u"HB", u"F/H", u"DE", u"OLB", u"ILB"};
  static const unsigned char now[] = {7, 8, 16, 10, 11};
  for (U i = 0; i < sizeof now; i++) if (same_word(s, old[i])) return position_short(now[i]);
  return 0;
}
// The places of the depth chart: the game's own record, wherever this disc keeps it (its reader 0x242C10 names the table), so X,
// Z, SAM, MIKE, WILL, NT and EDGE follow the disc. +0 short, +0xA long, +0x40 position (0xFE, 0xFD = returns), +0x44 side.
#define SLOT_RECORD(unit, slot) (V(0x242c13) + 0x48 * ((unit) * 11 + (slot)))
typedef struct { Text disc, brief, full; } SlotWord;
#define SLOT_WORDS {{u"LGUN", u"L GUNNER", 0}, {u"RGUN", u"R GUNNER", 0}, {u"NCB", u"NICKEL", u"NICKEL"}, {u"DCB", u"DIME", u"DIME"}, \
  {u"SLWR", u"SLOT", u"SLOT RECEIVER"}, {u"GAD", u"GADGET", 0}, {u"3DRB", u"3RD DOWN", 0}, {u"PWRB", u"POWER RB", 0}, {u"FB", 0, u"FULLBACK"}, \
  {u"KR", 0, u"KICK RETURNER"}, {u"PR", 0, u"PUNT RETURNER"}, \
  {u"LDT", 0, u"LEFT DEFENSIVE TACKLE"}, {u"RDT", 0, u"RIGHT DEFENSIVE TACKLE"}}
// The two ends of the 3-4 come from the tackles' list, so the disc's record says DT; on the field they are the ends.
#define END_OF_34(unit, slot) ((unit) == 2 && ((slot) == 0 || (slot) == 2))
__attribute__((unused)) static Text slot_short(U unit, U slot) {
  static const SlotWord w[] = SLOT_WORDS;
  Text s = (Text)SLOT_RECORD(unit, slot);
  if (END_OF_34(unit, slot)) return u"DE";
  for (U i = 0; i < sizeof w / sizeof *w; i++) if (w[i].brief && same_word(s, w[i].disc)) return w[i].brief;
  return s;
}
__attribute__((unused)) static Text slot_long(U unit, U slot) {
  static const SlotWord w[] = SLOT_WORDS;
  Text s = (Text)SLOT_RECORD(unit, slot);
  if (END_OF_34(unit, slot)) return slot ? u"RIGHT END" : u"LEFT END";
  for (U i = 0; i < sizeof w / sizeof *w; i++) if (w[i].full && same_word(s, w[i].disc)) return w[i].full;
  return (Text)((U)s + 10);
}
#endif
