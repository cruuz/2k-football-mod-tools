/* Real stadium sounds by home club and moment (nfl2k5_stadium_sound, beta 81). EXPERIMENTAL.
 *
 * The game's scripts already send a moment number at touchdowns, sacks, first downs and so on (script action 0xD4).
 * With the user's own stadium music off, retail ignores it and a random stock instrumental follows. This runtime takes
 * the moment first: when the home club (or the shared set) has a clip for it, the clip streams through the stadium
 * music player and the script entry ends there, as it does with the user's own music. Without a clip everything goes on
 * as in retail. The user's own stadium music always wins: with it on, only the retail routine runs.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define U32(a) (*(volatile u32 *)(a))
#define OWN_MUSIC      0x00B9C160u   /* "Use Custom Stadium Music" */
#define MOMENTS_OFF    0x00BB7F4Cu   /* the retail moment routine does nothing while this is set */
#define PA_READY       0x00BBEF40u
#define PA_FADES       0x00BC426Cu   /* the game's own fades act on the current stadium sound */
#define PLAYING        0x00C17A50u
#define PLAYER_CHANNEL 0x00C17A5Cu
#define PLAY_KIND      0x00E602B4u   /* 0 before the game, 1 safety kick, 2 kickoff, 3 point after, 4 a down */
#define A_DOWN         4u
#define QUARTER        0x00E602C4u
#define QUARTER_LENGTH 0x00E602B0u
#define CLOCK          0x00E6028Cu   /* -> +0x10 seconds left */
#define DEFENSE        0x00E60284u
#define DRIVE          0x00E602ECu   /* -> +4 down */
#define HOME_SIDE      0x00E5FC20u
#define HOME_TEAM      0x00E5FE68u   /* -> +0x118 identity */

#define STADIUM        0x00E5FE64u   /* -> +4 seats; below zero: the indoor practice hall */

#define ROWS 33u                     /* 0..30 the clubs' identities, 31 Texans (37), 32 the shared set */
#define SHARED 32u
#define CLIPS 11u
#define MOMENTS 19u
#define THIRD_DOWN 17u
#define KICKOFF 18u
#define BLOCK 36u                    /* one mono ADPCM block: 64 samples */
#define EMPTY 0xFFu
#define TOUCHDOWN 0u
#define WASHINGTON 29u               /* the disc's line says the club's old name: the clip plays alone */
#define LINE_BUSY 0x00BBEF44u        /* set until the announcer's line has ended */
#define LONGEST_CALL 300u            /* times asked, one a frame: the clip then comes anyway */

struct clip { u8 moment, flags; u16 start, count; } __attribute__((packed));   /* start and count in blocks */
struct config { u32 magic, version; struct state *state; const struct clip *clips; };
struct state {
    u8 bank[0x60];                   /* the stream bank record the player reads: file name, count, rate */
    u8 last[MOMENTS + 1];            /* clip + 1 played last for each moment */
    u32 third_seen;                  /* this third down was already handled */
    u32 kickoff_seen;
    u32 plays, moment, row, clip;    /* the last sound, for the emulator log */
    u32 asked;                       /* moments received */
    u32 opened;                      /* one bit per moment that already had a sound in this game */
    u32 calling;                     /* the announcer calls a touchdown; the clip follows */
};
extern const struct config ss_config;
extern u32 ss_call_touchdown(void);
extern void ss_stream(const void *bank, u32 start, u32 end);

static u32 call_ecx_edx(u32 function, u32 ecx, u32 edx)
{
    u32 result;
    __asm__ volatile("call *%0" : "=a"(result), "+c"(ecx), "+d"(edx) : "0"(function) : "memory", "cc");
    return result;
}

static u32 ticks(void)
{
    u32 low;
    __asm__ volatile("rdtsc" : "=a"(low) : : "edx");
    return low >> 6;
}

static u32 neutral_site(void)
{
    u32 type = call_ecx_edx(0x00065D30u, 0, 0) & 0xFF;
    return type == 8 || type == 9;   /* Super Bowl, Pro Bowl */
}

static u32 home_row(void)
{
    u32 team = U32(HOME_TEAM), id;
    if (!team || neutral_site())
        return SHARED;
    id = *(volatile u16 *)(team + 0x118);
    if (id < 31)
        return id;
    return id == 37 ? 31u : SHARED;
}

/* Moments that come up often: a clip never plays twice running there, not even a club's only one. At a touchdown or a
   kickoff the same song every time is right, because that is what the clubs do. SCK 1st INC LOP 3RD */
#define OFTEN (1u << 2 | 1u << 3 | 1u << 9 | 1u << 10 | 1u << 17)
#define FROM_SHARED 0x80u
#define LEAD 1u                      /* flags: goes first at this moment in each game (the MetLife bell) */

/* No clip at all in the indoor practice hall: nobody sits there, and most clips have a crowd in them.
   nfl2k5_practice_places gives the hall -1 seats, which silences the game's own crowd too; no stadium has that. Every
   sound of ours is chosen here, so this one question covers them all. */
static u32 choose(u32 row, u32 moment, u32 flag, u32 last)
{
    const struct clip *clips = ss_config.clips + row * CLIPS;
    u32 i, found = 0, pick = CLIPS;
    for (i = 0; i < CLIPS; i++)
        if (clips[i].moment == moment && (clips[i].flags & flag) == flag)
            found++;
    if (!found || (int)U32(U32(STADIUM) + 4) < 0)
        return CLIPS;
    if (last && found > 1)
        found--;                     /* the one played last sits out */
    else if (last && (OFTEN >> moment & 1))
        return CLIPS;                /* the only one, and it was just played */
    else
        last = 0;
    found = ticks() % found;
    for (i = 0; i < CLIPS; i++)
        if (clips[i].moment == moment && (clips[i].flags & flag) == flag && i + 1 != last && !found--) {
            pick = i;
            break;
        }
    return pick;
}

