// The live player: the game's own card viewer (0x35B4xx-0x35BBxx) without its waiting loads and with a window of its own.
#include "player.h"

typedef struct { U man, team, kit, have, node; float moment; } Side;      // kit: what he shall wear, have: what is loaded; node: its file's row
typedef struct {
  Side side[2];
  U men, built, loading, next, spare, slot, head, key, wait, open, bare, order_bare, waited;     // waited: pictures until side 0 stood there
  U job[2][16], file[3][16];                     // the game's rows of open files: two heads, two uniforms and the next one
  float screen[4];                               // the whole picture for the viewer's camera: left, top, right, bottom
} Live;
_Static_assert(sizeof(Live) <= PLAYER_STATE_SIZE, "build.py: WORDS");
extern Live player_state;
#define L player_state
#define CALL0(a) (((U (*)(void))(a))())
#define CALL1(a, x) (((U (FAST *)(U))(a))((U)(x)))
#define CALL2(a, x, y) (((U (FAST *)(U, U))(a))((U)(x), (U)(y)))
#define F(a) (*(volatile float *)(a))
#define BYTE(a) (*(volatile unsigned char *)(a))
#define CAMERA 0xcbfd90
#define MAN V(0xcbfd80)
#define MOTION V(0xcc0050)
#define MOMENT F(0xcc0054)
#define PLAYING V(0xcc0058)
#define LOADED() CALL0(0x432c0)

static const W head_name[2][8] = {u"pcHeadA", u"pcHeadB"};
static U head_path(W *path, U id) {
  ((void (FAST *)(W *, U, Text, U *))0x4a410)(path, 32, (Text)0xe793a8, &id);
  return CALL1(0xece80, path);
}
// Always by name: the game's list of open files runs through L.job, so a file left open there would end the game later.
static void heads_close(void) {
  CALL1(0x432f0, head_name[0]);
  CALL1(0x432f0, head_name[1]);
  L.head = L.key = L.wait = 0;
}
static U head_ready(void) {
  U p = L.side[0].man, id = *(unsigned short *)(p + 6);
  U key = id | (V(p + 0x18) & 0x380) << 16 | 1u << 31 | (V(p + 0x20) & 0xe0000) >> 1;
  W path[32];
  if (!player_pose.bare) return 0;
  if (L.key != key && LOADED()) {
    if (!head_path(path, id)) {
      id = 9001 + 100 * (V(p + 0x18) >> 7 & 7) + (V(p + 0x20) >> 17 & 7);
      if (!head_path(path, id)) return 0;
    }
    L.key = key;
    if (id != L.head) {
      L.slot ^= 1;
      CALL1(0x432f0, head_name[L.slot]);
      L.head = id;
      L.wait = 1;
      ((U (FAST *)(Text, Text, U *, U, U, U))0x43f50)(head_name[L.slot], path, L.job[L.slot], CALL0(0x38fb0), 0, 0);
    }
  }
  if (L.wait && LOADED()) { L.wait = 0; CALL0(0x91320); }
  return L.key == key && !L.wait;
}

// His pose: one row a position in the game's own table (0xAE2D00, 0x30 bytes): moment +0x20, animation +0x24 / +0x28.
static void take_pose(U s) {
  U pos = BYTE(L.side[s].man + 0x35), row = 0xae2d00 + 0x30 * (pos < 17 ? pos : 0), n = V(row + 0x24);
  MAN = L.side[s].man;
  MOTION = n == ~0u ? V(row + 0x28) : V(V(row + 0x28) + (n << 4) + 4);
  MOMENT = L.side[s].moment;
}
void player_put(U s, U man, U team, U kit) {
  Side *a = &L.side[s];
  if (GAME_LOADED() || !man) return;
  kit |= (team ? (team - CALL1(0xc09b0, 0)) / 500 + 1 : 0) << 16 | 1u << 31;
  if (a->man == man && a->kit == kit) return;
  if (a->man && a->team != team) player_pose.here[s] = 0;      // another club: gone until his uniform is there
  if (a->man != man) {
    U pos = BYTE(man + 0x35);
    a->moment = F(0xae2d20 + 0x30 * (pos < 17 ? pos : 0));
    if (L.built) CALL0(0x91320);                 // another man in the same uniform: his parts are chosen anew
  }
  a->man = man;
  a->team = team;
  a->kit = kit;
  if (s + 1 > L.men) L.men = s + 1;
  if (!L.open) {
    CALL0(0x35b490);
    for (int i = 0; i < 4; i++) L.screen[i] = F(CAMERA + (i < 2 ? 0x250 : 0x258) + 4 * i);
    MAN = man;
    CALL0(0x950b0);
    CALL0(0x35b690);
    L.open = 1;
    L.waited = 0;
  }
  if (!player_pose.here[s]) {
    if (a->have == kit && L.built > s) player_pose.here[s] = 1;
    if (!s) player_pose.state = 1 + player_pose.here[0];
  }
}
void player_show(U man, U team) { player_put(0, man, team, 0); }
// A studio: more light all round than the menus have, the main light from in front and above. The game's own form: colour
// and strength all round, then the number of lights and each one's colour, direction and strength. The original card has
// a set of its own, too (0xAE3030).
typedef struct { float colour[4], way[4], strength, rest[7]; } Light;
static const struct { float colour[4], strength; int count, rest[2]; Light each[4]; } studio __attribute__((aligned(16))) = {
  {1, .96f, .90f, 1}, .56f, 4, {0}, {{{1, .97f, .92f, 1}, {.1f, .5f, .86f}, 1.1f, {0}}, {{1, 1, 1, 1}, {-.8f, .2f, .55f}, .22f, {0}},
    {{1, 1, 1, 1}, {.866f, .6f, -.5f}, .35f, {0}}, {{1, 1, 1, 1}, {-.866f, .6f, -.5f}, .35f, {0}}}};
