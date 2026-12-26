"""Параметрическая модель Сахалинского областного краеведческого музея (1937).
Запуск: python3 build_museum.py [--no-render]        (pip install bpy)
   или: blender -b --factory-startup -P build_museum.py
Оси: X - вдоль фасада, -Y - к главному входу, Z=0 - уровень земли. Единицы: метры, шкала 1:1."""
import bpy, json, math, sys, os
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = {k: v for k, v in json.load(open(os.path.join(HERE, "params.json"), encoding="utf8")).items() if k != "_"}
COUNT = {"steps", "wing_bays", "end_bays", "area_target_tsubo"}
P = {k: (v["value"] if k in COUNT else v["value"] / 1000) for k, v in RAW.items()}
RENDER = "--no-render" not in sys.argv

bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.unit_settings.system = "METRIC"; S.unit_settings.length_unit = "MILLIMETERS"
cols = {}
def col(name):
    if name not in cols:
        cols[name] = bpy.data.collections.new(name); S.collection.children.link(cols[name])
    return cols[name]

def mat(name, rgb, rough=.8, metal=0, bump=None, trans=0):
    m = bpy.data.materials.new(name)
    if m.node_tree is None: m.use_nodes = True
    nt = m.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal; b.inputs["Transmission Weight"].default_value = trans
    m.diffuse_color = (*rgb, 1)
    if bump:
        n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = bump
        g = nt.nodes.new("ShaderNodeBump"); g.inputs["Strength"].default_value = .15; g.inputs["Distance"].default_value = .02
        nt.links.new(n.outputs[0], g.inputs["Height"]); nt.links.new(g.outputs[0], b.inputs["Normal"])
    return m
M = dict(wall=mat("Стена", (.62, .54, .42), .9, bump=14), stone=mat("Камень цоколя", (.27, .26, .245), .95, bump=6),
  trim=mat("Белая штукатурка", (.76, .73, .66), .8), tile=mat("Глазурованная черепица", (.095, .12, .11), .3),
  frame=mat("Рамы", (.085, .05, .032), .5), glass=mat("Стекло", (.05, .08, .1), .07),
  brick=mat("Кирпич", (.36, .12, .07), .9), slab=mat("Бетон", (.4, .4, .39), .9),
  lion=mat("Серый песчаник", (.33, .33, .32), .95, bump=20), pave=mat("Мощение", (.36, .35, .33), .95),
  grass=mat("Газон", (.09, .17, .05), 1, bump=30), water=mat("Вода", (.04, .13, .17), .05), metal=mat("Металл", (.5, .38, .15), .35, .8))

def obj(name, data, c, m=None, loc=(0, 0, 0), rot=0, src="estimate"):
    o = bpy.data.objects.new(name, data); col(c).objects.link(o)
    o.location = loc; o.rotation_euler[2] = rot
    if m and not data.materials: data.materials.append(M[m])
    o["достоверность"] = src
    return o
