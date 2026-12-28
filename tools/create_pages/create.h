// Create Player, Edit Player and the MyCareer creator in the look of the full screen menus.
// The pages keep their own input and data; they fill a View and one drawer makes the picture. Measures: menu.h.
#ifndef CREATE_PAGES_H
#define CREATE_PAGES_H
#include "../menu_look/menu.h"
#include "view.h"
#define SX (640.f / page_w)                    // our picture in the units of the menus' camera, which shows 448 lines
#define SY (448.f / 960)
void big_mark(Text number, float x, float y, float size, U tint);
Body choices(U *menu, Text title, Text sub, U team);          // the page with the glass of the choices on the left
void hero_card(U team, float mark_size, Text held, Text white);   // the card on the right: club light, mark, holder, capsule
void tabs(const View *v);
void who(const View *v, float y);
void create_page(U *menu, const View *v);
extern const Area create_player;           // where the live player stands; the page draws nothing over it but the bars
#endif