static void light(const void *set) { if (set) { CALL1(0xf2360, set); CALL1(0xfdbc0, set); } }
// The uniforms are files HOME and AWAY to the game, <club>h0.iff to <club>a14.iff on the disc. A man takes the one his byte
// +0x34 says (2 = AWAY); it is set only while he is drawn.
static const W next_name[] = u"pcNext";
static void load(U s) {
  static const Text plain[] = {(Text)0xe6573c, (Text)0xe65714};                                 // team 0: the league's own
  W path[32], *o = path;
  U kit = L.side[s].kit, team = L.side[s].team, away = kit >> 8 & 1;
  for (U style = kit & 255;; style = 0) {
    Text from = team ? (Text)V(team + 0x10c) : plain[away];
    for (o = path; *from && o < path + 20; ) *o++ = *from++;
    if (team) {
      *o++ = away ? 'a' : 'h';
      if (style > 9) *o++ = '0' + style / 10;
      *o++ = '0' + style % 10;
      *o++ = '.'; *o++ = 'i'; *o++ = 'f'; *o++ = 'f';
    }
    *o = 0;
    if (!team || !style || CALL1(0xece80, path)) break;          // a style that is not on the disc: his first one
  }
  L.spare = 0;
  while (L.spare < 2 && ((L.side[0].have && L.side[0].node == L.spare) || (L.side[1].have && L.side[1].node == L.spare))) L.spare++;
  L.loading = s + 1;
  L.next = kit;
  ((U (FAST *)(Text, Text, U *, U, U, U))0x43f50)(next_name, path, L.file[L.spare], CALL0(0x38fb0), 0, 0);
}
static void loaded(void) {
  U s = L.loading - 1;
  Side *a = &L.side[s];
  Text name = (Text)(s ? 0xe63e9c : 0xe63e90);
  L.loading = 0;
  if (a->kit != L.next) { CALL1(0x432f0, next_name); return; }   // he wants another one by now
  if (L.built) CALL0(0x91930);                   // the working copies hold on to the old uniform: they go first
  CALL1(0x432f0, name);
  L.file[L.spare][2] = (U)name;                  // the new file takes its name
  a->node = L.spare;
  a->have = L.next;
  L.built = L.men;
  CALL1(0x91900, L.built);                       // lights and a working copy for each man
  light(&studio);
  player_pose.here[s] = 1;
  if (!s) player_pose.state = 2;
}
void player_frame(float dt) {
  if (!L.open) return;
  if (player_pose.state == 1) L.waited++;
  if (LOADED()) {
    if (L.loading) loaded();
    if (!L.loading) for (U s = 0; s < L.men; s++) if (L.side[s].man && L.side[s].have != L.side[s].kit) { load(s); break; }
  }
  PLAYING = player_pose.moving;
  float clock[0x108 / 4];
  for (U s = 0; s < L.men; s++) if (L.side[s].man) {
    take_pose(s);
    clock[0x104 / 4] = s ? 0 : dt;               // reads only the frame time at +0x104: animation and blinking
    if (s) MOMENT += dt * (player_pose.moving != 0);
    CALL1(0x35b700, clock);
    L.side[s].moment = MOMENT;
  }
}

