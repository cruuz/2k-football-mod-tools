#ifndef REST_PAGES_H
#define REST_PAGES_H
#include "../menu_look/menu.h"
#include "../menu_look/week.h"
#include "../menu_look/playoffs.h"
Text spelled(Text s);
void playoff_tree(U *menu), awards(U *menu), awards_keys(U *menu), customize_league(U *menu), controller_setup(U *menu), lineup(U *menu), rookie_card(U *menu), bracket(U *menu), chart_card(U *menu), books(U *menu), book_page(U *menu), credits(U *menu), coach_matchup(U *menu);
W *super_bowl(W *at), *upper(W *at, Text s, const W *end);
void big_mark(Text code, float x, float y, float h), big_logo(U team, float x, float y, float h), bowl_mark(float x, float y, float h);
#define GAME1(a, x) (((U (FAST *)(U))(a))(x))
U FAST season_count(U team, U what);      // career.c: wins (0), losses (1), ties (2) without the playoff games
#define GAME2(a, x, y) (((U (FAST *)(U, U))(a))(x, y))
float in_lines(float x, float y, float room, Text s, float h, U colour);      // career.c: broken into lines, returns where the next would stand
void versus_colours(const U *team, Sides *c);
void deep_sides(U away, U home, Sides *c);      // the ends of a strip in the clubs' deep colours
#endif
