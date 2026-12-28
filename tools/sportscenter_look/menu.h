/* What tools/player_card/player.c wants from the menus' header. */
typedef unsigned U;
typedef unsigned short W;
#ifndef STD                                                                 /* game.h has a Text of its own */
typedef const W *Text;
#endif
#define FAST __attribute__((fastcall))
#define V(a) (*(volatile U *)(a))
typedef struct { float x0, y0, x1, y1; } Area;
extern const float page_w;
