// The next opponent and all 32 clubs' units, worked out by hub.c over sixteen pictures; week.c adds the groups of one unit.
#pragma once
#include "league.h"
typedef struct { U club, done, turn, kind, best[7], out[4], outs; short rate[32][8]; } Scout;    // rate: four units, then four groups; kind: whose groups + 1
extern Scout scout;
void look_at(U them);
U    unit_place(U club, U u);                      // 1 to 32, 0 = not known yet; u 4 to 7 = a group
W   *place_word(W *at, U n);
U    next_game(U me, U *g);
Text name_of(U p, W *to);
void group_rates(U club, U kind, short *to);
static void scout_for(U kind) { if (scout.kind != kind) { scout.kind = kind; scout.done = scout.turn = 0; } }
