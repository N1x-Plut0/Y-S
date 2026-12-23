"""Накопитель треугольников по материалам и перенос в Blender."""
from collections import defaultdict

import numpy as np
import shapely


class Builder:
    def __init__(self):
        self.parts = defaultdict(list)

    def tris(self, mat, pos, uv=None, normal=None, color=(1, 1, 1), seed=0.):
        """pos (n,3,3); uv (n,3,2); normal (n,3,3) или None = по граням."""
        pos = np.asarray(pos, float).reshape(-1, 3, 3)
        if not len(pos):
            return
        cr = np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0])
        ln = np.linalg.norm(cr, axis=1)
        ok = ln > 1e-7
        if normal is None:
            normal = np.repeat((cr / np.maximum(ln, 1e-12)[:, None])[:, None], 3, 1)
        uv = np.zeros((len(pos), 3, 2)) if uv is None else np.asarray(uv, float).reshape(-1, 3, 2)
        n = int(ok.sum())
        col = np.broadcast_to(np.asarray(color, float), (n, 3, 3))
        self.parts[mat].append((pos[ok], uv[ok], np.asarray(normal)[ok], col, np.full((n, 3), seed)))

    def quads(self, mat, p, uv=None, **k):
        """p (n,4,3) против часовой стрелки."""
        p = np.asarray(p, float).reshape(-1, 4, 3)
        idx = [0, 1, 2, 0, 2, 3]
        if uv is not None:
            uv = np.asarray(uv, float).reshape(-1, 4, 2)[:, idx]
        self.tris(mat, p[:, idx], uv, **k)

    def box(self, mat, c, ax, size, uvscale=1., bottom=False, **k):
        """Коробка: c = центр основания, ax = направление длины (cos, sin), size = длина, ширина, высота."""
        ax = np.array([ax[0], ax[1], 0.])
        ay = np.array([-ax[1], ax[0], 0.])
        L, W, H = size
        c = np.asarray(c, float)
        b = [c + s * ax * L / 2 + t * ay * W / 2 for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        up = np.array([0, 0, H])
        q, uv = [], []
        for i in range(4):
            a, d = b[i], b[(i + 1) % 4]
            q.append([a, d, d + up, a + up])
            l = np.linalg.norm(d - a) * uvscale
            uv.append([[0, 0], [l, 0], [l, H * uvscale], [0, H * uvscale]])
        q.append([p + up for p in b])
        uv.append([[0, 0], [L * uvscale, 0], [L * uvscale, W * uvscale], [0, W * uvscale]])
        if bottom:
            q.append(b[::-1])
            uv.append(uv[-1])
        self.quads(mat, q, uv, **k)

    def count(self):
        return {m: sum(len(p[0]) for p in v) for m, v in self.parts.items()}

    def to_blender(self, name, offset, collection, material):
        """Объект Blender со всеми материалами накопителя."""
        import bpy
        mats = sorted(self.parts)
        if not mats:
            return None
        cat = lambda k: np.concatenate([q[k] for m in mats for q in self.parts[m]])
        n_m = [sum(len(q[0]) for q in self.parts[m]) for m in mats]
        pos = cat(0).reshape(-1, 3) - np.asarray(offset, float)
        nrm = cat(2).reshape(-1, 3)
        key = np.round(np.concatenate([pos * 1000, nrm * 200], 1)).astype(np.int64)
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        inv = inv.reshape(-1)
        tri = inv.reshape(-1, 3)
        good = (tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])
        lp = np.repeat(good, 3)
        tri = tri[good]
        _, uniq = np.unique(np.sort(tri, 1), axis=0, return_index=True)  # двойные грани
        keep = np.zeros(len(tri), bool)
        keep[uniq] = True
        both = good.copy()
        both[good] = keep
        tri, good, lp = tri[keep], both, np.repeat(both, 3)
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(first))
        me.vertices.foreach_set("co", pos[first].astype("f4").ravel())
        me.loops.add(tri.size)
        me.loops.foreach_set("vertex_index", tri.ravel().astype("i4"))
        me.polygons.add(len(tri))
        me.polygons.foreach_set("loop_start", np.arange(0, tri.size, 3, dtype="i4"))
        for m in mats:
            me.materials.append(material(m))
        me.polygons.foreach_set("material_index", np.repeat(np.arange(len(mats)), n_m)[good].astype("i4"))
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", cat(1).reshape(-1, 2)[lp].astype("f4").ravel())
        seed = np.stack([cat(4).reshape(-1), np.zeros(lp.size)], -1)
        me.uv_layers.new(name="seed").data.foreach_set("uv", seed[lp].astype("f4").ravel())
        col = np.concatenate([cat(3).reshape(-1, 3), np.ones((lp.size, 1))], 1)
        ca = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
        ca.data.foreach_set("color", col[lp].astype("f4").ravel())
        me.update()
        me.polygons.foreach_set("use_smooth", np.ones(len(tri), bool))
        me.normals_split_custom_set(nrm[lp].astype("f4"))
        ob = bpy.data.objects.new(name, me)
        ob.location = offset
        collection.objects.link(ob)
        return ob


def triangulate(geoms):
    """(n,3,2) треугольники против часовой стрелки и номер исходной геометрии."""
    geoms = np.atleast_1d(geoms)
    p, i = shapely.get_parts(geoms, return_index=True)
    k = (shapely.get_type_id(p) == 3) & (shapely.area(p) > 1e-4)
    p, i = p[k], i[k]
    if not len(p):
        return np.zeros((0, 3, 2)), np.zeros(0, int)
    t, j = shapely.get_parts(shapely.constrained_delaunay_triangles(p), return_index=True)
    xy = shapely.get_coordinates(t).reshape(-1, 4, 2)[:, :3]
    a, b = xy[:, 1] - xy[:, 0], xy[:, 2] - xy[:, 0]
    cw = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0] < 0
    xy[cw] = xy[cw][:, ::-1]
    return xy, i[j]


def polygons(g):
    return [p for p in shapely.get_parts(np.atleast_1d(g)) if p.geom_type == "Polygon" and p.area > .01]
