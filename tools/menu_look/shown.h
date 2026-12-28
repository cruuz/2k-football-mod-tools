// What a menu page SHOWS of a player: his numbers without the injury, and the injury beside them. The game itself (computer
// clubs, trades, depth charts, games) keeps its own hurt numbers. Nothing here writes to a player's record.
#ifndef SHOWN_H
#define SHOWN_H
#include "menu.h"
// Ratings in the order of the game's own column records (0x541288 + 0xB0 * rating: +0x70 short name, +0x88 long name).
enum { R_SPD, R_AGL, R_STR, R_JMP, R_PST, R_STM, R_AGG, R_CON, R_KPW, R_KST, R_DUR, R_CVR, R_RRT, R_TKL, R_BTK, R_PAC, R_PRC,
       R_CAT, R_RBK, R_PBK, R_SEC, R_PRS, R_RCO, R_KAC, R_LDR, R_COM, R_SCR, R_COUNT };
int  shown_overall(U player);              // the game's own overall (0xE6660), asked for the healthy man
int  shown_rating(U player, U rating);     // R_SPD ... the full rating
int  overall_now(U player);                // the game's number today, lower while he is hurt
U    hurt(U player);                       // 1 = he has an injury
U    can_play_hurt(U player);              // 1 = hurt, but not listed as out
U    weeks_out(U player);
Text injury_name(U player);                // "broken wrist"; only for a hurt man
void hurt_cross(float x, float y);         // small red cross, middle at x, y; 14 wide
#endif
