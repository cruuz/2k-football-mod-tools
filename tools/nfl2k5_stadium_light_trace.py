"""Ray tracing for the stadium light bake (offline tool only: needs numba; the game build reads the baked result).

A median-split BVH over the stadium's triangles and three kernels: ``gather`` (cosine-weighted hemisphere: sky and the
light coming off every surface, for many lightings at once), ``shadow`` (how much of a far light reaches a point,
through trusses, netting and clear roofs) and ``lamps`` (floodlights with a beam and a spill). Every direction comes
from fixed low-discrepancy sequences, so a bake repeats exactly on one machine with one thread or many.
"""
import numpy as np
from numba import njit, prange

LEAF = 4


def build(T):
    """BVH of (n, 3, 3) triangles: (order, node bounds (k, 6), node links (k, 2)); a leaf has links (start, -count)."""
    n = len(T)
    lo, hi, c = T.min(1), T.max(1), T.mean(1)
    order = np.arange(n)
    bounds, links = [], []
    stack = [(0, n, -1, 0)]
    while stack:
        a, b, parent, side = stack.pop()
        ix = order[a:b]
        k = len(bounds)
        bounds.append(np.concatenate([lo[ix].min(0), hi[ix].max(0)]))
        links.append([a, -(b - a)])
        if parent >= 0:
            links[parent][side] = k
        if b - a > LEAF:
            axis = int(np.argmax(np.ptp(c[ix], axis=0)))
            m = (a + b) // 2
            order[a:b] = ix[np.argsort(c[ix, axis], kind="stable")]
            links[k] = [0, 0]
            stack.append((m, b, k, 1))
            stack.append((a, m, k, 0))
    return order, np.asarray(bounds, np.float32), np.asarray(links, np.int32)


@njit(fastmath=True, cache=True, inline="always")
def _box(b, ox, oy, oz, ix, iy, iz, tmax):
    a0 = (b[0] - ox) * ix; a1 = (b[3] - ox) * ix
    t0 = min(a0, a1); t1 = max(a0, a1)
    a0 = (b[1] - oy) * iy; a1 = (b[4] - oy) * iy
    t0 = max(t0, min(a0, a1)); t1 = min(t1, max(a0, a1))
    a0 = (b[2] - oz) * iz; a1 = (b[5] - oz) * iz
    t0 = max(t0, min(a0, a1)); t1 = min(t1, max(a0, a1))
    return t1 >= max(t0, 0.0) and t0 < tmax


@njit(fastmath=True, cache=True, inline="always")
def _hit(A, E1, E2, t, ox, oy, oz, dx, dy, dz):
    e1 = E1[t]; e2 = E2[t]
    px = dy * e2[2] - dz * e2[1]; py = dz * e2[0] - dx * e2[2]; pz = dx * e2[1] - dy * e2[0]
    det = e1[0] * px + e1[1] * py + e1[2] * pz
    if abs(det) < 1e-10:
        return -1.0
    inv = 1.0 / det
    tx = ox - A[t, 0]; ty = oy - A[t, 1]; tz = oz - A[t, 2]
    u = (tx * px + ty * py + tz * pz) * inv
    if u < 0 or u > 1:
        return -1.0
    qx = ty * e1[2] - tz * e1[1]; qy = tz * e1[0] - tx * e1[2]; qz = tx * e1[1] - ty * e1[0]
    v = (dx * qx + dy * qy + dz * qz) * inv
    if v < 0 or u + v > 1:
        return -1.0
    return (e2[0] * qx + e2[1] * qy + e2[2] * qz) * inv


@njit(fastmath=True, cache=True)
def _through(A, E1, E2, tau, bounds, links, ox, oy, oz, dx, dy, dz, tmin, tmax):
    """Share of the light passing from the point along the ray up to tmax (0 when anything solid is in the way)."""
    ix = 1.0 / (dx if abs(dx) > 1e-9 else 1e-9); iy = 1.0 / (dy if abs(dy) > 1e-9 else 1e-9); iz = 1.0 / (dz if abs(dz) > 1e-9 else 1e-9)
    st = np.empty(64, np.int32); sp = 1; st[0] = 0; out = 1.0
    while sp:
        sp -= 1; k = st[sp]
        if not _box(bounds[k], ox, oy, oz, ix, iy, iz, tmax):
            continue
        a = links[k, 0]; b = links[k, 1]
        if b < 0:
            for t in range(a, a - b):
                h = _hit(A, E1, E2, t, ox, oy, oz, dx, dy, dz)
                if h > tmin and h < tmax:
                    out *= tau[t]
                    if out < 0.02:
                        return 0.0
        else:
            st[sp] = a; st[sp + 1] = b; sp += 2
    return out


