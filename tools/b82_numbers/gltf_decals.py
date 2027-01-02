"""b82 numbers: read the NUMBER_* decals of a body model exported by the Studio (nfl2k5_models.export_model, glTF):
(material name, material index, positions, glTF uvs, triangles) per submesh, and the connected islands of a submesh
(a decal's front / back or left / right copy). Texture coordinates under the retail number binding: u = 4 * u_gltf,
v = 2 * v_gltf."""
import sys, json
from pathlib import Path
import numpy as np
CT = {5120:('b',1),5121:('B',1),5122:('h',2),5123:('H',2),5125:('I',4),5126:('f',4)}
NC = {'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}
def load(path):
    g = json.load(open(path)); blob = (Path(path).parent / g['buffers'][0]['uri']).read_bytes()
    def acc(i):
        a = g['accessors'][i]; bv = g['bufferViews'][a['bufferView']]
        fmt, size = CT[a['componentType']]; n = NC[a['type']]
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0); stride = bv.get('byteStride') or size * n; cnt = a['count']
        dt = np.dtype('<' + fmt)
        raw = np.frombuffer(blob, np.uint8, count=(cnt - 1) * stride + size * n, offset=off)
        arr = np.lib.stride_tricks.as_strided(raw, shape=(cnt, size * n), strides=(stride, 1)).copy().view(dt).reshape(cnt, n).astype(np.float64)
        if a.get('normalized'): arr = arr / {'b':127.0,'B':255.0,'h':32767.0,'H':65535.0}[fmt]
        return arr
    out = []
    for mesh in g['meshes']:
        for prim in mesh['primitives']:
            name = prim['extras']['source_material_name']
            if 'NUMBER' not in name.upper(): continue
            pos = acc(prim['attributes']['POSITION']); uv = acc(prim['attributes']['TEXCOORD_0'])
            raw = acc(prim['indices']).astype(np.int64).reshape(-1); mode = prim.get('mode', 4)
            if mode == 4: tris = raw.reshape(-1, 3)
            else: tris = np.array([(raw[i], raw[i+1], raw[i+2]) if i % 2 == 0 else (raw[i+1], raw[i], raw[i+2]) for i in range(len(raw) - 2)], np.int64)
            tris = np.array([t for t in tris if len(set(t)) == 3], np.int64)
            out.append((name, prim['extras']['nfl2k5_material_index'], pos, uv, tris))
    return out
def islands(tris):
    parent = {}
    def f(x):
        while parent.setdefault(x, x) != x: x = parent[x]
        return x
    for t in tris:
        a = f(t[0])
        for b in t[1:]: parent[f(b)] = a
    groups = {}
    for i, t in enumerate(tris): groups.setdefault(f(t[0]), []).append(i)
    return list(groups.values())
