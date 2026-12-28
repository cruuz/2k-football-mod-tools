/* The game's own routines that the show's pages use (ESPN NFL 2K5, default.xbe). */
typedef unsigned short W;
typedef unsigned char B;
typedef unsigned U;
#define FAST __attribute__((fastcall))
#define PLACE(name) __attribute__((section(name), noinline))
#define STD __attribute__((stdcall))
#define AT(address, type) ((type)(address))

typedef struct { W *name; U pad[1]; U flags; U pad3[3]; U colour; U pad7[5]; U picture; U rest[19]; } Material;   /* 128 bytes */
typedef struct { U pad[7]; int materials; Material *material; } Scene;
typedef struct { U pad[29]; U flags; U pad2[2]; U source; U words; U pad3[2]; } Text;                              /* 144 bytes */
typedef struct { Scene *scene; int texts; Text *text; } Card;
typedef struct { U pad[4]; W *first, *last; } Player;                                                              /* portrait: u16 at +6 */
typedef struct { Player *man[0x47]; } Club;                                                                       /* +0x104 nickname, +0x10C code, +0x192 */
typedef struct { Player *man; short kind, a; B more[8]; } Best;

typedef struct { Player *man; Club *club; U rest[18]; } Entry;                                                    /* one of the week's best */

#define NICKNAME(club) (*(W **)((char *)(club) + 0x104))
#define CODE(club) (*(W **)((char *)(club) + 0x10C))
#define MEN(club) (*(B *)((char *)(club) + 0x11C))
#define LOGO_SET(club) (*(B *)((char *)(club) + 0x192))
#define PORTRAIT(man) (*(W *)((char *)(man) + 6))

#define advance AT(0x2F030, void FAST (*)(Scene *, float))
#define draw_scene AT(0x2DE60, void FAST (*)(Scene *))
#define draw_text AT(0x1513D0, void FAST (*)(Text *, W *))
#define format AT(0x4A400, void FAST (*)(W *, const W *, const void *))
#define copy AT(0x30AB0, void FAST (*)(W *, const W *))
#define same AT(0x30C40, int FAST (*)(const W *, const W *))
#define last_name AT(0x739A0, W *FAST (*)(W *))
#define ask_week AT(0x15DF10, int (*)(void))                                /* walks through the season: see week_now() */
#define phase AT(0xC4BB0, int (*)(void))
#define weeks AT(0xC4E50, int (*)(void))
#define games AT(0xC4F20, int FAST (*)(int))
#define home AT(0xC4E00, Club *FAST (*)(int, int))
#define visitor AT(0xC4E20, Club *FAST (*)(int, int))
#define home_score AT(0xC5110, int FAST (*)(int, int))
#define visitor_score AT(0xC5150, int FAST (*)(int, int))
#define wins(of) season_count(of, 0)                                        /* shared.c: without the playoff games */
#define losses(of) season_count(of, 1)
#define ties(of) season_count(of, 2)
#define season AT(0xC5C00, char *(*)(void))
#define line_of AT(0x15D310, void FAST (*)(Best *, W *, int, W *, int))
#define note_line AT(0x15B5B0, void FAST (*)(char *, int, int, W *))
#define there AT(0x42FF0, int FAST (*)(const W *, U, const W *))
#define find_picture AT(0x449E0, U FAST (*)(const W *, U, const W *))
#define TXTR 0x52545854
#define PORTRAITS ((const W *)0xE92F84)
#define LOGOS ((const W *)0xE92FFC)
#define CHIPS ((const W *)0xE92FC0)
#define position AT(0xE5FB0, const W *FAST (*)(int))                                                     /* "Wide Receiver" */
#define YEAR (*AT(0x247AC7, U *) + *AT(0xE576B8, B *))                      /* the calendar's first season + seasons played */
#define button AT(0x5A920, int FAST (*)(int))
#define talking AT(0x72BA0, int (*)(void))
#define entry AT(0x116500, Entry *FAST (*)(int, int))
#define entries AT(0x1164E0, int FAST (*)(int))
#define entry_line AT(0x358640, void FAST (*)(W *, int, int, int))
#define event AT(0x67DF0, void FAST (*)(int))