@njit(fastmath=True, cache=True)
def _nearest(A, E1, E2, tau, bounds, links, ox, oy, oz, dx, dy, dz, tmin, seen_t, seen_i):
    """Nearest solid hit (index or -1, distance) and the see-through hits met on the way."""
    ix = 1.0 / (dx if abs(dx) > 1e-9 else 1e-9); iy = 1.0 / (dy if abs(dy) > 1e-9 else 1e-9); iz = 1.0 / (dz if abs(dz) > 1e-9 else 1e-9)
    st = np.empty(64, np.int32); sp = 1; st[0] = 0; best = 1e9; hit = -1; n = 0
    while sp:
        sp -= 1; k = st[sp]
        if not _box(bounds[k], ox, oy, oz, ix, iy, iz, best):
            continue
        a = links[k, 0]; b = links[k, 1]
        if b < 0:
            for t in range(a, a - b):
                h = _hit(A, E1, E2, t, ox, oy, oz, dx, dy, dz)
                if h > tmin and h < best:
                    if tau[t] <= 0.02:
                        best = h; hit = t
                    elif n < seen_t.shape[0]:
                        seen_t[n] = h; seen_i[n] = t; n += 1
        else:
            st[sp] = a; st[sp + 1] = b; sp += 2
    return hit, best, n


@njit(parallel=True, fastmath=True, cache=True)
def gather(O, N, H, rot, A, E1, E2, tau, bounds, links, rad, sky, out, near):
    """out[i, c]: mean radiance over the cosine-weighted hemisphere for every channel c (rad: radiance leaving each
    triangle; sky: (elevation bins, azimuth bins, c)). near[i]: share of the rays that hit something within 0.3 m."""
    R = H.shape[0]; K = rad.shape[1]; SE = sky.shape[0]; SA = sky.shape[1]
    for i in prange(O.shape[0]):
        nx, ny, nz = N[i]
        if abs(ny) < 0.95:
            l = 1.0 / np.sqrt(nx * nx + nz * nz); tx = nz * l; ty = 0.0; tz = -nx * l
        else:
            l = 1.0 / np.sqrt(ny * ny + nz * nz); tx = 0.0; ty = nz * l; tz = -ny * l
        bx = ny * tz - nz * ty; by = nz * tx - nx * tz; bz = nx * ty - ny * tx
        seen_t = np.empty(12, np.float64); seen_i = np.empty(12, np.int64); close = 0
        for r in range(R):
            u = H[r, 0]; a = 6.283185307179586 * ((H[r, 1] + rot[i]) % 1.0); s = np.sqrt(u); w = np.sqrt(1.0 - u); ca = np.cos(a) * s; sa = np.sin(a) * s
            dx = tx * ca + bx * sa + nx * w; dy = ty * ca + by * sa + ny * w; dz = tz * ca + bz * sa + nz * w
            hit, best, n = _nearest(A, E1, E2, tau, bounds, links, O[i, 0], O[i, 1], O[i, 2], dx, dy, dz, 0.02, seen_t, seen_i)
            if hit >= 0 and best < 0.3:
                close += 1
            through = 1.0
            for q in range(n):
                if seen_t[q] < best:
                    t = seen_i[q]
                    for c in range(K):
                        out[i, c] += through * (1.0 - tau[t]) * rad[t, c]
                    through *= tau[t]
            if hit >= 0:
                for c in range(K):
                    out[i, c] += through * rad[hit, c]
            else:
                e = min(SE - 1, int((dy * 0.5 + 0.5) * SE)); z = min(SA - 1, int((np.arctan2(dx, dz) / 6.283185307179586 + 0.5) * SA))
                for c in range(K):
                    out[i, c] += through * sky[e, z, c]
        for c in range(K):
            out[i, c] /= R
        near[i] = close / R


@njit(parallel=True, fastmath=True, cache=True)
def shadow(O, D, A, E1, E2, tau, bounds, links, out):
    """out[i]: mean share of the light from the directions D (a small cone round the sun) that reaches each point."""
    for i in prange(O.shape[0]):
        s = 0.0
        for k in range(D.shape[0]):
            s += _through(A, E1, E2, tau, bounds, links, O[i, 0], O[i, 1], O[i, 2], D[k, 0], D[k, 1], D[k, 2], 0.02, 1e9)
        out[i] = s / D.shape[0]


@njit(parallel=True, fastmath=True, cache=True)
def lamps(O, N, wrap, L, aim, power, spill, A, E1, E2, tau, bounds, links, out):
    """out[i]: irradiance from the floodlights. Each lamp is a beam of about 24 degrees round its aim plus ``spill`` of
    its power over the half space it faces. wrap[i] softens the cosine for people, who catch light from every side."""
    for i in prange(O.shape[0]):
        e = 0.0
        for k in range(L.shape[0]):
            dx = L[k, 0] - O[i, 0]; dy = L[k, 1] - O[i, 1]; dz = L[k, 2] - O[i, 2]
            d2 = dx * dx + dy * dy + dz * dz; d = np.sqrt(d2)
            if d < 0.5:
                continue
            dx /= d; dy /= d; dz /= d
            c = dx * N[i, 0] + dy * N[i, 1] + dz * N[i, 2]
            c = (c + wrap[i]) / (1.0 + wrap[i])
            if c <= 0:
                continue
            f = -(dx * aim[k, 0] + dy * aim[k, 1] + dz * aim[k, 2])
            if f <= 0.02:
                continue
            ang = np.arccos(min(1.0, f)); beam = np.exp(-(ang / 0.42) ** 2) + spill * f
            beam *= min(1.0, max(0.30, (dy - 0.02) / 0.26))      # the fixtures' shields: little light goes out level
            v = _through(A, E1, E2, tau, bounds, links, O[i, 0], O[i, 1], O[i, 2], dx, dy, dz, 0.02, d - 1.6)
            e += v * c * beam * power[k] / d2
        out[i] = e
