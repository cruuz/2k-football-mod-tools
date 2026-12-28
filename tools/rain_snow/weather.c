/* Falling rain and snow, drawn by one vertex program (beta 81).  Freestanding, SSE only, no library, no game random numbers. */
typedef unsigned int u32; typedef unsigned short u16; typedef unsigned char u8;
#define FC __attribute__((fastcall))
#define G(t, va) (*(volatile t *)(va))
#define CALL0(t, va) (((t (*)(void))(va))())
#define LAYERS 6
typedef struct { float S, Sy, fwd, fall, wind, expo, hw, minpx, near, sway, swayf, aday, anight, n; u32 cday, cnight, ground; } Layer;
typedef struct { u32 next, prev, io, kind, slot, len, block, code; } Node;     /* the game's own record of a vertex program */
typedef struct { float x[LAYERS][4]; u32 *mesh; u32 on, drops, pad; Node node; float mat[16]; u32 material[32]; u32 room; } State;
extern const Layer LAYER[2][LAYERS];      /* rain, snow */
extern const u32 PROGRAM[]; extern const u32 PROGRAM_LEN;
extern State ST;
#define SWAY 4                             /* steps at the start of the program that only snow needs */

/* the share of a layer's drops for the game's own strength, 0..1 */
static inline float share(void) { float I = G(float, 0xE5FFAC); if (I > 1.0f) I = 1.0f; return 0.15f + 0.85f * I; }

static inline float ffloor(float v) { int i = (int)v; float f = (float)i; return f > v ? f - 1.0f : f; }
static inline float fsqrt(float v) { __asm__("sqrtss %0,%0" : "+x"(v)); return v; }
static inline float fabsf1(float v) { return v < 0 ? -v : v; }

/* after the game knows the weather: one block of drops, its program registered with the game's own loader */
int build(void)
{
    float I = G(float, 0xE5FFAC); u32 d[0x25], i, k, seed = 0x2F6E2B1;
    ST.on = 0;
    if (!(I > 0.0f)) return 0;
    const Layer *l = LAYER[G(float, 0xE5FFA4) <= 35.0f]; float most = 0;
    for (i = 0; i < LAYERS; i++) if (l[i].n > most) most = l[i].n;
    for (i = 0; i < 0x25; i++) d[i] = ((u32 *)0x4E6B00)[i];                     /* the snow block's own description */
    ST.drops = (u32)(most * share());
    d[1] = 5; d[2] = ST.drops * 3; d[8] = 16;                                  /* separate triangles; places as 16 bit numbers */
    u32 size = ((u32 FC (*)(u32 *))0x3C8A60)(d);
    u32 heap = CALL0(u32, 0x38FB0);
    u32 *m = ((u32 *FC (*)(u32, u32))0x48700)(heap, size);
    if (!m) return 0;
    m = ((u32 *FC (*)(u32 *, u32 *))0x3C9350)(d, m);
    u8 *b = (u8 *)m; float *h = (float *)m;
    h[0] = 2.0f; h[1] = 23.0f / 64; h[2] = 39.0f / 64; h[4] = h[5] = 1.0f; h[6] = h[7] = 0.0f;
    u8 *p = *(u8 **)(b + 0x88 + 4 * b[0x39]) + G(u16, b + 0x3A), *t = *(u8 **)(b + 0x88 + 4 * b[0x51]) + G(u16, b + 0x52),
       *c = *(u8 **)(b + 0x88 + 4 * b[0x45]) + G(u16, b + 0x46);
    u32 ps = G(u16, b + 0x78 + 2 * b[0x39]), ts = G(u16, b + 0x78 + 2 * b[0x51]), cs = G(u16, b + 0x78 + 2 * b[0x45]);
    for (i = 0; i < ST.drops; i++) {
        u32 r[4];
        for (k = 0; k < 4; k++) { seed = seed * 1664525u + 1013904223u; r[k] = seed ^ seed >> 15; }
        u32 size8 = 90 + (r[2] >> 24) * (r[2] >> 16 & 255) * 165 / 65025, a8 = 120 + (r[3] >> 24) * 135 / 255;   /* many small, few large */
        u32 col = a8 << 24 | size8 << 16 | (r[2] & 0xFF00) | (r[3] >> 8 & 255);
        for (k = 0; k < 3; k++, p += ps, t += ts, c += cs) {                   /* the triangle around the dot, halved */
            G(u32, p) = r[0]; G(u16, p + 4) = (u16)r[1];
            G(u32, t) = k == 0 ? 0xC0009127u : k == 1 ? 0xC0006ED9u : 0x7FFF0000u;
            G(u32, c) = col;
        }
    }
    for (i = 0; i < LAYERS * 4; i++) ((float *)ST.x)[i] = 0.0f;
    Node *n = &ST.node; u32 *old = *(u32 **)0xA6C7C4;                          /* same inputs and outputs as the game's own unlit program */
    n->io = old[2]; n->kind = old[3]; n->slot = 0; k = l == LAYER[1] ? 0 : SWAY; n->len = PROGRAM_LEN - k; n->block = 0; n->code = (u32)(PROGRAM + 4 * k);
    ((void FC (*)(Node *))0x31570)(n);
    for (i = 0; i < 32; i++) ST.material[i] = ((u32 *)0xB24780)[i];
    ST.room = (m[0x24 / 4] - m[0x20 / 4]) / 8 - 2;                             /* pieces of 256 corners in its list of commands */
    ST.mesh = m; ST.on = 1;
    return 1;
}

