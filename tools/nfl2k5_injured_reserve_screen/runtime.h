/* The Injured Reserve and the Practice Squad screen of MyNFL: what both files use (the look, the game's routines, the
   rules owner's store, the shared text and drawing). */
#pragma once
typedef unsigned int u32;
typedef int i32;
typedef unsigned short u16;
typedef short i16;
typedef unsigned char u8;

#define FC __attribute__((fastcall))
#define NI __attribute__((noinline))
#define G(a) (*(volatile u32 *)(a))
#define B(a) (*(volatile u8 *)(a))

/* ---- the look: every drawing number of this screen (the same look as Team History) ------------------------------- */
#define ROWS 10u                 /* row bars: 0 summary, 1 headings, 2..8 players, 9 the selected player's line */
#define FIRST_ROW 2u
#define LIST_ROWS 7u
#define DETAIL_ROW 9u
#define BAR_X 40.0f
#define BAR_W 564.0f
#define BAR_H 25.0f
#define BAR_Z 31.0f
#define ROW_Y(r) (88.0f + 30.0f * (float)(r))
#define TEXT_Y(r) ((u32)(r))      /* a text line: its row; the two lines below the rows follow */
#define TABS_Y 10u
#define LEGEND_Y 11u
#define FONT 3u
#define LINE_ROOM 548            /* the widest line inside a bar */
#define X_POS 48.0f
#define X_NAME 97.0f              /* clear of EDGE, the widest position */
#define NAME_ROOM 157
#define X_OVR 280.0f             /* right edge */
#define X_INJURY 292.0f
#define X_WEEKS 482.0f           /* right edge */
#define X_GAMES 519.0f           /* centre */
#define X_BACK 598.0f            /* right edge */
#define X_RETURNS 322.0f         /* centre */
#define TABS_AT 391.0f
#define X_TAB_IR 205.0f          /* centre */
#define X_TAB_HURT 437.0f        /* centre */
#define LEGEND_AT 412.0f
/* the text colours, by number (runtime.c) */
#define GREY 0u
#define YELLOW 1u
#define GREEN 2u
#define WHITE 0xFFFFFFFFu
#define DIM 3u
#define BLACK 0xFF101010u
#define BAR 0x80000000u
#define HEAD_BAR 0xA0101830u
#define PICK_BAR 0xA0707878u

/* ---- game routines ----------------------------------------------------------------------------------------------- */
#define TEXT_INIT  ((void (FC *)(void *))0x00046920)
#define TEXT_FONT  ((void (FC *)(void *, u32))0x000469B0)
#define TEXT_ALIGN ((void (FC *)(void *, u32))0x00046A00)
#define TEXT_POS   ((void (FC *)(void *, float, float, float))0x00046A70)
#define TEXT_COLOR ((void (FC *)(void *, u32))0x00046B50)
#define TEXT_STYLE ((void (FC *)(void *, u32))0x00046B60)
#define TEXT_WIDTH ((i32 (FC *)(void *, const u16 *))0x00046C50)
#define TEXT_DRAW  ((void (FC *)(void *, const u16 *))0x000F1C70)
#define FONT_GET   ((u32 (FC *)(u32))0x000EF850)
#define RECT       ((void (FC *)(u32, u32, float, float, float, float, float))0x0006BBE0)
#define SUBBAR_DRAW ((void (FC *)(const u16 *, u32, float, float, float, float, u32, u32, u32, u32))0x0006BC30)
#define PAD_ON      ((u32 (FC *)(u32, u32))0x000709B0)
#define PAD_PRESSED ((u32 (FC *)(u32, u32))0x00070A10)
#define PAD_REPEAT  ((u32 (FC *)(u32, u32))0x00070A30)
#define PAD_CONSUME ((void (FC *)(u32, u32, u32))0x00070A50)
#define PLAY_SOUND  ((void (FC *)(const u16 *))0x0014D390)
#define MENU_MOVE   ((const u16 *)0x00EB3C54u)
#define ASK         ((u32 (FC *)(u32, const u16 *))0x0014E540)            /* yes/no dialog: 1 = yes */
#define TELL        ((void (FC *)(u32, const u16 *))0x0014E520)           /* information dialog */
/* The Player Card as Player Contracts opens it (0x320EC0), without the part that remembers a table's scroll position: this
   screen has no table, and the card's way back (0x320D30) then only sets the club's colours again. */
#define CARD_PLAYER 0x00C90248u
#define CARD_BACK   0x00C902A4u                                           /* {screen manager, colour club, table state...} */
/* The card of the player's position (0x320B90), by the way the game's own pages take: where the call at 0x320DFF goes, which is the
   full-screen card (tools/player_card) once that is on the disc. */
#define CARD_PUSH   ((void (__attribute__((stdcall)) *)(u32))(0x00320E04u + *(volatile u32 *)0x00320E00u))
#define COLOURS     ((u8 *(*)(void))0x00069E70)
#define SET_COLOURS ((void (FC *)(u8 *))0x00069E60)
#define CLUB_AT     ((u8 *(FC *)(u32))0x000C4C50)
#define DESK_ENTRY  ((void (FC *)(u32))0x0024BF80)                       /* the call the desk message replaces */
#define USER_CLUB   ((u8 *(*)(void))0x0013EC80)
/* The game's own overall, a number. Its getter 0xE6660 is this routine with 1: the rating with the injury's penalty (a 93
   safety with a torn hamstring reads 0). With 0 it is the healthy rating, the same for a man who is not hurt. */
