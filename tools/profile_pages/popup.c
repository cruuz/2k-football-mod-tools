// The box that slides in when a VIP reached something (0x24AC10 drew it): the game's own words, time and way in and out.
// Its text (0xAC5E34) is put together by 0x10F440 and 0x10F1B0; 0xAC5E20 goes from 0 to 0xAC5E24 while it slides in.
#include "shapes.h"
#define TEXT ((Text)0xac5e34)
#define F(a) (*(volatile float *)(a))

static int find(Text s, Text what) {
  for (int i = 0; s[i]; i++) {
    int k = 0;
    while (what[k] && s[i + k] == what[k]) k++;
    if (!what[k]) return i;
  }
  return -1;
}
void popup(void) {
  U step = V(0xac5ae4);
  float full = F(0xac5e24), part = full > 0 ? inside(F(0xac5e20) / full, 0, 1) : 1;
  char room[0x2c0];
  U before = ((U)room + 15) & ~15u;
  if (step < 2 || !(V(0xac5ae0) & 1) || part <= 0 || !TEXT[0]) return;
  ((void (FAST *)(U))0x2ad80)(before);
  whole_picture();
  U was = in_front(2);
  int all = 0, got = find(TEXT, u" You got "), later = find(TEXT, u" Crib Credits will be added"), earned = find(TEXT, u" has earned "), fresh = find(TEXT, u", new trophies: ");
  while (TEXT[all]) all++;
  float wide = 760, high = 176, x = page_w - part * (wide + 72), y = 116, r = x + wide;
  plate(x, y, r, y + high, 8, 0xff0b0c0e);       // nothing of the page shines through
  glass(x, y, r, y + high, ESPN_RED, 0);
  holder_in(x + wide / 2, y + 1, 230, 38, ESPN_RED, u"TROPHY ROOM", 18);
  // at the end of a game: a line for every VIP, "NAME, new trophies: 3", or where the shop is open "NAME has earned 120 Crib Credits"
  if (earned >= 0 || fresh >= 0) {
    int at = 0, n = 0;
    float row = 36;
    while (at < all && n < 3) {
      int e = at;
      while (e < all && TEXT[e] != '\n') e++;
      W line[96];
      int k = 0, cut = -1;
      for (int i = at; i < e && k < 95; i++) line[k++] = TEXT[i];
      line[k] = 0;
      cut = find(line, fresh >= 0 ? u", new trophies: " : u" has earned ");
      if (cut >= 0) {
        int v = 0, i = cut + (fresh >= 0 ? 16 : 12);
        while (line[i] >= '0' && line[i] <= '9') v = v * 10 + line[i++] - '0';
        line[cut] = 0;
        text(x + 36, y + 66 + row * n, line, 24, 380, NOW, LEFT);
        W more[16];
        put_number(fresh >= 0 ? more : put(more, u"+"), v);
        text(fresh >= 0 ? r - 214 : r - 170, y + 66 + row * n, more, 28, 130, NOW, RIGHT);
        text(fresh >= 0 ? r - 202 : r - 158, y + 67 + row * n, fresh < 0 ? u"CREDITS" : v == 1 ? u"NEW TROPHY" : u"NEW TROPHIES", 18, 180, NORMAL, LEFT);
        n++;
      }
      at = e + 1;
    }
  } else {
    int end = got >= 0 ? got : later >= 0 ? later : all;
    float side = got >= 0 || later >= 0 ? 210 : 0;
    W one[128];
    int n = 0;
    // one line stands in the middle, two share the box
    for (; n < end && n < 127; n++) one[n] = TEXT[n];
    one[n] = 0;
    float left = find(one, u"NFL Moment") >= 0 ? 118 : 36, space = wide - left - 36 - side, length = text_width(one, 26);
    if (left > 36) shield(x + 68, y + 108, 92);
    if (length <= space) lines(x + left, y + 104, 0, TEXT, end, 26, space, NOW, 1);
    else if (length <= 1.6f * space) lines(x + left, y + 84, 40, TEXT, end, 26, space, NOW, 2);
    else lines(x + left, y + 72, 34, TEXT, end, 22, space, NOW, 3);
    if (side) {
      fill(r - side - 2, y + 58, r - side, y + high - 26, 0x60c8ccd2, 0x60c8ccd2);
      if (got >= 0) {
        int v = 0, i = got + 9;
        while (TEXT[i] >= '0' && TEXT[i] <= '9') v = v * 10 + TEXT[i++] - '0';
        put_number(put(one, u"+"), v);
        text(r - side / 2, y + 90, one, 44, side - 40, NOW, MIDDLE);
        text(r - side / 2, y + 136, u"CREDITS", 19, side - 40, NORMAL, MIDDLE);
      } else {
        text(r - side / 2, y + 90, u"CREDITS", 24, side - 40, NOW, MIDDLE);
        text(r - side / 2, y + 128, u"AFTER THE GAME", 17, side - 40, NORMAL, MIDDLE);
      }
    }
  }
  in_front(was);
  ((void (FAST *)(U))0x2ac80)(before);
}