/* the clock of play or replay, forwards or backwards */
void move(float dt)
{
    const Layer *l = LAYER[G(float, 0xE5FFA4) <= 35.0f]; float wx = G(float, 0xB24820), wz = G(float, 0xB24828);
    for (u32 i = 0; i < LAYERS; i++, l++) {
        float *x = ST.x[i];
        x[0] += wx * l->wind * dt; x[1] -= l->fall * dt; x[2] += wz * l->wind * dt; x[3] += l->swayf * dt;
        float a = l->S, b = l->Sy * 64.0f;
        x[0] -= ffloor(x[0] / a) * a; x[2] -= ffloor(x[2] / a) * a; x[1] -= ffloor(x[1] / b) * b; x[3] -= ffloor(x[3]);
    }
}

void draw(void)
{
    const Layer *l = LAYER[G(float, 0xE5FFA4) <= 35.0f]; u32 night = G(u32, 0xE60184) == 2;
    const float *cam = (const float *)CALL0(u32, 0x2ADB0), *eye = cam + 0x80 / 4, *vp = cam + 0xF0 / 4;
    float f[3], q = 0, w = 0, e = 0; u32 i, k;
    if (G(u32, 0xA6AA00)) vp = cam + 0x170 / 4;                                /* the same choice the game makes for c0-c3 */
    for (k = 0; k < 3; k++) { f[k] = vp[4 * k + 3]; w += f[k] * f[k]; }
    if (!(w > 1e-9f)) return;
    for (k = 0; k < 3; k++) { q += vp[4 * k] * f[k]; e += vp[4 * k] * vp[4 * k]; }
    e = e - q * q / w; w = 1.0f / fsqrt(w); float focal = e > 0 ? fsqrt(e) : 0;  /* pixels per unit at distance 1 */
    float zoom = cam[0x240 / 4] - cam[0x230 / 4]; if (zoom < 0) zoom = -zoom;    /* width of the picture */
    zoom = zoom > 1.0f ? focal / zoom : 1.0f;                                    /* distance at which a box fills the picture */
    for (k = 0; k < 3; k++) f[k] *= w;
    ST.material[0x30 / 4] = G(u32, 0xB24800);                                  /* flake000, a soft round dot; the game loads it after our build */
    float yc = 0, up[3];                                                         /* half way from the middle of the picture to its top */
    for (k = 0; k < 3; k++) yc += vp[4 * k + 1] * f[k] * w;
    for (e = 0, k = 0; k < 3; k++) { up[k] = yc * f[k] - vp[4 * k + 1] * w; e += up[k] * up[k]; }
    for (k = 0; k < 3; k++) up[k] = e > 0 ? f[k] + up[k] * 0.5f * yc / e : f[k];
    float wx = G(float, 0xB24820), wz = G(float, 0xB24828);
    float strength = 0.55f + 0.65f * G(float, 0xE5FFAC);                         /* light, normal, heavy: the game's own strength, 0..1 */
    float drops = share();
    u32 program = G(u32, 0xA6C7C4);
    G(u32, 0xA6C7C4) = (u32)&ST.node;
    for (i = 0; i < LAYERS; i++, l++) {
        float *M = ST.mat, *mt = (float *)ST.material, base[3], a = (night ? l->anight : l->aday) * strength;
        if (!(a > 0)) continue;
        if (a > 1.0f) a = 1.0f;
        float S = l->S, Sy = l->Sy, ahead = S * l->fwd * zoom, near = l->near, end = 1e9f;
        if (l->ground == 2) {                                                  /* the far layers end in front of the stands */
            for (k = 0; k < 3; k += 2) if (up[k] > 0.01f || up[k] < -0.01f) {
                float edge = ((up[k] > 0 ? 1.0f : -1.0f) * (k ? 7500.0f : 4200.0f) - eye[k]) / up[k];
                if (edge > 0 && edge < end) end = edge;
            }
            end *= 0.8f;
        } else if (f[1] < -0.02f) end = eye[1] / -f[1];                        /* the others at the grass the camera looks at */
        for (k = 0; k < 4 && ahead > 1.4f * end; k++) { ahead *= 0.5f; S *= 0.5f; Sy *= 0.5f; }     /* a long lens: a smaller box, as full */
        if (ahead > end) ahead = end;
        near *= ahead;
        for (k = 0; k < 3; k++) base[k] = eye[k] + (l->ground == 2 ? up : f)[k] * ahead - 0.5f * (k == 1 ? Sy : S);
        if (l->ground == 1 || base[1] < 0) base[1] = 0;
        float s = 1.0f / S, sy = 1.0f / Sy, oy = (ST.x[i][1] - base[1]) * sy, ox = (ST.x[i][0] - base[0]) * s, oz = (ST.x[i][2] - base[2]) * s;
        oy -= ffloor(oy * (1.0f / 64)) * 64.0f; ox -= ffloor(ox); oz -= ffloor(oz);
        float v[3] = { wx * l->wind * l->expo, -l->fall * l->expo, wz * l->wind * l->expo };        /* the whole way during the exposure */
        for (k = 0; k < 4; k++) M[4 * k + 2] = v[0] * vp[k] + v[1] * vp[4 + k] + v[2] * vp[8 + k];
        M[0] = ox; M[4] = oy; M[8] = oz; M[12] = S;
        M[1] = base[0]; M[5] = base[1]; M[9] = base[2]; M[13] = Sy;
        u32 *w = (u32 *)ST.mesh[0x20 / 4], at = 0, left = (u32)(l->n * drops) * 3;                   /* its own number of drops */
        *w++ = 0x417FC; *w++ = 5;
        for (k = 0; k < ST.room && left; k++) { u32 g = left > 255 ? 255 : left; *w++ = 0x41810; *w++ = (g - 1) << 24 | at; at += g; left -= g; }
        *w++ = 0x417FC; *w++ = 0; ST.mesh[0x24 / 4] = (u32)w;
        *(float *)((u8 *)ST.mesh + 12) = 1.0f / near;
        ((u32 *)mt)[6] = (u32)(a * 255.0f) << 24 | ((night ? l->cnight : l->cday) & 0xFFFFFF);
        mt[8] = ST.x[i][3]; mt[9] = 2.0f * l->hw * focal * (S / l->S); mt[10] = l->sway; mt[11] = 2.0f * l->minpx;
        ((void FC (*)(u32 *, void *, float *))0x3C9BA0)(ST.mesh, mt, M);
    }
    G(u32, 0xA6C7C4) = program;
}

void drop(void)
{
    if (!ST.on) return;
    ST.on = 0;
    ((void FC (*)(u32 *))0x3C8B00)(ST.mesh);                                   /* waits for the graphics chip, as for the old block */
    ((void FC (*)(u32 *))0x48870)(ST.mesh);
    ((void FC (*)(Node *))0x31590)(&ST.node);
}