def mesh(name, v, f):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(a) for a in v], [], f); me.validate(); me.update(); return me
BF = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
def boxes(name, bs):
    v, f = [], []
    for x0, y0, z0, x1, y1, z1 in bs:
        n = len(v); v += [(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]
        f += [tuple(i + n for i in q) for q in BF]
    return mesh(name, v, f)
def bevel(o, w=.02):
    b = o.modifiers.new("Фаска", "BEVEL"); b.width = w; b.segments = 2; b.limit_method = "ANGLE"
def box(name, b, c, m, bev=0, src="estimate"):
    ctr = Vector(((b[0]+b[3])/2, (b[1]+b[4])/2, (b[2]+b[5])/2))
    o = obj(name, boxes(name, [tuple(b[i] - ctr[i % 3] for i in range(6))]), c, m, ctr, src=src)
    if bev: bevel(o, bev)
    return o

def wall(name, L, z0, z1, t, holes, c, m, loc, rot):
    """Замкнутая стена с настоящими проемами. Локально: x 0..L, наружная грань y=0, толщина в +y."""
    xs = sorted({0, L, *[round(h[i], 6) for h in holes for i in (0, 1)]})
    zs = sorted({z0, z1, *[round(min(max(h[i], z0), z1), 6) for h in holes for i in (2, 3)]})
    solid = lambda i, k: (0 <= i < len(xs)-1 and 0 <= k < len(zs)-1 and not any(
        h[0] < (xs[i]+xs[i+1])/2 < h[1] and h[2] < (zs[k]+zs[k+1])/2 < h[3] for h in holes))
    v, ix, f = [], {}, []
    def p(i, j, k):
        if (i, j, k) not in ix: ix[i, j, k] = len(v); v.append((xs[i], j*t, zs[k]))
        return ix[i, j, k]
    for i in range(len(xs)-1):
        for k in range(len(zs)-1):
            if not solid(i, k): continue
            f.append((p(i,0,k), p(i+1,0,k), p(i+1,0,k+1), p(i,0,k+1)))
            f.append((p(i,1,k), p(i,1,k+1), p(i+1,1,k+1), p(i+1,1,k)))
            if not solid(i-1, k): f.append((p(i,0,k), p(i,0,k+1), p(i,1,k+1), p(i,1,k)))
            if not solid(i+1, k): f.append((p(i+1,0,k), p(i+1,1,k), p(i+1,1,k+1), p(i+1,0,k+1)))
            if not solid(i, k-1): f.append((p(i,0,k), p(i,1,k), p(i+1,1,k), p(i+1,0,k)))
            if not solid(i, k+1): f.append((p(i,0,k+1), p(i+1,0,k+1), p(i+1,1,k+1), p(i,1,k+1)))
    return obj(name, mesh(name, v, f), c, m, loc, rot)

WIN = {}
def window(name, w, h, nx, nz, c, loc, rot, sill=True):
    """Окна одного типа делят один меш: правка одного меняет все."""
    key = (round(w, 4), round(h, 4), nx, nz, sill)
    if key not in WIN:
        a, t = .07, .035; fr = [(-w/2,.12,0,-w/2+a,.22,h),(w/2-a,.12,0,w/2,.22,h),(-w/2+a,.12,0,w/2-a,.22,a),(-w/2+a,.12,h-a,w/2-a,.22,h)]
        fr += [(-w/2+w*i/nx-t/2,.13,a,-w/2+w*i/nx+t/2,.2,h-a) for i in range(1, nx)]
        fr += [(-w/2+a,.135,h*k/nz-t/2,w/2-a,.195,h*k/nz+t/2) for k in range(1, nz)]
        gl = [(-w/2+a,.16,a,w/2-a,.172,h-a)]
        si = [(-w/2-.1,-.1,-.12,w/2+.1,.12,0)] if sill else []
        me = boxes(f"Окно {w*1000:.0f}x{h*1000:.0f}", fr+gl+si)
        for m in ("frame", "glass", "trim"): me.materials.append(M[m])
        for i, q in enumerate(me.polygons): q.material_index = 0 if i < 6*len(fr) else 1 if i < 6*(len(fr)+1) else 2
        WIN[key] = me
    return obj(name, WIN[key], c, None, loc, rot)

def face(tag, L, z0, z1, wins, c, m, start, rot, t=None, extra=()):
    """Стена + окна. wins: (центр x, низ z, ширина, высота, nx, nz)."""
    t = t or P["wall_t"]
    holes = [(x-w/2, x+w/2, z, z+h) for x, z, w, h, *_ in wins] + list(extra)
    wall(f"Стена {tag}", L, z0, z1, t, holes, c, m, start, rot)
    for n, (x, z, w, h, nx, nz) in enumerate(wins, 1):
        window(f"Окно {tag} {n:02d}", w, h, nx, nz, "05 Окна и двери", (start[0]+x*math.cos(rot), start[1]+x*math.sin(rot), z), rot)

def curve(name, paths, r, c, m, cyclic=False, res=2):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = res; cu.use_fill_caps = True
    for pts in paths:
        s = cu.splines.new("POLY"); s.points.add(len(pts)-1); s.use_cyclic_u = cyclic
        for a, q in zip(s.points, pts): a.co = (*q, 1)
    return obj(name, cu, c, m)

def sweep(pts, w, h):
    v, f = [], []
    for i, q in enumerate(pts):
        d = Vector(pts[min(i+1, len(pts)-1)]) - Vector(pts[max(i-1, 0)]); s = Vector((-d.y, d.x, 0)).normalized()*w/2; q = Vector(q)
        v += [q-s, q+s, q+s+Vector((0,0,h)), q-s+Vector((0,0,h))]
        if i: a = 4*i-4; f += [(a+j, a+(j+1)%4, a+4+(j+1)%4, a+4+j) for j in range(4)]
    n = len(v)-4; return v, f + [(3,2,1,0), (n,n+1,n+2,n+3)]
def sweeps(name, items, c, m):
    v, f = [], []
    for pts, w, h in items:
        a, b = sweep(pts, w, h); n = len(v); v += a; f += [tuple(i+n for i in q) for q in b]
    o = obj(name, mesh(name, v, f), c, m); bevel(o, .025); return o

def roof(tag, cx, cy, z, A, B, H, G, over, rot, inner=None, ridge=(.42, .55), lift=.35, og=.55, k=.42):
    """Японская кровля. Конек вдоль локальной оси u; A,B - полуразмеры по свесу; G - глубина торцевой вальмы
    (G=B - вальмовая, G<B - иримоя с фронтоном). inner - плоский срез у примыкания (u=-inner)."""
    c = "03 Кровля " + tag; co, si = math.cos(rot), math.sin(rot); LL = min(B, 4.)
    W = lambda u, v, zz: (cx+u*co-v*si, cy+u*si+v*co, zz)
    def h(d, s):
        t = d/B; return z + H*((1-k)*t + k*t*t) + lift*max(0, 1-s/LL)**2*max(0, 1-d/LL)
    lim = lambda d, sg: inner if (sg < 0 and inner is not None) else A-min(d, G)
    near = lambda u: A-u if inner is not None else A-abs(u)
    v, f = [], []
    def grid(rows):
        n, w = len(v), len(rows[0])
        for r in rows: v.extend(r)
        f.extend((n+i*w+j, n+i*w+j+1, n+i*w+w+j+1, n+i*w+w+j) for i in range(len(rows)-1) for j in range(w-1))
    N, ND = 40, 16
    ds = sorted({B*i/ND for i in range(ND+1)} | {G})
    for sg in (-1, 1):
        rows = []
        for d in ds:
            a, b = -lim(d, -1), lim(d, 1)
            us = [a+(b-a)*(.5-.5*math.cos(math.pi*j/N)) for j in range(N+1)]
            rows.append([W(u, sg*(B-d), h(d, max(near(u), 0))) for u in (us if sg < 0 else us[::-1])])
        grid(rows)
    ends = (1,) if inner is not None else (-1, 1); D = min(B, G+og) if G < B else B
    for e in ends:
        rows = []
        for i in range(ND+1):
            d = D*i/ND; b = B-d
            rows.append([W(e*(A-d), e*(-b*math.cos(math.pi*j/N)), h(d, B-abs(b*math.cos(math.pi*j/N)))) for j in range(N+1)])
        grid(rows)
    o = obj(f"Кровля {tag}: скаты", mesh("roof "+tag, v, f), c, "tile")
    s = o.modifiers.new("Толщина 160 мм", "SOLIDIFY"); s.thickness = .16; s.offset = -1
    for q in o.data.polygons: q.use_smooth = False
    # ряды полукруглой черепицы "маругавара" + торцевые диски
    st = P["tile_step"]; ribs, caps, raft = [], [], []
    def line(fn, end):
        n = max(2, int(end/.45)+1); ribs.append([Vector(fn(end*i/n))+Vector((0,0,.03)) for i in range(n+1)])
        a, b = Vector(fn(0)), Vector(fn(min(.3, end))); q = (a-b).normalized(); caps.append([a+q*.0+Vector((0,0,.02)), a+q*.05+Vector((0,0,.02))])
        if end > over*.8: raft.append(([Vector(fn(over*x))-Vector((0,0,.31)) for x in (.1, .55, 1.)], .1, .14))
    a0 = -(inner if inner is not None else A)+st/2; n = int((A-.1-a0)/st); 
    for sg in (-1, 1):
        for i in range(n+1):
            u = a0+i*st; r = max(near(u), 0); end = B-.08 if r >= G else r-.05
            if end > .15: line(lambda d, u=u, sg=sg, r=r: W(u, sg*(B-d), h(d, r)), end)
    m = int((B-.15)/st)
    for e in ends:
        for j in range(-m, m+1):
            y = j*st; end = min(D, B-abs(y))-.05
            if end > .15: line(lambda d, y=y, e=e: W(e*(A-d), y, h(d, B-abs(y))), end)
    curve(f"Кровля {tag}: ряды маругавара", ribs, .075, c, "tile", res=1)
    curve(f"Кровля {tag}: торцевые диски", caps, .095, c, "tile")
    sweeps(f"Кровля {tag}: стропильные ножки", raft, c, "trim")
    # коньки, ребра, хвосты
    rw, rh = ridge; ra = -lim(B, -1); rb = lim(B, 1); top = h(B, 99)
    items = [([W(ra, 0, top-.08), W((ra+rb)/2, 0, top-.08), W(rb, 0, top-.08)], rw, rh), ([W(ra, 0, top+rh-.09), W(rb, 0, top+rh-.09)], rw+.16, .1)]
    oni = [(rb, 0, top, 1.0)] + ([] if inner is not None else [(ra, 0, top, 1.0)])
    for e in ends:
        for sg in (-1, 1):
            Q = min(G, B); items.append(([W(e*(A-Q*i/12), sg*(B-Q*i/12), h(Q*i/12, Q*i/12)-.05) for i in range(13)], rw*.75, rh*.55))
            oni.append((e*(A-.1), sg*(B-.1), h(0, 0)-.1, .55))
            if G < B: items.append(([W(e*(A-G-.22), sg*(B-G)*(1-i/10), h(G+(B-G)*i/10, 99)-.05) for i in range(11)], rw*.7, rh*.5))
    sweeps(f"Кровля {tag}: коньки и ребра", items, c, "tile")
    ov, of = [], []
    for u, y, zz, q in oni:      # онигавара: профилированный щиток
        pr = [(-.42,-.1),(.42,-.1),(.5,.25),(.3,.5),(.24,.85),(0,1.08),(-.24,.85),(-.3,.5),(-.5,.25)]; e = 1 if u > 0 else -1; b = len(ov); L = len(pr)
        for th in (0, .16): ov += [W(u+e*th*q, y+a*q*.9, zz+w*q*.9) for a, w in pr]
        of += [tuple(range(b, b+L))[::-1], tuple(range(b+L, b+2*L))] + [(b+i, b+(i+1)%L, b+L+(i+1)%L, b+L+i) for i in range(L)]
    obj(f"Кровля {tag}: онигавара", mesh("oni "+tag, ov, of), c, "tile")
    if G < B:
        for e in ends:            # фронтон: стена, решетка, причелины, гэгё
            u, b = e*(A-G-og), B-G; arc = [(-b+2*b*i/24) for i in range(25)]; zt = lambda y: h(B-abs(y), 99)-.16
            base = h(min(G+og, B), 99)-.3
            pr = [(y, zt(y)) for y in arc if zt(y) > base]; pr = [(pr[0][0], base)]+pr+[(pr[-1][0], base)]; L = len(pr)
            vv = [W(u-e*x, y, w) for x in (0, .2) for y, w in pr]
            obj(f"Фронтон {tag}: стена", mesh("gable", vv, [tuple(range(L)), tuple(range(L, 2*L))[::-1]]+[(i, i+L, (i+1)%L+L, (i+1)%L) for i in range(L)]), c, "trim")
            lat = [([W(u+e*.04, y, base+.1), W(u+e*.04, y, zt(y)-.25)], .001, .0) for y in arc]
            curve(f"Фронтон {tag}: решетка", [q for q, *_ in lat if q[1][2] > q[0][2]+.2], .045, c, "frame")
            sweeps(f"Фронтон {tag}: причелины", [([W(e*(A-G-.09), sg*b*(1-i/12), h(G+b*i/12, 99)-.52) for i in range(13)], .12, .36) for sg in (-1, 1)], c, "trim")
            g = .16*b; pr = [(0,-1.5),(.16,-1.2),(.42,-1.12),(.55,-.85),(.42,-.6),(.3,-.45),(.34,0),(-.34,0),(-.3,-.45),(-.42,-.6),(-.55,-.85),(-.42,-1.12),(-.16,-1.2)]; L = len(pr)
            vv = [W(e*(A-G+x), y*g, top-.42+w*g) for x in (-.06, .06) for y, w in pr]
            obj(f"Фронтон {tag}: гэгё", mesh("gegyo", vv, [tuple(range(L))[::-1], tuple(range(L, 2*L))]+[(i, (i+1)%L, (i+1)%L+L, i+L) for i in range(L)]), c, "frame")
    # заполнение между верхом стены и кровлей (подкарнизная стенка)
    ua, ub = (-inner if inner is not None else -A+over), A-over; q0, q1 = W(ua, -(B-over), 0), W(ub, B-over, 0)
    (xa, xb), (ya, yb) = sorted((q0[0], q1[0])), sorted((q0[1], q1[1]))
    box(f"Подкарнизная стенка {tag}", (xa, ya, z-.12, xb, yb, h(over, 99)-.2), c, "trim")
    return h

# ───────── объемы ─────────
cw, cd, ww, wd, pw, pd = (P[k] for k in ("center_w","center_d","wing_w","wing_d","porch_w","porch_d"))
z1, z2, zw, zc, T, po = P["floor1_z"], P["floor2_z"], P["wing_top"], P["center_top"], P["wall_t"], P["plinth_out"]
zp = P["steps"]*P["step_h"]; X = cw/2+ww; R90 = math.pi/2; CW, CL = "02 Стены", "01 Цоколь"
wn = lambda x, fl, w=P["win_w"], h=P["win_h"]: (x, fl+P["win_sill"], w, h, 2, 4)
low = lambda x: (x, .55, P["win_w"], .62, 2, 1)
def bays(L, n, a=0): return [a+(L-a)*(i+.5)/n for i in range(n)]

for s, side in ((-1, "левое крыло"), (1, "правое крыло")):
    x0 = -X if s < 0 else cw/2
    for y, rot, sx, nm in ((-wd/2, 0, x0, "перед"), (wd/2, math.pi, x0+ww, "зад")):
        b = bays(ww, P["wing_bays"])
        face(f"{side} {nm}", ww, z1, zw, [wn(q, f) for f in (z1, z2) for q in b], CW, "wall", (sx, y, 0), rot)
        # цоколь: внутренний конец заканчивается у стены центра, наружный выпущен на выступ
        start = sx-(po if (s < 0) == (rot == 0) else 0)*math.cos(rot); off = sx-start if rot == 0 else start-sx
        face(f"цоколь {side} {nm}", ww+po, P["basement_z"], z1, [low(q+off) for q in b], CL, "stone", (start, y-po*math.cos(rot), 0), rot, T+po)
    rot = R90 if s > 0 else -R90; b = bays(wd, P["end_bays"]); e = s*X
    ys = -s*(wd/2-T)    # торцы вставлены между продольными стенами
    sh = lambda q: q-T
    face(f"{side} торец", wd-2*T, z1, zw, [wn(sh(q), f) for f in (z1, z2) for q in b], CW, "wall", (e, ys, 0), rot)
    face(f"цоколь {side} торец", wd-2*T, P["basement_z"], z1, [low(sh(q)) for q in b], CL, "stone", (e+s*po, ys, 0), rot, T+po)

dw, dh = P["door_w"], P["door_h"]; dr = (cw/2-dw/2, cw/2+dw/2, zp, zp+dh)
q = cw/2; top5 = [(q+i*2.35, zw+1.45, 1.1, 1.5, 2, 3) for i in (-2,-1,0,1,2)]
sd = [wn(q-5.55, z1), wn(q+5.55, z1)]; f2 = [(q+i, z2+1.35, P["win_w"], 2.1, 2, 4) for i in (-5.55,-3.3,3.3,5.55)]
face("центр перед", cw, z1, zc, sd+f2+top5, CW, "wall", (-cw/2, -cd/2, 0), 0, extra=[dr])
rb = bays(cw, 5)
face("центр зад", cw, z1, zc, [wn(a, f) for f in (z1, z2) for a in rb]+top5, CW, "wall", (cw/2, cd/2, 0), math.pi)
face("цоколь центр перед", cw+2*po, P["basement_z"], z1, [low(q+po-5.55), low(q+po+5.55)], CL, "stone", (-cw/2-po, -cd/2-po, 0), 0, T+po, [(dr[0]+po, dr[1]+po, zp, 99)])
face("цоколь центр зад", cw+2*po, P["basement_z"], z1, [low(a+po) for a in rb], CL, "stone", (cw/2+po, cd/2+po, 0), math.pi, T+po)
for s, nm in ((-1, "левая"), (1, "правая")):
    L = cd-2*T; hol = [(L/2-1.4, L/2+1.4, f, f+2.8) for f in (z1, z2)]+[(L/2-1, L/2+1, P["basement_z"], P["basement_z"]+2.3)]
    wall(f"Стена центра {nm}"+(" (кирпичный брандмауэр, положение условно)" if s < 0 else ""), L, P["basement_z"], zc, T, hol, CW, "brick" if s < 0 else "wall", (s*cw/2, -s*L/2, 0), s*R90)
    if s < 0:    # штукатурка снаружи выше кровли и на выступах
        for y0, y1 in ((-cd/2+T, -wd/2), (wd/2, cd/2-T)): box("Штукатурка брандмауэра", (-cw/2-.02, y0, z1, -cw/2, y1, zc), CW, "wall")
        box("Штукатурка брандмауэра верх", (-cw/2-.02, -wd/2, zw+.1, -cw/2, wd/2, zc), CW, "wall")
    for y0, y1 in ((-cd/2+T, -wd/2-po), (wd/2+po, cd/2-T)):
        box("Цоколь выступа", tuple(sorted((s*cw/2, s*(cw/2+po))))[:1]+(y0, P["basement_z"])+tuple(sorted((s*cw/2, s*(cw/2+po))))[1:]+(y1, z1), CL, "stone")

# пояса, угловые пилястры
def band(tag, z, h, out):
    for s in (-1, 1):
        a, b = sorted((s*cw/2, s*X)); a2, b2 = (a-out, b) if s < 0 else (a, b+out)
        for y in (-wd/2-out, wd/2): box(f"{tag} крыло", (a2, y, z, b2, y+out, z+h), "04 Декор", "trim", .015)
        x = -X-out if s < 0 else X; box(f"{tag} торец", (x, -wd/2, z, x+out, wd/2, z+h), "04 Декор", "trim", .015)
band("Межэтажный пояс", z2-.15, .3, .07); band("Карниз", zw-.42, .3, .16)
for z, h, o in ((zw-.42, .3, .1), (zc-.45, .33, .18)):
    for y in (-cd/2-o, cd/2): box("Пояс центра", (-cw/2-o, y, z, cw/2+o, y+o, z+h), "04 Декор", "trim", .015)
    for s in (-1, 1):
        x = -cw/2-o if s < 0 else cw/2
        if z > zw: box("Пояс центра бок", (x, -cd/2, z, x+o, cd/2, z+h), "04 Декор", "trim", .015)
for x in (-cw/2+.35, cw/2-.35):
    box("Пилястра центра", (x-.35, -cd/2-.09, z1, x+.35, -cd/2, zc-.45), "04 Декор", "trim", .02)

# перекрытия
for s in (-1, 1):
    a, b = sorted((s*cw/2, s*(X-T)))
    for f in (P["basement_z"], z1, z2, zw): box("Перекрытие крыла", (a, -wd/2+T, f-P["slab_t"], b, wd/2-T, f), "06 Перекрытия", "slab")
for f in (P["basement_z"], z2, zw, zc): box("Перекрытие центра", (-cw/2+T, -cd/2+T, f-P["slab_t"], cw/2-T, cd/2-T, f), "06 Перекрытия", "slab")
vb = 2.6   # тамбур: внутренняя лестница с уровня портика на 1 этаж
box("Перекрытие центра 1 этаж", (-cw/2+T, -cd/2+T+vb+2.4, z1-P["slab_t"], cw/2-T, cd/2-T, z1), "06 Перекрытия", "slab")
box("Пол тамбура", (-cw/2+T, -cd/2+T, zp-.2, cw/2-T, -cd/2+T+vb+2.4, zp), "06 Перекрытия", "slab")
n = 8; stp = box("Внутренняя лестница", (-2.7, -cd/2+T+vb, zp, 2.7, -cd/2+T+vb+.3, zp+(z1-zp)/n), "06 Перекрытия", "trim")
a = stp.modifiers.new("Ступени", "ARRAY"); a.count = n; a.use_relative_offset = False; a.use_constant_offset = True; a.constant_offset_displace = (0, .3, (z1-zp)/n)

# кровли
o = P["wing_overhang"]
for s, nm in ((-1, "левого крыла"), (1, "правого крыла")):
    A = (ww+o)/2; hw = roof(nm, s*(cw/2+A), 0, zw+.12, A, wd/2+o, P["wing_roof_h"], wd/2+o, o, 0 if s > 0 else math.pi, inner=A)
    for i in range(3):      # стеклянные фонари экспозиционных залов
        cxl = s*(cw/2+2.6+i*3.1); y = 4.3; zz = hw(wd/2+o-y, 99); sl = math.atan2(hw(wd/2+o-y+.5, 99)-hw(wd/2+o-y-.5, 99), 1)
        me = boxes("Фонарь", [(-1.1,-1.5,-.1,1.1,1.5,.3)]+[(-1.04+j*.52,-1.42,.3,-.52+j*.52-.05,1.42,.34) for j in range(4)])
        me.materials.append(M["frame"]); me.materials.append(M["glass"])
        for j, pl in enumerate(me.polygons): pl.material_index = int(j >= 6)
        L = obj(f"Стеклянный фонарь {nm} {i+1}", me, "03 Фонари", None, (cxl, y, zz), 0, "source: наличие; размер и место - estimate"); L.rotation_euler[0] = -sl
o = P["center_overhang"]
roof("центра", 0, 0, zc+.12, cd/2+o, cw/2+o, P["center_roof_h"], 3.6, o, -R90, ridge=(.5, .75), lift=.5, og=.7)
o = P["porch_overhang"]; A = (pd+o)/2
roof("портика", 0, -cd/2-A, P["porch_eave_z"]+.12, A, pw/2+o, P["porch_roof_h"], 1.5, o, -R90, inner=A, ridge=(.3, .32), lift=.25, og=.4)

# портик и вход
C = "07 Портик и вход"; yf = -cd/2-pd
box("Пол портика", (-pw/2, yf, 0, pw/2, -cd/2-po, zp), C, "stone", .02)
for i in range(P["steps"]-1):
    k = P["steps"]-1-i; box(f"Ступень {i+1}", (-pw/2-.3, yf-k*P["step_d"], i*P["step_h"], pw/2+.3, yf-(k-1)*P["step_d"], (i+1)*P["step_h"]), C, "stone", .012, "source: число ступеней; размер - estimate")
pe = P["porch_eave_z"]
for x in (-pw/2+.4, -1.9, 1.9, pw/2-.4):
    for y in ((yf+.4,) if abs(x) < 2 else (yf+.4, yf+pd/2)):
        box("Колонна", (x-.28, y-.28, zp+.35, x+.28, y+.28, pe-.55), C, "trim", .05); box("База колонны", (x-.38, y-.38, zp, x+.38, y+.38, zp+.35), C, "stone", .03)
        box("Капитель", (x-.42, y-.42, pe-.72, x+.42, y+.42, pe-.55), C, "trim", .03)
box("Балка портика перед", (-pw/2, yf+.1, pe-.55, pw/2, yf+.7, pe+.02), C, "trim", .02)
for s in (-1, 1): box("Балка портика бок", (s*(pw/2-.4)-.3, yf+.7, pe-.55, s*(pw/2-.4)+.3, -cd/2, pe+.02), C, "trim", .02)
box("Потолок портика", (-pw/2+.7, yf+.7, pe-.1, pw/2-.7, -cd/2, pe), C, "frame")
for s in (-1, 1):
    lx = s*dw/4; w = dw/2-.02; d = box(f"Дверная створка {'левая' if s<0 else 'правая'}", (lx-w/2, -cd/2+.15, zp, lx+w/2, -cd/2+.23, zp+2.6), C, "frame", .01)
    for r in range(3): box("Филенка", (lx-w*.36, -cd/2+.12, zp+.2+r*.8, lx+w*.36, -cd/2+.15, zp+.85+r*.8), C, "frame", .02)
    me = bpy.data.meshes.new("Хризантема"); import bmesh; bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=128, radius=.16)
    for vv in bm.verts: vv.co *= .84+.16*abs(math.cos(8*math.atan2(vv.co.y, vv.co.x)))
    bm.to_mesh(me); bm.free()
    ho = obj("Герб-хризантема (16 лепестков)", me, C, "metal", (lx, -cd/2+.115, zp+2.12), src="source: наличие; размер - estimate"); ho.rotation_euler[0] = R90
    ho.modifiers.new("Толщина", "SOLIDIFY").thickness = .03
