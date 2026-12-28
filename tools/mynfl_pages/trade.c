// The offer on the Player Trade page as one box like the scorebar: the two clubs at the outer ends, each in its light,
// what they give between, the other club's interest in the middle. tools/roster_table calls it.
// Reads the game's trade record: three places for players and three for picks on each side. An empty place stays empty.
// The box goes from 24 left of the area to 24 right of it and takes the whole height, 196 and more.
#include "league.h"
#define EMPTY 0xff4a515a

static void label(float x, float y, U n, Text s) { W b[24]; put(put_number(b, n), s); text(x, y, b, 15, 0, OVER, LEFT); }
// The club's room once this offer is done, by the game's own steps for a trade (0x2BC710): a person's club is charged the
// bonus still open of the men it gives (0x13ED00), a man who comes brings his salary without the bonus (0x2BB360, here on
// a copy), and the salaries are added up anew (0xC3F00: 0xE6380 and the bonus' yearly part 0xE6020).
static int cost(U man) {
  U w = V(man + 0x24);
  return w & 15 ? ((int (FAST *)(U))0xe6380)(man) + ((int (FAST *)(U, U, U))0xe6020)(*(volatile W *)(man + 10), w >> 20 & 15, w >> 24 & 15) : 0;
}
int FAST room_after(U club, U out, U in);                       // seen from outside: the test asks it
int FAST room_after(U club, U out, U in) {
  int room = ((int (FAST *)(U, U, U))0x13eca0)(club, 1, 0) - (int)V(club + 0x124);
  U person = ((One)0x13ec30)(club), copy[21];
  for (U i = 0; i < 3; i++) {
    U gone = V(out + 4 * i), comes = V(in + 4 * i), at = 0x2bb360;
    if (gone) room += cost(gone) - (person ? (int)((One)0x13ed00)(gone) : 0);
    if (!comes) continue;
    for (U k = 0; k < 21; k++) copy[k] = V(comes + 4 * k);
    __asm__ volatile("call *%0" : "+b"(at) : "S"(copy) : "eax", "ecx", "edx", "memory", "cc");
    room -= cost((U)copy);
  }
  return room;
}

