// Offer Contract and Sign Contract: the four terms on the left, on the right how he likes them, what each year costs, who else
// wants him. The offer itself is the game's own record (0xCB8C34); its own buttons change it (0x3479A0, 0x347A60, 0x347B00).
#include "league.h"
#define OFFER V(0xcb8c34)                          // man, club, bonus in tenths, patience, years, total / 10, kind, payment plan
#define CHOSEN V(0xcb8c40)
#define INTEREST V(0xcb8c38)                       // 0 to 99, worked out by the game after every change (0x347210)
extern const unsigned season_base;
typedef struct { U man, record, rested, rivals[3], armed; } Deal;
Deal deal;                                          // the best three offers for this man; looking through all hundred takes 3 ms
static Text plan(U i) {
  static const Text names[] = {u"FRONT LOADED", u"DESCENDING", u"BALANCED", u"MIDDLE LOADED", u"EDGE LOADED", u"UP AND DOWN", u"ASCENDING", u"BACK LOADED"};
  return names[i & 7];
}
static void dollars(W *s, int v) { s[0] = '$'; if (v) MONEY(v, s + 1); else put(s + 1, u"0"); }
static void years_word(W *s, U n) { put(put_number(s, n), n == 1 ? u" YEAR" : u" YEARS"); }
static void bonus_word(W *s, U tenths) { if (tenths) put(put_number(s, tenths * 10), u"%"); else put(s, u"NONE"); }
extern Text group(U code);
// What our own men at his position are paid, best first.
static void beside_him(U club, U man, float a, float z, float y0, float y1) {
  U best[8] = {0}, code = B(man + 0x35) < 17 ? B(man + 0x35) : 0, fit = (U)((y1 - y0 - 66) / 46);
  if (fit > 8) fit = 8;
  for (U k = 0; k < B(club + 0x11c); k++) {
    U p = V(club + 4 * k), at = 8;
    if (!p || p == man || B(p + 0x35) != code) continue;
    for (; at && (!best[at - 1] || shown_overall(p) > shown_overall(best[at - 1])); at--) if (at < 8) best[at] = best[at - 1];
    if (at < 8) best[at] = p;
  }
  W s[48];
  pane(y0, y1, 0, 0);
  put(put(s, u"OUR "), group(code));
  if (text_width(s, 20) > z - a - 290) put(s, group(code));    // DEFENSIVE TACKLES alone fill the line
  float y = y0 + 32;
  heading(a, z, y, s);
  text(z - 150, y, u"OVERALL", 18, 0, OVER, RIGHT);
  text(z, y, u"SALARY", 18, 0, OVER, RIGHT);
  heads_line(a, z, y + 20);
  y += 26;
  if (!best[0]) text(a, y + 26, u"NOBODY ELSE", 20, 0, NORMAL, LEFT);
  for (U i = 0; i < fit && best[i]; i++, y += 46) {
    if (i) rule(a, z, y);
    text(a, y + 23, (Text)((One)0x145be0)(best[i]), 20, 290, NORMAL, LEFT);
    number(z - 150, y + 23, shown_overall(best[i]), 22, NORMAL, RIGHT);
    dollars(s, ((One)0xe6380)(best[i]));
    text(z, y + 23, s, 20, 0, NORMAL, RIGHT);
  }
}
// What the club really has left once he has signed: his old cost of this year goes, the bonus still owed to him stays as dead
// money (0x13ED30), the new first year comes. Seen in the running game on 12/24: Purdy and Bosa signed again, payroll read after.
int costs(U man, U year);                                      // cap.c
#define BAD 0xffff5a4d
#define SIGNED_HERE(o) ((V((o) + 8) >> 26 & 7) - 1 < 2 && V(V(o) + 0x24) & 15)
static int first_year(U o) {
  U word = V(o + 8), bonus = word & 255, years = B(o + 10) ? B(o + 10) : 1, amount = *(volatile W *)(o + 12);
  return (int)((Three)0xe6020)(amount, bonus, years) + (int)((U (FAST *)(U, U, U, U, U))0xe6040)(amount, word >> 29, bonus, 0, years);
}
int room_after(U o, int room) {
  U man = V(o);
  return room - first_year(o) + (SIGNED_HERE(o) ? costs(man, 0) - (int)((One)0x13ed00)(man) : 0);
}
// The game's own sum when it says yes or no (0x323D80) is kinder: it takes off all years of his old deal, not only this one.
static int game_allows(U o, int room) {
  U man = V(o);
  return room - first_year(o) + (SIGNED_HERE(o) ? (int)((One)0xe5fe0)(man) - (int)((One)0x13ed00)(man) : 0) >= 0;
}
// The line under a sum below zero, before he presses A. The game lets the club sign its own players over the cap and stops it at the
// start of the season; what it refuses at once (around the draft and in preseason only its own players' deals) is said as well.
Text cap_warning(U o, int room) {
  U phase = V(0xe576a4);
  if (!game_allows(o, room) && (SIGNED_HERE(o) || (phase != 6 && phase != 7))) return u"NOT ENOUGH CAP ROOM FOR THIS OFFER";
  if (room_after(o, room) >= 0) return 0;
  return phase < 8 ? u"OVER THE CAP: MAKE ROOM BEFORE THE SEASON" : u"YOUR TEAM WILL BE OVER THE CAP";
}
static void contract(U *menu) {
  static const Text names[] = {u"TOTAL VALUE", u"PAYMENT PLAN", u"SIGNING BONUS", u"YEARS"};
  U o = OFFER, man = o ? V(o) : 0, club = o ? V(o + 4) : 0;
  if (!man || !club) return;
  U word = V(o + 8), bonus = word & 255, years = B(o + 10), kind = word >> 26 & 7, form = word >> 29, amount = *(volatile W *)(o + 12);
  U hopes = 0, wants[4] = {0};
  W s[80], other[80], *e;
  ((void (FAST *)(U, U *, U *, U *, U *))0x3235f0)(o, &hopes, wants, wants + 2, wants + 1);
  wants[3] = hopes;
  Page p = {V((U)menu + 8 * V((U)menu + 0x100)) == 0x557b2c ? u"SIGN CONTRACT" : u"OFFER CONTRACT", club, 0, 0, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_OWN_LIST | PAGE_TICKER, NICK(club), 0, 0};
  int cap = ((int (FAST *)(U, U, U))0x13eca0)(club, 1, 0), room = cap - (int)V(club + 0x124);
  put(s, room < 0 ? u"OVER THE CAP " : u"CAP ROOM ");
  for (e = s; *e; e++) ;
  dollars(e, room < 0 ? -room : room);
  p.fact = s;
  Body b = page(menu, &p);
  // The man himself.
  float x0 = b.list.x0, x1 = b.list.x1, l = x0 + 24, r = x1 - 24, end = b.list.y1;
  Area face = {x0 + 20, 118, x0 + 232, 330};
  glass(x0, 110, x1, 332, wing_colour(club), 0);
  face_or_logo(&face, man, club);
  text(x0 + 256, 164, (Text)((One)0x145be0)(man), 36, r - x0 - (shown_overall(man) > 99 ? 432 : 396), NOW, LEFT);
  U pro = V(man + 0x24) >> 8 & 31;
  e = put(put(other, spot(B(man + 0x35))), u", ");
  if (pro == 1) put(e, u"ROOKIE"); else put(put_number(e, pro), u" YEARS IN THE LEAGUE");
  text(x0 + 256, 222, other, 22, r - x0 - 390, NORMAL, LEFT);
  U left = V(man + 0x24) & 15;
  if (left && kind != 4) {
    e = put(other, u"NOW ");
    dollars(e, ((One)0xe5fe0)(man));
    for (; *e; e++) ;
    put(put_number(put(e, u", "), left), left == 1 ? u" YEAR LEFT" : u" YEARS LEFT");
    text(x0 + 256, 268, other, 20, r - x0 - 390, OVER, LEFT);
  }
  number(r, 176, shown_overall(man), 60, NOW, RIGHT);
  text(r, 226, u"OVERALL", 18, 0, OVER, RIGHT);
  // What we offer, and what he asks for beside it.
  glass(x0, 344, x1, end, 0, 0);
  float asks = r, ours = x1 - 316, y = 398, step = (end - 6 - y) / 4;
  text(l, 374, u"YOUR OFFER", 18, 0, OVER, LEFT);
  text(asks, 374, u"HE ASKS FOR", 18, 0, OVER, RIGHT);
  heads_line(l, r, 392);
  for (U i = 0; i < 4; i++, y += step) {
    U on = i == CHOSEN;
    Row look = row(x0 + 6, x1 - 6, y, y + step, ROW_COMING, on);
    float m = y + step / 2;
    if (i == 0) { dollars(s, amount * 10); dollars(other, wants[0]); }
    else if (i == 1) { put(s, plan(form)); put(other, plan(wants[1])); }
    else if (i == 2) { bonus_word(s, bonus); bonus_word(other, wants[2]); }
    else { years_word(s, years); years_word(other, wants[3]); }
    text(l + 6, m, names[i], 21, 250, look.soft, LEFT);
    float w = text(i == 2 && bonus ? ours - 8 : ours, m, s, 28, 214, look.text, RIGHT);
    if (on) { arrow(ours - w - 20, m, -1, 0, look.text); arrow(ours + 20, m, 1, 0, look.text); }
    text(i == 2 && wants[2] ? asks - 8 : asks, m, other, 20, 216, look.soft, RIGHT);
  }
  if (b.panel.x1 > b.panel.x0) {
    float a = PANE_X0 + 28, z = PANE_X1 - 28;
    // The old bar's own place: it glides after his interest, 30 points a second (0x34728E keeps it as seconds, 3.3 = full).
    float like = ((volatile float *)0xcb8c48)[0] * 30;
    if (!(like > 0)) like = 0;
    if (like > 99) like = 99;
    pane(110, 252, 0, 0);
    heading(a, z, 144, u"HIS INTEREST");
    plate(a, 178, z, 200, 11, 0xff2a2d33);
    if (like > 3) plate(a, 178, a + (z - a) * like / 99, 200, 11, wing_colour(club));
    text(a, 226, u"NO", 18, 0, OVER, LEFT);
    text(z, 226, u"YES", 18, 0, OVER, RIGHT);
    // Every year with the game's own split of the money. Season 0 of a league is 2026 on our discs.
    U others = kind == 4, *rivals = deal.rivals;
    if (others && (deal.man != man || deal.record != o || !deal.rested--)) {
      deal.man = man; deal.record = o; deal.rested = 60;
      ((void (FAST *)(U, U *, U))0x323cd0)(man, rivals, 0);
    }
    float limit = others ? 648 : end, low = limit, tight, foot = cap_warning(o, room) ? 90 : 58;
    tight = 320 + 48 * (years ? years : 1) + foot + 4;
    if (limit - tight - 12 > 156) { low = tight; beside_him(club, man, a, z, low + 12, limit); }
    pane(264, low, 0, 0);
    heading(a, z, 296, u"COST");
    text(z - 340, 296, u"SALARY", 18, 0, OVER, RIGHT);
    text(z - 170, 296, u"BONUS", 18, 0, OVER, RIGHT);
    text(z, 296, u"TOTAL", 18, 0, OVER, RIGHT);
    heads_line(a, z, 316);
    float base = low - foot, pitch = (base - 326) / 7;           // the last line: what stays of the cap in the first year
    if (pitch > 60) pitch = 60;
    if (low < limit) pitch = 48;
    y = 320;
    U part = ((U (FAST *)(U, U, U))0xe6020)(amount, bonus, years ? years : 1);
    int rest = room_after(o, room);
    heads_line(a, z, base);
    Text warn = cap_warning(o, room);
    text(a, base + 29, u"CAP ROOM AFTER THIS", 20, 0, rest < 0 ? BAD : NORMAL, LEFT);
    if (rest < 0) s[0] = '-', dollars(s + 1, -rest); else dollars(s, rest);
    text(z, base + 29, s, 24, 0, rest < 0 ? BAD : NOW, RIGHT);
    if (warn) text(a, base + 62, warn, 18, z - a, BAD, LEFT);
    for (U i = 0; i < years && i < 7; i++, y += pitch) {
      U pay = ((U (FAST *)(U, U, U, U, U))0xe6040)(amount, form, bonus, i, years);
      float m = y + pitch / 2;
      if (i) rule(a, z, y);
      number(a, m, season_base + V(0xe576b8) + i, 22, OVER, LEFT);
      dollars(s, pay); text(z - 340, m, s, 20, 0, NORMAL, RIGHT);
      dollars(s, part); text(z - 170, m, s, 20, 0, NORMAL, RIGHT);
      dollars(s, pay + part); text(z, m, s, 22, 0, NOW, RIGHT);
    }
    if (others) {
      pane(660, end, 0, 0);
      heading(a, z, 690, u"OFFERS ON THE TABLE");
      y = 712;
      if (!rivals[0]) text(a, 760, u"NOBODY HAS MADE AN OFFER", 20, z - a, NORMAL, LEFT);
      for (U i = 0; i < 3 && rivals[i]; i++, y += 40) {
        U c = V(rivals[i] + 4);
        if (i) rule(a, z, y);
        logo(c, a + 18, y + 20, 32);
        text(a + 48, y + 20, NICK(c), 20, 230, c == club ? NOW : NORMAL, LEFT);
        dollars(s, *(volatile W *)(rivals[i] + 12) * 10);
        for (e = s; *e; e++) ;
        years_word(put(e, u", "), B(rivals[i] + 10));
        text(z, y + 20, s, 20, 0, c == club ? NOW : NORMAL, RIGHT);
      }
    }
  }
  // What the buttons do here, by the game's own handlers (0x347B00, 0x3478A0, 0x347900, 0x347990) and contract_page below.
  prompt(B_A, u"SEND OFFER");
  prompt(B_PAD, u"CHANGE");
  prompt(B_RT, u"MATCH HIS TERMS");
  prompt(B_LT, u"HOLD: FASTER");
  prompt(B_RIGHT_CLICK, u"CAP MANAGEMENT"); prompt(B_LINK, u"");      // the same click; the game's own word for it was Financials
  prompt(B_START, u""); prompt(B_Y, u""); prompt(B_X, u"");
  prompt(B_B, u"BACK");
  page_end();
}
// In the old page A lowered the value and Y raised it. Now A sends the offer the way START does (message 0xB, which asks
// "Make Offer?" or shows his answer), Y does nothing, and only left and right change a value.
#define PRESSED(c) V(0xb37a78 + 0x244 * (c))
#define REPEATED(c) V(0xb37a7c + 0x244 * (c))
#define HELD(c) V(0xb37a88 + 0x244 * (c))
enum { A_AND_Y = 0x900, BUTTON_A = 0x100 };
void FAST contract_tick(U menu) {                              // instead of 0x347B00 in both pages' lists: the same, blind for A and Y
  U was[16];
  for (int c = 0; c < 8; c++) {
    was[c] = PRESSED(c); was[c + 8] = REPEATED(c);
    PRESSED(c) &= ~A_AND_Y; REPEATED(c) &= ~A_AND_Y;
  }
  ((void (FAST *)(U))0x347b00)(menu);
  for (int c = 0; c < 8; c++) PRESSED(c) = was[c], REPEATED(c) = was[c + 8];
}
// A counts once it has been up on this page: not the press that opened the page or closed the answer.
static void released(void) {
  U held = 0;
  for (int c = 0; c < 8; c++) held |= HELD(c);
  if (!(held & BUTTON_A)) deal.armed = 1;
}
U FAST contract_page(U *menu, U msg) {
  if (msg == 1 || msg == 3) deal.armed = 0;
  if (msg == 7) released();
  if (msg == 12) {
    if (!deal.armed) return 1;
    deal.armed = 0;
    for (U c = 0; c < 8; c++) if (HELD(c) & BUTTON_A) ((void (FAST *)(U, U, U))0x70a50)(c, 0, BUTTON_A);      // used up, as START is
    ((U (FAST *)(U *, U, U))0x6e4e0)(menu, 0, 11);
    ((void (FAST *)(U))0x14d390)(0xe6bb54);                    // its sound
    return 1;
  }
  if (msg == 7) { ((Pair)0x14d310)((U)menu, msg); contract(menu); return 1; }
  if (msg == 8) return 1;
  return ((Pair)0xf3da0)((U)menu, msg);
}