window("Фрамуга", dw, dh-2.6, 4, 1, C, (0, -cd/2, zp+2.6), 0, sill=False)

# львы: схематичная скульптура
C = "08 Львы (условная форма)"
def ell(bm, l, s): 
    from mathutils import Matrix
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=1, matrix=Matrix.Translation(l) @ Matrix.Diagonal((*s, 1)))
bm = bmesh.new()
for l, s in [((0,.12,.42),(.27,.42,.34)),((0,-.16,.68),(.26,.26,.4)),((0,-.27,1.12),(.25,.25,.25)),((0,-.5,1.05),(.15,.15,.12)),((0,-.1,1.05),(.33,.24,.36)),
  ((-.17,-.36,.32),(.09,.1,.34)),((.17,-.36,.32),(.09,.1,.34)),((-.17,-.43,.06),(.11,.17,.07)),((.17,-.43,.06),(.11,.17,.07)),((-.25,.2,.2),(.14,.32,.2)),((.25,.2,.2),(.14,.32,.2)),
  ((0,.5,.62),(.12,.13,.36)),((-.2,-.22,1.36),(.07,.05,.1)),((.2,-.22,1.36),(.07,.05,.1))]: ell(bm, l, s)
lm = bpy.data.meshes.new("Лев"); bm.to_mesh(lm); bm.free()
for s in (-1, 1):
    x, y = s*(pw/2+1.35), yf-.2
    box("Постамент льва", (x-.55, y-.8, 0, x+.55, y+.8, 1.1), C, "stone", .04); box("Плита льва", (x-.45, y-.7, 1.1, x+.45, y+.7, 1.22), C, "lion", .02)
    l = obj("Лев", lm, C, "lion", (x, y, 1.22), src="source: наличие, материал; форма - estimate"); r = l.modifiers.new("Слияние", "REMESH"); r.mode = "VOXEL"; r.voxel_size = .022
    sm = l.modifiers.new("Сглаживание", "SMOOTH"); sm.iterations = 5