// Measured in the running game: his soles and the top of his helmet in the model's space, for a man of 6 feet 2.
#define SOLES -30.f
#define TALL 56.f
#define AWAY 260.f                               // distance of the camera: far enough that arms do not grow
#define NOT_NARROWED 0x454e4f4e                  // the wide build leaves a camera with this word alone (nfl2k5_widescreen)
static void sine(float a, float *s, float *c) { __asm__("fsincos" : "=t"(*c), "=u"(*s) : "0"(a)); }

static void camera(const Place *p) {
  char room[0x70];
  float *v = (float *)(((U)room + 15) & ~15u), *eye = v + 8, *to = v + 12, s, c;
  const Area *w = &p->window;
  float wide = w->x1 - w->x0, high = w->y1 - w->y0, k = p->height / TALL;
  // The lens gives lens * wide / 2 / AWAY pixels for one unit. The shape of the first rectangle is the window's true
  // shape on the sheet, the second one is the window in the game's 640 x 480 picture.
  F(CAMERA + 0x270) = 2 * k * AWAY / wide;
  v[0] = -wide; v[1] = high; v[2] = -55; v[3] = F(CAMERA + 0x23c);
  v[4] = wide; v[5] = -high; v[6] = -30000; *(U *)&v[7] = NOT_NARROWED;
  CALL2(0x2bad0, CAMERA, v);
  float sx = (L.screen[2] - L.screen[0]) / page_w, sy = (L.screen[3] - L.screen[1]) / 960;
  v[0] = L.screen[0] + w->x0 * sx; v[1] = L.screen[1] + w->y0 * sy; v[2] = F(CAMERA + 0x258); v[3] = F(CAMERA + 0x25c);
  v[4] = L.screen[0] + w->x1 * sx; v[5] = L.screen[1] + w->y1 * sy; v[6] = .02f; v[7] = F(CAMERA + 0x26c);       // depth: in front of the page
  CALL2(0x2bb00, CAMERA, v);
  // Turning walks the camera round him; the shift to one side stays a shift on the screen.
  float side = ((w->x0 + w->x1) * .5f - p->middle) / k, up = SOLES + (p->foot - (w->y0 + w->y1) * .5f) / k;
  sine(player_pose.yaw + p->turn, &s, &c);
  to[0] = side * c; to[1] = up; to[2] = -side * s; to[3] = 1;
  eye[0] = to[0] + AWAY * s; eye[1] = up + 6; eye[2] = to[2] + AWAY * c; eye[3] = 1;
  ((void (FAST *)(U, float *, float *))0x2bdf0)(CAMERA, eye, to);
}
// Stands in for the call of 0x91800 inside the viewer's draw function (0x35BA19): the same order, his helmet off if wanted.
U FAST player_order(U *order) {
  if (L.order_bare) order[4] |= 0x400000;
  return CALL1(0x91800, order);
}
void player_draw_side(U s, const Place *p) {
  Side *a = &L.side[s];
  if (!player_pose.here[s] || !a->man || s >= L.built) return;
  U bare = s ? 0 : head_ready(), row = V(0xb652d0), order = V(0xb652cc), men = V(0xb65274);
  if (!s && bare != L.bare) { L.bare = bare; CALL0(0x91320); }
  unsigned char kept = BYTE(a->man + 0x34);
  BYTE(a->man + 0x34) = s ? 2 : 1;
  take_pose(s);
  camera(p);
  V(0xcc004c) = 0x3e99999a;                      // his scale, .3; the old wide card stretched him to .37 x 1.55
  // One man for each pass of the game's viewer, always in his own working copy: it sees only this one.
  V(0xb652d0) = row + s * 0x54;
  V(0xb652cc) = order + s * 0x15e0;
  V(0xb65274) = 1;
  L.order_bare = bare;
  CALL0(0x35b9c0);
  L.order_bare = 0;
  V(0xb65274) = men;
  V(0xb652cc) = order;
  V(0xb652d0) = row;
  BYTE(a->man + 0x34) = kept;
}
void player_draw(const Place *p) { player_draw_side(0, p); }
void player_stop(void) {
  if (!L.open) return;
  heads_close();
  if (!GAME_LOADED()) {
    if (L.built) CALL0(0x911e0);
    light((const void *)V(0xb34774));
    CALL0(0x91a40);
    CALL1(0x432f0, next_name);
    CALL0(0x95170);
    if (L.built) CALL0(0xfd970);
  }
  for (U i = 0; i < sizeof L.side / 4; i++) ((U *)L.side)[i] = 0;
  L.open = L.men = L.built = L.loading = 0;
  player_pose.state = player_pose.here[0] = player_pose.here[1] = 0;
}
