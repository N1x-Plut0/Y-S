"""Сборка сцены в Blender и экспорт. python -m citygen.build"""
import json
import time

import bpy
import numpy as np
import shapely

from . import buildings as Bd
from . import config as C, geo, person, props, site
from .ground import Ground
from .mesh import Builder
from .terrain import build as build_terrain

TEX = C.OUT / "tex"
FACADES = ("panel", "brick", "plaster", "office", "siding", "metal", "shop", "blank")
SURF = ("asphalt", "paving", "plaza", "grass", "yard", "gravel", "sleepers", "bitumen", "roofmetal", "concrete", "bark", "birch")


def material(name):
    """Материал Blender с процедурной текстурой, окрашенной цветом вершин."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    out = vc.outputs["Color"]
    f = TEX / (f"{name}.webp" if name.startswith("leaf") or name == "fence" else f"{name}_c.webp")
    bsdf.inputs["Roughness"].default_value = .85
    if f.exists():
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(f), check_existing=True)
        mul = nt.nodes.new("ShaderNodeVectorMath")
        mul.operation = "MULTIPLY"
        nt.links.new(t.outputs["Color"], mul.inputs[0])
        nt.links.new(out, mul.inputs[1])
        out = mul.outputs["Vector"]
        if name.startswith("leaf") or name == "fence":
            nt.links.new(t.outputs["Alpha"], bsdf.inputs["Alpha"])
        if name in FACADES:  # пролёты и этажи -> доли текстуры 4x4
            uv, mp = nt.nodes.new("ShaderNodeUVMap"), nt.nodes.new("ShaderNodeMapping")
            uv.uv_map = "UVMap"
            mp.inputs["Scale"].default_value = (1 if name == "blank" else .25,
                                                1 if name in ("blank", "shop") else .25, 1)
            nt.links.new(uv.outputs[0], mp.inputs[0])
            nt.links.new(mp.outputs[0], t.inputs[0])
    nt.links.new(out, bsdf.inputs["Base Color"])
    return m


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def export(path, objects):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objects:
        o.select_set(True)
        for ch in o.children:
            ch.select_set(True)
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(path), use_selection=True, export_format="GLB", export_image_format="NONE",
        export_vertex_color="ACTIVE", export_all_vertex_colors=False, export_active_vertex_color_when_no_material=True,
        export_animations=False, export_apply=False, export_yup=True, export_tangents=False)


def layers():
    L = {}
    for n in ("building", "building_part", "segment", "infrastructure", "land_use", "land", "water", "place"):
        p, g = geo.load(n)
        L[n] = (p, shapely.transform(g, lambda c: c - np.array(C.ORIGIN)))
    return L


def far_terrain(T, L):
    """Весь район сеткой 100 м с вырезом под квартал: сопки на горизонте."""
    B = Builder()
    s = 100
    z, st = T.z, s // C.CELL
    i0 = int(np.ceil(T.i0 / st)) * st
    j0 = int(np.ceil(T.j0 / st)) * st
    xs = np.arange(i0, T.i0 + z.shape[1], st) * C.CELL
    ys = np.arange(j0, T.j0 + z.shape[0], st) * C.CELL
    X, Y = np.meshgrid(xs, ys)
    Z = T.height(X, Y) - .35
    N = T.normal(X, Y)
    pts = shapely.points(X, Y)
    wood = shapely.union_all([g.buffer(0) for p, g in zip(*L["land"]) if p["class"] in ("wood", "forest") and "Polygon" in g.geom_type])
    town = shapely.union_all([g.buffer(60).simplify(20) for g in shapely.buffer(L["building"][1], 0)])
    shapely.prepare(wood); shapely.prepare(town)
    r = np.random.default_rng(4)
    v = r.uniform(.85, 1.15, X.shape)[..., None]
    col = np.where(shapely.contains(wood, pts)[..., None], Bd.rgb("#3c5230"),
                   np.where(shapely.contains(town, pts)[..., None], Bd.rgb("#70716a"), Bd.rgb("#64723f"))) * v
    P = np.stack([X, Y, Z], -1)
    a = (slice(None, -1), slice(None, -1)); b = (slice(None, -1), slice(1, None))
    c = (slice(1, None), slice(1, None)); d = (slice(1, None), slice(None, -1))
    out = ~((np.abs(X[a] + s / 2) < C.PILOT) & (np.abs(Y[a] + s / 2) < C.PILOT))
    for tri in ((a, b, c), (a, c, d)):
        f = lambda A: np.stack([A[k] for k in tri], 2)[out]
        p = f(P)
        cl = f(col)
        B.tris("far", p, p[..., :2] / 50, f(N), color=(1, 1, 1))
        q = list(B.parts["far"][-1]); q[3] = cl; B.parts["far"][-1] = tuple(q)
    return B


def main():
    t0 = time.time()
    say = lambda *a: print(f"[{time.time()-t0:5.1f}]", *a, flush=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    T, L = build_terrain(), layers()
    H = C.PILOT
    area = shapely.box(-H, -H, H, H)
    G = Ground(L, T, area)
    S = Bd.specs(L, T, area)
    streetline = shapely.union_all([g for p, g, w in G.roads if p["class"] not in ("service",)])
    shapely.prepare(streetline)
    for s in S: s.road = streetline
    say("частей зданий", len(S))
    manifest = {"origin_utm54n": C.ORIGIN, "tile": C.TILE, "half": H, "tiles": [], "models": {}}
    for tx in range(-H // C.TILE, H // C.TILE):
        for ty in range(-H // C.TILE, H // C.TILE):
            box = shapely.box(tx * C.TILE, ty * C.TILE, (tx + 1) * C.TILE, (ty + 1) * C.TILE)
            off = ((tx + .5) * C.TILE, (ty + .5) * C.TILE, 0)
            c = collection(f"tile_{tx}_{ty}")
            g, b, col = Builder(), Builder(), Builder()
            G.build(g, box, col)
            n = 0
            for s in S:
                if box.contains(s.poly.centroid):
                    Bd.build(b, s, True, col)
                    n += 1
            obs = [B.to_blender(f"{k}_{tx}_{ty}", off, c, material)
                   for k, B in (("ground", g), ("build", b), ("col", col))]
            f = f"tile_{tx}_{ty}.glb"
            for o in obs: o.location = (0, 0, 0)
            export(C.RAW / f, obs)
            for o in obs: o.location = off
            obs[2].hide_render = True
            obs[2].hide_set(True)
            manifest["tiles"].append({"file": f, "pos": [off[0], 0, -off[1]], "buildings": n,
                                      "tris": sum(sum(x.count().values()) for x in (g, b))})
            say(f, n, "зданий", manifest["tiles"][-1]["tris"], "треугольников")
    # окружение: упрощённые дома вокруг и рельеф всего района
    ring = shapely.Point(0, 0).buffer(C.RING).difference(area)
    b = Builder()
    for s in Bd.specs(L, T, ring):
        if s.poly.area > 40:
            Bd.build(b, s, False)
    c = collection("around")
    export(C.RAW / "around.glb", [b.to_blender("around", (0, 0, 0), c, material)])
    say("окружение", sum(b.count().values()))
    export(C.RAW / "far.glb", [far_terrain(T, L).to_blender("far", (0, 0, 0), c, material)])
    # модели и расстановка
    c = collection("models")
    c.hide_render = True
    lib = {k: f() for k, f in props.MODELS.items()}
    lib["statue"] = person.statue()
    obs = []
    for k, B in lib.items():
        obs.append(B.to_blender(k, (0, 0, 0), c, material))
        manifest["models"][k] = sum(B.count().values())
    export(C.RAW / "models.glb", obs)
    export(C.RAW / "person.glb", [person.rigged(c, material)])
    P = props.place(L, G, T, area, S)
    st = next(g for p, g in zip(*L["building"]) if (p["names"] or {}).get("primary") in Bd.MONUMENTS).centroid
    P["statue"] = [[round(st.x, 2), round(st.y, 2), round(float(T.height(st.x, st.y)) + .12, 3), np.pi / 2, 1]]
    manifest["site"], manifest["heights"] = site.build(C.OUT / "site.webp", T, G, S, P)
    say("карта участка")
    (C.OUT / "props.json").write_text(json.dumps(P))
    say({k: len(v) for k, v in P.items()})
    ic = collection("props")
    meshes = {o.name: o.data for o in obs}
    for k, v in P.items():
        for i, (x, y, z, rot, s) in enumerate(v):
            o = bpy.data.objects.new(f"{k}.{i}", meshes[k])
            o.location, o.rotation_euler, o.scale = (x, y, z), (0, 0, rot), (s, s, s)
            ic.objects.link(o)
    streets = {}
    for p, g in G.seg:
        nm = (p["names"] or {}).get("primary")
        if nm and p["subtype"] == "road" and g.intersects(area):
            streets.setdefault(nm, []).append(shapely.get_coordinates(g.simplify(1)).round(1).tolist())
    (C.OUT / "streets.json").write_text(json.dumps(streets, ensure_ascii=False))
    # старт: на площади, в проходимом месте
    manifest["spawn"] = [15., float(T.height(15, 12)) + .3, -12.]
    (C.OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    C.BLEND.mkdir(exist_ok=True)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.rotation_euler = 4, (.8, .15, .6)
    bpy.context.scene.collection.objects.link(sun)
    bpy.ops.wm.save_as_mainfile(filepath=str(C.BLEND / "pilot.blend"), compress=True, relative_remap=True)
    say("готово")


if __name__ == "__main__":
    main()