static void name_bank(struct state *s, u32 row)
{
    /* L"stsnd00.bin", then the words every mono 22,050 Hz bank on the disc carries */
    static const char name[] = "stsnd00.bin";
    volatile u16 *text = (volatile u16 *)s->bank;
    volatile u32 *words = (volatile u32 *)(s->bank + 0x40);
    u32 i;
    for (i = 0; i < sizeof name; i++)
        text[i] = (u8)name[i];
    text[5] = (u16)('0' + row / 10);
    text[6] = (u16)('0' + row % 10);
    words[0] = 1;
    words[1] = 0;
    words[2] = 1;
    words[3] = 22050;
    words[4] = 0x12000;
}

static u32 play(u32 moment)
{
    struct state *s = ss_config.state;
    u32 row = home_row(), clip, last, from = 0;
    const struct clip *c;
    if (moment >= MOMENTS || !U32(PA_READY) || !U32(PLAYER_CHANNEL))
        return 0;
    last = s->last[moment];
    if (row == SHARED)
        from = FROM_SHARED;
    clip = CLIPS;
    if (!(s->opened >> moment & 1))
        clip = choose(row, moment, LEAD, 0);
    if (clip == CLIPS)
        clip = choose(row, moment, 0, (last & FROM_SHARED) == from ? last & 0x7F : 0);
    if (clip == CLIPS && row != SHARED) {
        row = SHARED;
        from = FROM_SHARED;
        clip = choose(row, moment, 0, last & FROM_SHARED ? last & 0x7F : 0);
    }
    if (clip == CLIPS) {
        s->last[moment] = 0;         /* this one sits out; the next may play again */
        return 0;
    }
    c = ss_config.clips + row * CLIPS + clip;
    name_bank(s, row);
    call_ecx_edx(0x000CEFD0u, 0x00BC114Cu, 0x00B72D78u);   /* the stadium channel's volume, as retail does */
    call_ecx_edx(0x0013C880u, 0, 0);                       /* stadium loudness and echo */
    U32(PA_FADES) = 1;
    ss_stream(s->bank, c->start * BLOCK, (c->start + c->count) * BLOCK);
    s->last[moment] = (u8)(from | (clip + 1));
    s->opened |= 1u << moment;
    s->plays++;
    s->moment = moment;
    s->row = row;
    s->clip = clip;
    return 1;
}

/* Script action 0xD4 (the pointer at 0xA901AC). 2 ends the script entry, so no stock instrumental follows; 0 goes on. */
u32 __attribute__((fastcall)) ss_moment(u32 moment)
{
    moment &= 0xFF;
    ss_config.state->asked++;
    if (U32(OWN_MUSIC))
        return call_ecx_edx(0x0013CA40u, moment, 0);
    if (U32(MOMENTS_OFF))
        return 0;
    ss_config.state->calling = 0;
    if (moment == TOUCHDOWN) {
        u32 row = home_row();
        if (row != SHARED && row != WASHINGTON && U32(PLAYER_CHANNEL) && choose(row, moment, 0, 0) != CLIPS
            && ss_call_touchdown()) {
            ss_config.state->calling = 1;
            return 1;                /* not finished: the script asks ss_moment_poll every frame */
        }
    }
    return play(moment) ? 2 : 0;
}

/* The same row's "still running?" routine (the pointer at 0xA901B0; retail answers 0). */
u32 __attribute__((fastcall)) ss_moment_poll(void)
{
    struct state *s = ss_config.state;
    if (!s->calling)
        return 0;
    if (U32(LINE_BUSY) && ++s->calling <= LONGEST_CALL)
        return 1;
    s->calling = 0;
    return play(TOUCHDOWN) ? 2 : 0;
}

/* A new down is set up. */
void ss_new_down(void)
{
    struct state *s = ss_config.state;
    u32 drive = U32(DRIVE), kind = U32(PLAY_KIND), down;
    if (!drive)
        return;
    down = U32(drive + 4);
    if (kind == 2) {
        u32 clock = U32(CLOCK), first = U32(QUARTER) == 1 && clock && U32(clock + 0x10) == U32(QUARTER_LENGTH);
        s->third_seen = 0;
        if (!first) {
            s->kickoff_seen = 0;
        } else if (!s->kickoff_seen) {
            u32 i;
            s->kickoff_seen = 1;
            s->opened = 0;                   /* a new game: forget the last one's sounds */
            for (i = 0; i <= MOMENTS; i++)
                *(volatile u8 *)&s->last[i] = 0;
            if (!U32(OWN_MUSIC) && !U32(MOMENTS_OFF) && !U32(PLAYING))
                play(KICKOFF);
        }
        return;
    }
    s->kickoff_seen = 0;
    if (kind != A_DOWN || down != 3) {
        s->third_seen = 0;
        return;
    }
    if (s->third_seen)
        return;                      /* a repeated third down: penalty or timeout */
    s->third_seen = 1;
    if (U32(DEFENSE) != HOME_SIDE || U32(OWN_MUSIC) || U32(MOMENTS_OFF) || U32(PLAYING) || neutral_site())
        return;
    play(THIRD_DOWN);
}