static void side_of(float x, float y0, float y1, U club, U players, U picks) {   // x = left end of 440
  W s[40];
  U men = 0, rounds_in = 0;
  float over = x + 326, pay = x + 440, y = y0 + 20, step = (y1 - y0 - 34 - 72) / 3;
  for (U i = 0; i < 3; i++) { men += V(players + 4 * i) != 0; rounds_in += (*(volatile W *)(picks + 2 * i) & 63) != 0; }
  label(x, y, men, u" OF 3 PLAYERS");
  text(over, y, u"OVR", 15, 0, OVER, RIGHT);
  text(pay, y, u"SALARY", 15, 0, OVER, RIGHT);
  y = y0 + 34 + step / 2;
  for (U i = 0; i < 3; i++, y += step) {
    U man = V(players + 4 * i), cell[11], n = 0;
    if (i) rule(x, pay, y - step / 2);
    if (!man) { text(x, y, u"PLAYER", 17, 0, EMPTY, LEFT); continue; }
    for (Text a = (Text)V(man + 0x10); a && *a && n < 16; ) s[n++] = *a++;
    s[n++] = ' '; s[n] = 0;
    put(s + n, (Text)V(man + 0x14));
    // The room before his position and his rating. A long name gets smaller, then the first name is an initial; only what is too
    // long even then is drawn narrower.
    Text at = spot(B(man + 0x35));
    float h = 19, room = over - x - text_width(u"00", 20) - text_width(at, 15) - 26;
    while (h > 16 && text_width(s, h) > room) h -= 1;
    if (text_width(s, h) > room) { s[1] = '.'; s[2] = ' '; put(s + 3, (Text)V(man + 0x14)); for (h = 19; h > 16 && text_width(s, h) > room; ) h -= 1; }
    float w = text(x, y, s, h, room, NOW, LEFT);
    text(x + (w < room ? w : room) + 12, y, at, 15, 0, OVER, LEFT);
    number(over, y, shown_overall(man), 20, NOW, RIGHT);
    text(pay, y, (Text)((Three)V(0x540c58 + 8))(man, club, (U)cell), 19, 0, NORMAL, RIGHT);
  }
  y = y1 - 52;
  rule(x, pay, y - 18);
  label(x, y, rounds_in, u" OF 3 PICKS");
  for (U i = 0; i < 3; i++) {
    U word = *(volatile W *)(picks + 2 * i);
    float at = x + 148 * i;
    if (!(word & 63)) { text(at, y + 29, u"PICK", 17, 0, EMPTY, LEFT); continue; }
    W *e = put_number(put(s, word & 0xf000 ? u"NEXT R" : u"ROUND "), word & 63);
    if (PHASE - 1 < 6 && !(word & 0xf000)) { put(put_number(put(s, u"R"), word & 63), u", PICK "); for (e = s; *e; e++) {} put_number(e, (word >> 6 & 63) + 1); }
    text(at, y + 29, s, 17, 0, NOW, LEFT);
  }
}
void trade_offer(const Area *a, U club_shown) {
  U record = 0xe3c27c + 0x3c * B(0xcb8c61), one = V(record + 8), two = V(record + 0x20);
  // The person's own club stands on the left. Two persons trading: the club whose turn it is.
  U own = one == CLUB || (!one && two != CLUB) ? 1 : two == CLUB ? 0 : ((One)0xc4d50)(one) != 0;
  U side[] = {own ? record + 8 : record + 0x20, own ? record + 0x20 : record + 8};
  // The box stands from the start. A half without a man yet: our club, and the club whose men are in sight.
  U who[] = {V(side[0]), V(side[1])};
  if (!who[0]) who[0] = CLUB;
  if (!who[1] && club_shown != who[0]) who[1] = club_shown;
  float mid = (a->x0 + a->x1) / 2, x0 = a->x0 - 24, x1 = a->x1 + 24, y0 = a->y0, y1 = a->y1;
  W s[24];
  Sides pair;
  sides(who[0], who[1], &pair);
  glass(x0, y0, x1, y1, pair.wing[0], pair.wing[1]);
  for (int i = 0; i < 2; i++) {
    float x = i ? x1 - 100 : x0 + 100;
    U club = who[i];
    if (club) logo(club, x, y0 + 62, 100);
    text(x, y1 - 72, i ? u"YOU GET" : u"YOU GIVE", 19, 0, NOW, MIDDLE);
    if (club) {
      int room = room_after(club, side[i] + 4, side[!i] + 4);
      s[0] = '-';
      MONEY(room < 0 ? -room : room, s + (room < 0));
      text(x, y1 - 46, u"CAP AFTER", 14, 0, OVER, MIDDLE);
      text(x, y1 - 22, s, 19, 0, room < 0 ? 0xffff5a4d : NOW, MIDDLE);
    }
    side_of(i ? x1 - 200 - 440 : x0 + 200, y0, y1, club, side[i] + 4, side[i] + 16);
  }
  holder_in(mid, y0 + 1, 176, 38, pair.plate[1], u"OFFER", 18);
  // The other club's interest as the old page told it: the word and a level, nothing about where it would accept.
  float v = ((float (FAST *)(U, U))0x2bb760)(record, 0), y = (y0 + y1) / 2 + 20;
  v = v < 0 ? 0 : v > 1 ? 1 : v;
  text(mid, y - 18, u"INTEREST", 18, 0, NORMAL, MIDDLE);
  plate(mid - 80, y + 6, mid + 80, y + 24, 9, 0xff2a2e34);
  if (v > .06f) plate(mid - 80, y + 6, mid - 80 + 160 * v, y + 24, 9, 0xfffafafa);
}
