/* Shared by the show's pages.  A material's name says what it shows, a letter and a number (nfl2k5_sportscenter_look.py):
   C a club's colour, G its light on the scorebar, H its holder there, V W the same where club 1 visits club 0 (two colours too close: one takes its second), L its logo (256 pixels), P a portrait, F the logo or, where no club is, the portrait, M a mark on the row the show talks about. */
#include "game.h"
typedef struct {
    Club *(FAST *club)(int);
    Player *(FAST *man)(int);
} Cast;
/* What stays the same as long as the show runs, asked once: walks through schedule and rosters are too slow for every picture.
   Emptied when the show begins (step.c).  The week + 1, then the box scores (box.c). */
#define KEPT ((U *)0xC39CC8)
#define KEPT_WORDS 64
int week_now(void);
int FAST season_count(Club *of, int what);
extern const B bands[32][3];
int STD dress(Card *card, float passed, const Cast *cast);                  /* every frame: the pictures and colours; answers how many
                                                                               pictures are still on their way.  passed < 0: only asks for them */
void STD turn(Card **at, float passed, const Cast *cast);                   /* the same for a page whose time stands behind its card */
void FAST round_of(int week);                                               /* writes "Week 4", "Wild Card", "Preseason 1" */
#define PRESEASON (phase() == 7)
#define PRESEASON_WEEKS (*AT(0x5151B4, B *))                                /* the game's own table of stages: 5, with the league's calendar of today 4 */
#define preseason_week(row) ((row) + (games(0) != 1))                       /* 0: the Hall of Fame game, alone in the first row (as tools/menu_look/week.h) */
const W *FAST role(Player *man);                                            /* his position in words */
void FAST write(Card *card, const U *ids, int count, void (FAST *fill)(int));   /* draws the scene and its texts; without ids: its texts
                                                                               are numbered from OWN on */
#define OWN 0x220
#define LAST_WEEK (*AT(0x264233, B *))                                      /* the season's last: 17 where seven clubs of a conference go on, else 16 */
#define MARK(club, at) (*((B *)(club) + 0x1EA + (at)))                      /* clinched: a place, the division, a free round, home field */
void FAST show(Material *it, const W *from, const W *name);
void FAST full_name(Player *man);
const W *FAST round_name(int at);
void STD say(const void *form, U a, U b, U c);                              /* the game's own form, or one of ours with one byte a letter */
#define HELMET(away) ((away) ? AT(0xE6BDA4, W *) : AT(0xE6BD70, W *))             /* the game's own "helm_a%s_%1d", "helm_h%s_%1d" */
void thousands(void);                                                       /* "3766 ..." in words becomes "3,766 ..." */
extern W words[256];                                                        /* what fill writes */
#define MARKED (*AT(0xC39EC4, int *))                                       /* that row, behind the words */
#define FRESH (*AT(0xC39EB4, int *))                                        /* 1: a new place of the show, 2: its first pictures are on their way */
#define FRESH_FOR (*AT(0xC39EB0, float *))
#define NO_PHOTO 7100                                                       /* the build's card of a man without an accurate photo */
#define PICTURED(man, wanted) ((wanted) && pictured(man))
int FAST photo(Player *man);                                                /* he has one */
int FAST pictured(Player *man);                                             /* and it is there */

/* man.c: the live player; two slots, one shown */
void STD man_wanted(Player *man, Club *club, int now);
int STD man_step(float passed);
void STD man_draw(float middle, float foot, float height, const float *cut);
void man_stop(void);

/* step.c, the running order: 1 or more as long as pictures are on their way */
int STD want(const W *from, const W *form, U a, U b);
int FAST want_man(Player *man, Club *club);
int FAST award_ahead(int award);
int FAST box_ahead(int game);