# участок
C = "09 Участок (условно)"
g = obj("Газон", mesh("g", [(-45,-48,-.05),(45,-48,-.05),(45,30,-.05),(-45,30,-.05)], [(0,1,2,3)]), C, "grass")
box("Площадь", (-9, -30, -.06, 9, yf-2*P["step_d"], 0), C, "pave"); box("Аллея", (-3, -48, -.06, 3, -30, 0), C, "pave")
fy = -23.
curve("Борт фонтана", [[(3.2*math.cos(a*math.tau/64), fy+3.2*math.sin(a*math.tau/64), .3) for a in range(64)]], .24, C, "stone", True, 4)
bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=3.2, depth=.3, location=(0, fy, .16)); w = bpy.context.object
for c_ in list(w.users_collection): c_.objects.unlink(w)
col(C).objects.link(w); w.name = "Вода"; w.data.materials.append(M["water"]); w["достоверность"] = "source: наличие фонтана; размер - estimate"

# ───────── проверка ─────────
def dims(names):
    dg = bpy.context.evaluated_depsgraph_get(); pts = [o.matrix_world @ Vector(c) for o in S.objects if names(o.name) for c in o.bound_box]
    return [max(p[i] for p in pts)-min(p[i] for p in pts) for i in range(3)]
bpy.context.view_layer.update()
rep = {}; ok = True
def chk(n, got, want):
    global ok; d = abs(got-want)*1000; ok &= d < .05; rep[n] = {"в модели, мм": round(got*1000, 2), "в параметрах, мм": round(want*1000, 2), "отклонение, мм": round(d, 4)}
