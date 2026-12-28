// AUTO REORDER of the depth chart (reorder.c). Include menu.h first.
#ifndef REORDER_H
#define REORDER_H
enum { HIGHER_RATING, BETTER_FIT, STARTER_HURT, RESTS_STARTER, FILLS_GAP };                      // why
// chart 0 offense, 1 = 4-3, 2 = 3-4, 3 special teams; row as in the page's table 0xEE3000; rank 0 to 2; players, 0 = nobody.
// from, to: the two numbers that decided it. fit = 1: how well each man fits THIS place, fit = 0: overall. from = 0 when he can't play,
// both 0 for the long snapper: show no numbers.
typedef struct { unsigned char chart, row, rank, why; U was, now; unsigned char from, to, fit, pad; } Change;
U    reorder_plan(U team, Change *out, U room);          // writes nothing; returns how many changes there are, also beyond room
void reorder_apply(U team);                              // the same plan, through the page's own swap
void reorder_undo(U team);                               // exactly the order before the last apply
U    reorder_can_undo(U team);                           // 0 after any move in the club's list, for another club, or with nothing applied
#endif
