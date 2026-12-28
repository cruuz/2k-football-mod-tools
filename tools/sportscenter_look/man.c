/* The live player of the award pages: the game's own card viewer (0x35B4xx-0x35BBxx), after tools/player_card/player.c.
   Two slots, HOME and AWAY to the game.  While one man stands, the next award's man is loaded into the other slot, so a page
   opens with its man complete.  Never waits.  USA Xbox, x87 only. */
#include "pages.h"
#define CALL0(a) (((U (*)(void))(a))())
#define CALL1(a, x) (((U (FAST *)(U))(a))((U)(x)))
#define CALL2(a, x, y) (((U (FAST *)(U, U))(a))((U)(x), (U)(y)))
#define F(a) (*(volatile float *)(a))
#define V(a) (*(volatile U *)(a))
#define CAMERA 0xCBFD90
#define POSE 0xAE2D00                                                       /* the first row of the game's poses, for every man: upright, his face to the camera */

typedef struct { U man; Club *club; U stage, built, head; } Slot;                         /* stage: 0 wanted, 1 uniform, 2 head on their way, 3 complete */
typedef struct {
    Slot slot[2];
    U at, open;                                                             /* the slot that is shown */
    float screen[4];
    U file[4][16];                                                          /* the game's rows of open files: uniforms, heads */
} Live;
extern Live live;
_Static_assert(sizeof(Live) <= 0x1F4, "it ends before the awards' two words (0xC39EBC)");
static const W *const names[4] = {(const W *)0xE63E90, (const W *)0xE63E9C, L"scA", L"scB"};

typedef struct { float colour[4], way[4], strength, rest[7]; } Light;
/* All round, then from in front and above, a little from the other side, and an edge from behind. */
static const struct { float colour[4], strength; int count, rest[2]; Light each[3]; } studio __attribute__((aligned(16))) = {
    {1, .97f, .93f, 1}, .42f, 3, {0}, {{{1, .97f, .92f, 1}, {.36f, .52f, .775f}, .66f, {0}}, {{1, 1, 1, 1}, {-.8f, .2f, .565f}, .18f, {0}},
    {{1, 1, 1, 1}, {-.8f, .45f, -.4f}, .5f, {0}}}};
static void FAST light(U set)
{
    if (set) {
        CALL0(0xF2300);                                                     /* the end of a highlight's game put the lights of heads and numbers out */
        CALL1(0xF2360, set);
        CALL1(0xFDBC0, set);
    }
}

static void FAST fetch(int file, const W *path)
{
    CALL1(0x432F0, names[file]);
    ((U (FAST *)(const W *, const W *, U *, U, U, U))0x43F50)(names[file], path, live.file[file], CALL0(0x38FB0), 0, 0);
}

static int FAST head(W *path, U id)
{
    format(path, AT(0xE793A8, W *), &id);
    return CALL1(0xECE80, path);
}

/* The uniform a man wears stands in his record (1 HOME, 2 AWAY): only for the call that looks, then as it was. */
static B FAST worn(U man, int uniform)
{
    B was = ((B *)man)[0x34];
    ((B *)man)[0x34] = uniform;
    return was;
}

/* His own working copy goes; it holds on to the uniform. */
static void FAST clear(Slot *it)
{
    if (it->built)
        CALL0(0x91930);
    it->built = 0;
}

/* Who is shown now, or who comes next (into the other slot); the same man again changes nothing. */
void STD man_wanted(Player *man, Club *club, int now)
{
    Slot *it;
    if (now && live.slot[live.at].man != (U)man)
        live.at ^= 1;
    it = live.slot + (now ? live.at : !live.at);
    if (CALL0(0x64BE0) || it->man == (U)man)
        return;
    clear(it);
    it->man = club ? (U)man : 0;
    it->club = club;
    it->stage = 0;
    if (it->man && !live.open) {
        CALL0(0x35B490);
        for (int k = 0; k < 4; k++)
            live.screen[k] = F(CAMERA + (k < 2 ? 0x250 : 0x258) + 4 * k);
        V(0xCBFD80) = (U)man;
        CALL0(0x950B0);
        CALL0(0x35B690);
        live.open = 1;
    }
}