d = dims(lambda n: n.startswith("Стена") and "цоколь" not in n)
chk("Длина фасада по стенам", d[0], cw+2*ww); chk("Глубина центра", d[1], cd)
d = dims(lambda n: n.startswith("Стена левое крыло")); chk("Длина крыла", d[0], ww); chk("Глубина крыла", d[1], wd); chk("Высота стен крыла", d[2], zw-z1)
d = dims(lambda n: n == "Пол портика"); chk("Ширина портика", d[0], pw)
bad = []
for o in S.objects:
    if o.type == "MESH" and o.name.startswith(("Стена", "Окно", "Перекрытие")):
        b = bmesh.new(); b.from_mesh(o.data); 
        if any(not e.is_manifold for e in b.edges) or b.calc_volume(signed=True) <= 0: bad.append(o.name)
        b.free()
TS = (400/121); area = 3*(cw*cd+2*ww*wd)+pw*pd
rep["Площадь"] = {"модель, м2": round(area, 1), "источник 709 цубо, м2": round(P["area_target_tsubo"]*TS, 1), "расхождение, %": round((area/(P["area_target_tsubo"]*TS)-1)*100, 2), "как считалось": "3 этажа по наружным граням + портик один раз (допущение)"}
rep["Незамкнутые или вывернутые стены/окна/перекрытия"] = bad; rep["Объектов"] = len(S.objects)
rep["Высота до верха конька, мм (оценка)"] = round(max((o.matrix_world @ Vector(c)).z for o in S.objects if "коньки" in o.name and "центра" in o.name for c in o.bound_box)*1000)
rep["ВНИМАНИЕ"] = "Проверка сравнивает модель с params.json, а не с реальным зданием"
json.dump(rep, open(os.path.join(HERE, "check_report.json"), "w", encoding="utf8"), ensure_ascii=False, indent=1)
print(json.dumps(rep, ensure_ascii=False, indent=1)); assert ok and not bad, "проверка не пройдена"