#define OVERALL(p)  (((u32 (FC *)(u8 *, u32))0x00246D90)((p), 0))
#define INJURY_NAME ((const u16 *(FC *)(u8 *))0x000E66D0)
#define CAREER      ((u32 (FC *)(u8 *))0x0013E3A0)                        /* the game calls the injury career-ending */
#define IR_PLACE    ((u32 (FC *)(u8 *, u8 *))0x00246FF0)                  /* the rules owner's ir_place */
#define RECOUNT     ((void (FC *)(u8 *))0x000C3F00)
#define JERSEY      ((void (FC *)(u8 *, u8 *, u32))0x002BD260)

#define LEAGUE_MODE 0x00E576A0u
#define LEAGUE_STAGE 0x00E576A4u                                          /* 7 preseason, 8 season, 9 postseason */
#define LEAGUE_SEASONS 0x00E576B8u                                        /* seasons finished in this franchise */
#define LEAGUE_WEEK 0x00E576B4u                                           /* from 0 in every stage */
#define PRESEASON_WEEKS 0x005151B4u
#define SEASON_WEEKS 0x005151C4u
#define PRESEASON_ON 0x00E60120u                                          /* the "Preseason Games" setting */
#define GRID 0x00E57C40u
#define GRID_ROWS 22u
#define GRID_COLS 17u
#define PLAYED 3u
#define POS_NAMES 0x004F26D0u
#define LEGACY_TABLE 0x00E421E0u

/* ---- the rules owner's store (tools/injured_reserve/runtime.c) ----------------------------------------------------- */
#define CLUBS 32u
#define CAP 20u
#define LEGACY 5u
#define MIN_GAMES 4
#define RETURNS 8u
#define POST_RETURNS 2u           /* more of them in the postseason */
#define ACTIVE 53u
#define SLOTS 65u
#define TEAM_COUNT 0x11Cu
#define F_SEASON 1u
#define HOW_USER 2u
#define INJURED 0x80000000u
struct entry { u8 *p; i16 base; u8 flags; u8 how; };
struct club { u8 n; u8 returns; u8 pad[2]; struct entry e[CAP]; };
struct store {
    u32 magic, version;
    u32 placed_cpu, placed_user, placed_start, back_cpu, back_user, season_ending, refused, rollover_back,
        rollover_kept, loads_extended, loads_legacy, saves, weeks, dropped;
    struct club c[CLUBS];
};
#ifndef IRS_STORE                  /* the wide pages know both by address */
extern struct store irs_store;
#define S (&irs_store)
extern volatile u32 irs_state[16];
#else
#define S ((struct store *)IRS_STORE)
#define irs_state ((volatile u32 *)IRS_STATE)
#endif
#define ST_PAGE irs_state[0]     /* 0 injured reserve, 1 injured on the roster */
#define ST_CLUB irs_state[1]
#define ST_PICK irs_state[2]     /* the selected line of the list */
#define ST_TOP irs_state[3]      /* the first line shown */
#define ST_ASKED irs_state[15]   /* a user's trade is being asked that the other club makes room for */
#define ST_CARD irs_state[4]     /* the player card was opened from here: keep the place when the screen comes back */
#define ST_TIME irs_state[5]     /* the club, season, stage and week of the last look for the message at the Coach's Desk */
#define ST_TOLD ((volatile u16 *)&irs_state[6]) /* the players that message named */
#define SLOTS_TOLD (CAP - 2u)    /* the last of the 16 words is ST_ASKED */

/* Used by the Practice Squad screen too (squad.c, in its own page). */
#define SHARED __attribute__((noinline))
#define SQUAD_PAGE 2u            /* ST_PAGE while the Practice Squad screen is open */
struct line { u8 *p; struct entry *e; };
u32 FC irs_squad(u32 c, struct line *out);
void FC irs_squad_act(u32 manager, u8 *club, u8 *p);

enum { LEFT, CENTRE, RIGHT };
static inline u32 stage(void) { return G(LEAGUE_STAGE); }
static u32 count_of(const u8 *club) { return club[TEAM_COUNT]; }
u16 *FC put_text(u16 *out, const u16 *text, u32 limit);
u16 *FC put(u16 *out, const char *text);
u16 *FC put_uint(u16 *out, u32 value);
void FC draw_text(const u16 *text, u32 row, i32 at, u32 style);
#define text_at(text, x, row, side, colour) draw_text(text, row, (i32)(x), (side) | (colour) << 4)
void FC say(const char *line, i32 x, u32 y, u32 side, u32 colour);
void FC draw_man(const u8 *p, u32 y, u32 colour);
u32 FC minimum(const u8 *p);
i32 FC room(u8 *club);
u16 *FC put_money(u16 *out, i32 units);
void FC irs_frame(u8 *club, u32 n);
void FC tell(u32 manager, const char *line);
void FC irs_enter(u32 manager);