/* Every frame: the next load, if none is under way; the shown man's working copy; his movement.  Answers whether he stands there. */
int STD man_step(float passed)
{
    int at = live.at;
    float clock[0x108 / 4];
    Slot *it = live.slot + at;
    U man = it->man;
    W path[32];
    int k;
    if (!live.open)
        return 0;
    for (k = 0; k < 2 && CALL0(0x432C0); k++) {
        Slot *of = live.slot + (at ^ k);
        U who = of->man;
        if (!who || of->stage > 2)
            continue;
        if (++of->stage == 1) {
            U code = (U)CODE(of->club);
            format(path, AT(0xE65750, W *), &code);                         /* his club's home uniform */
            fetch(at ^ k, path);
        } else if (of->stage == 2) {
            of->head = head(path, *(unsigned short *)(who + 6)) || head(path, 9001 + 100 * (V(who + 0x18) >> 7 & 7) + (V(who + 0x20) >> 17 & 7));
            if (of->head)
                fetch(2 + (at ^ k), path);
        }
    }
    if (it->stage < 3)
        return 0;
    if (!it->built) {
        B kept = worn(man, 1 + at);
        clear(live.slot + !at);
        CALL1(0x91900, 1);                                                  /* lights and one man's working copy */
        light((U)&studio);
        it->built = 1;
        worn(man, kept);
        F(0xCC0054) = F(POSE + 0x20);
    }
    V(0xCBFD80) = man;
    V(0xCC0050) = V(POSE + 0x28);
    V(0xCC0058) = 1;
    clock[0x104 / 4] = passed;
    CALL1(0x35B700, clock);
    return 1;
}

/* Behind the first call of the viewer's own drawing (0x35B9C0), with an order of ours: that one has no place for "no helmet". */
__asm__(".text\n.section .text.viewer,\"ax\"\nviewer: push %ebp\n mov %esp, %ebp\n and $-16, %esp\n sub $0x334, %esp\n push %ebx\n push %esi\n"
        " push %edi\n mov $0x91800, %eax\n call *%eax\n push $0x35BA1E\n ret\n.previous\n");
void FAST viewer(U *order);

#define SOLES -30.f                                                         /* measured in the game, for a man of 6 feet 2 */
#define TALL 56.f
#define DISTANCE 260.f
/* The man who is shown: middle and soles in pixels of the page, height of a man of 6 feet 2; cut off at left, right, top, bottom. */
void STD man_draw(float middle, float foot, float height, const float *cut)
{
    int at = live.at;
    Slot *it = live.slot + at;
    U order[6] = {it->man, 0, 0, 0, 0x5000000 | V(0xCC005C) << 27 | (it->head ? 0x400000 : 0), V(0xCC0060)};
    char room[0x70];
    float *v = (float *)(((U)room + 15) & ~15u), *eye = v + 8, *to = v + 12, k = height / TALL;
    float wide = cut[2] - cut[0], high = cut[3] - cut[1], sx, sy;
    B kept;
    if (!it->built)
        return;
    F(CAMERA + 0x270) = 2 * k * DISTANCE / wide;
    v[0] = -wide, v[1] = high, v[2] = -55, v[3] = F(CAMERA + 0x23C);
    v[4] = wide, v[5] = -high, v[6] = -30000, *(U *)&v[7] = 0x454E4F4E;     /* the widescreen code leaves this camera alone */
    CALL2(0x2BAD0, CAMERA, v);
    sx = (live.screen[2] - live.screen[0]) / 1706, sy = (live.screen[3] - live.screen[1]) / 960;
    v[0] = live.screen[0] + cut[0] * sx, v[1] = live.screen[1] + cut[1] * sy, v[2] = F(CAMERA + 0x258), v[3] = F(CAMERA + 0x25C);
    v[4] = live.screen[0] + cut[2] * sx, v[5] = live.screen[1] + cut[3] * sy, v[6] = .02f, v[7] = F(CAMERA + 0x26C);       /* before the page */
    CALL2(0x2BB00, CAMERA, v);
    eye[0] = to[0] = ((cut[0] + cut[2]) * .5f - middle) / k;
    to[1] = SOLES + (foot - (cut[1] + cut[3]) * .5f) / k;
    eye[1] = to[1] + 6;
    to[2] = 0, eye[2] = DISTANCE, eye[3] = to[3] = 1;
    ((void (FAST *)(U, float *, float *))0x2BDF0)(CAMERA, eye, to);
    F(0xCC004C) = .3f;                                                      /* true proportions; the old card stretched him */
    kept = worn(it->man, 1 + at);
    viewer(order);
    worn(it->man, kept);
}

/* On every way out: after the awards and when the show closes. */
void man_stop(void)
{
    int k;
    if (!live.open)
        return;
    clear(live.slot);
    clear(live.slot + 1);
    light(V(0xB34774));
    for (k = 0; k < 4; k++)
        CALL1(0x432F0, names[k]);
    CALL0(0x95170);
    live.open = live.slot[0].man = live.slot[1].man = 0;
}

/* The show's screen closes (0x11B0F0), also when B ends it in the middle of a page. */
void FAST show_close(U a, U b)
{
    man_stop();
    CALL2(0x69E50, a, b);
}