# ───────── свет, камеры ─────────
C = "10 Свет и камеры"
wo = bpy.data.worlds.new("Небо"); S.world = wo
if wo.node_tree is None: wo.use_nodes = True
bg = next(n for n in wo.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = (.5, .68, .92, 1); bg.inputs[1].default_value = .75
su = bpy.data.lights.new("Солнце", "SUN"); su.energy = 4.2; su.angle = .02; su.color = (1, .94, .84); so = bpy.data.objects.new("Солнце", su); col(C).objects.link(so); so.rotation_euler = (math.radians(50), 0, math.radians(-38))
def cam(n, loc, tgt, lens=35, ortho=0):
    cd_ = bpy.data.cameras.new(n); cd_.lens = lens; cd_.clip_end = 500
    if ortho: cd_.type = "ORTHO"; cd_.ortho_scale = ortho
    o = bpy.data.objects.new(n, cd_); col(C).objects.link(o); o.location = loc; o.rotation_euler = (Vector(tgt)-Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o
cams = [cam("01_perspective", (-31, -47, 9), (0, -2, 7.2), 34), cam("02_front_ortho", (0, -90, 9), (0, 0, 9), ortho=55), cam("03_entrance", (-8.5, -27.5, 2.2), (.6, -9, 5.6), 30), cam("04_rear_aerial", (32, 45, 32), (0, 0, 6), 36), cam("05_side_ortho", (90, -2, 9), (0, -2, 9), ortho=42)]
S.camera = cams[0]; S.render.engine = "CYCLES"; S.cycles.samples = 20; S.cycles.use_denoising = True; S.view_settings.view_transform = "AgX"
S.render.resolution_x, S.render.resolution_y = 1600, 900
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "museum.blend"), compress=True)
bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, "museum.glb"), export_apply=True)
if RENDER:
    for c_ in cams:
        S.camera = c_; S.render.filepath = os.path.join(HERE, "renders", c_.name+".png"); bpy.ops.render.render(write_still=True)
