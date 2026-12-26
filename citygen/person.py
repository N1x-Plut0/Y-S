"""Человек: сглаженное тело из сечений, скелет и веса. Он же основа памятника."""
import numpy as np

from .buildings import rgb
from .mesh import Builder

# сустав: (родитель, голова x,y,z). Стоит лицом к -Y, рост 1.78
BONES = {
    "hips": (None, (0, 0, .96)), "spine": ("hips", (0, 0, 1.10)), "chest": ("spine", (0, 0, 1.28)),
    "neck": ("chest", (0, .01, 1.50)), "head": ("neck", (0, 0, 1.58)),
}
for s, k in (("L", 1), ("R", -1)):
    BONES |= {
        f"arm{s}": ("chest", (.185 * k, .01, 1.44)), f"fore{s}": (f"arm{s}", (.235 * k, .02, 1.16)),
        f"hand{s}": (f"fore{s}", (.255 * k, -.01, .92)),
        f"leg{s}": ("hips", (.095 * k, 0, .93)), f"shin{s}": (f"leg{s}", (.105 * k, -.005, .50)),
        f"foot{s}": (f"shin{s}", (.11 * k, .015, .09)),
    }
SKIN, HAIR = rgb("#d9a582"), rgb("#2b1f18")
LOOK = {"jacket": rgb("#2f5d6b"), "jacket2": rgb("#e0a33a"), "pants": rgb("#2c3340"),
        "shoes": rgb("#d8d5cf"), "sole": rgb("#8f8b84"), "pack": rgb("#3a3f45")}


def loft(sections, sides=20, close=(True, True)):
    """Сечения (центр, rx, ry, показатель суперэллипса) -> треугольники с гладкими нормалями."""
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    R = []
    for c, rx, ry, e in sections:
        ca, sa = np.cos(a), np.sin(a)
        R.append(np.column_stack([c[0] + rx * np.sign(ca) * np.abs(ca) ** (2 / e),
                                  c[1] + ry * np.sign(sa) * np.abs(sa) ** (2 / e), np.full(sides, c[2])]))
    R = np.array(R)
    if sections[0][0][2] > sections[-1][0][2]:
        R = R[::-1]
    m = len(R)
    V = np.concatenate([R.reshape(-1, 3), [R[0].mean(0)], [R[-1].mean(0)]])
    F = []
    for i in range(m - 1):
        for j in range(sides):
            p, q = i * sides + j, i * sides + (j + 1) % sides
            F += [[p, q, q + sides], [p, q + sides, p + sides]]
    for j in range(sides):
        k = (j + 1) % sides
        if close[0]: F.append([m * sides, k, j])
        if close[1]: F.append([m * sides + 1, (m - 1) * sides + j, (m - 1) * sides + k])
    F = np.array(F)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, F[:, k], fn)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    return V[F], N[F]


def smooth(keys, n):
    """Плавная интерполяция ключевых сечений."""
    from scipy.interpolate import PchipInterpolator
    K = np.array([[*c, rx, ry, e] for c, rx, ry, e in keys])
    t = np.linspace(0, 1, len(K))
    X = PchipInterpolator(t, K)(np.linspace(0, 1, n))
    return [((x[0], x[1], x[2]), x[3], x[4], x[5]) for x in X]


def body(look=LOOK, coat=False, bronze=False):
    """Список (материал, кость или None, позиции, нормали, цвет)."""
    out = []
    col = (lambda c: (1, 1, 1)) if bronze else (lambda c: c)
    mat = lambda m: "bronze" if bronze else m

    def add(m, bone, keys, c, n=14, sides=20, close=(True, True)):
        p, nr = loft(smooth(keys, n), sides, close)
        out.append((mat(m), bone, p, nr, col(c)))
    # торс: куртка (или пальто до колен)
    hem = [((0, .01, .52), .25, .19, 2.3), ((0, .01, .75), .215, .165, 2.3)] if coat else [((0, .005, .86), .178, .128, 2.4)]
    add("cloth", None, hem + [((0, .005, .97), .180, .130, 2.4), ((0, .005, 1.10), .172, .124, 2.4),
        ((0, .005, 1.28), .186, .132, 2.4), ((0, .01, 1.40), .192, .118, 2.5),
        ((0, .012, 1.455), .162, .096, 2.3), ((0, .012, 1.49), .108, .084, 2.1), ((0, .012, 1.52), .070, .072, 2)], look["jacket"], 26, 28)
    add("cloth", "neck", [((0, .015, 1.47), .088, .082, 2), ((0, .015, 1.55), .074, .078, 2)], look["jacket2"], 5)
    add("skin", "neck", [((0, .01, 1.48), .052, .056, 2), ((0, 0, 1.62), .050, .054, 2)], SKIN, 5, 14)
    # голова
    add("skin", "head", [((0, -.022, 1.565), .022, .024, 2), ((0, -.020, 1.585), .048, .056, 2.1),
        ((0, -.008, 1.63), .066, .082, 2.1), ((0, -.002, 1.68), .073, .092, 2.1),
        ((0, 0, 1.73), .073, .094, 2), ((0, .004, 1.775), .054, .072, 2), ((0, .006, 1.795), .015, .02, 2)], SKIN, 20, 24)
    add("skin", "head", [((0, -.088, 1.632), .015, .012, 2), ((0, -.098, 1.645), .014, .014, 2),
        ((0, -.090, 1.69), .007, .010, 2)], SKIN, 7, 10)
    for k in (-1, 1):
        add("skin", "head", [((.072 * k, .008, 1.635), .008, .014, 2), ((.077 * k, .010, 1.665), .010, .020, 2),
            ((.073 * k, .012, 1.69), .006, .012, 2)], SKIN, 6, 10)
        add("eye", "head", [((.027 * k, -.0835, 1.674), .009, .006, 2), ((.027 * k, -.0850, 1.680), .012, .007, 2),
            ((.027 * k, -.0835, 1.686), .009, .006, 2)], rgb("#1c1512"), 5, 10)
        add("eye", "head", [((.028 * k, -.0900, 1.699), .017, .005, 2.4), ((.028 * k, -.0895, 1.705), .015, .004, 2.4)], HAIR, 3, 10)
    if not (coat and bronze):
        add("hair", "head", [((0, .034, 1.60), .058, .062, 2), ((0, .030, 1.66), .078, .080, 2.1),
            ((0, .022, 1.715), .083, .088, 2.1), ((0, .008, 1.755), .080, .104, 2.1),
            ((0, .004, 1.795), .058, .080, 2), ((0, .006, 1.812), .018, .024, 2)], HAIR, 16, 24)
    for s, k in (("L", 1), ("R", -1)):
        J = lambda b: np.array(BONES[b + s][1])
        a, f, h = J("arm"), J("fore"), J("hand")
        add("cloth", s + "arm", [((a[0] - .015 * k, a[1], 1.478), .034, .048, 2), ((a[0] - .004 * k, a[1], 1.445), .064, .070, 2.1), ((a[0], a[1], 1.40), .069, .073, 2.1),
            ((*(a * .5 + f * .5)[:2], 1.30), .054, .058, 2.1), ((*f[:2], 1.16), .049, .053, 2.1),
            ((*(f * .5 + h * .5)[:2], 1.04), .044, .048, 2.1), ((*h[:2], .935), .040, .044, 2.1)], look["jacket"], 18, 18)
        add("cloth", "hand" + s, [((*h[:2], .925), .043, .046, 2.1), ((*h[:2], .955), .043, .046, 2.1)], look["jacket2"], 3, 16)
        add("skin", "hand" + s, [((h[0], h[1], .93), .022, .030, 2), ((h[0], h[1] - .006, .87), .019, .042, 2.4),
            ((h[0], h[1] - .010, .82), .017, .038, 2.4), ((h[0] - .006 * k, h[1] - .012, .765), .012, .026, 2.2)], SKIN, 9, 14)
        add("skin", "hand" + s, [((h[0] - .004 * k, h[1] - .040, .895), .011, .013, 2),
            ((h[0] - .010 * k, h[1] - .058, .845), .009, .011, 2)], SKIN, 5, 8)
        l, c, ft = J("leg"), J("shin"), J("foot")
        add("cloth", s + "leg", [((l[0] - .010 * k, l[1] + .005, .97), .078, .100, 2.2), ((l[0], l[1], .86), .088, .098, 2.2),
            ((*(l * .5 + c * .5)[:2], .69), .076, .082, 2.1), ((*c[:2], .50), .062, .066, 2.1),
            ((*(c * .5 + ft * .5)[:2], .30), .058, .064, 2.1), ((*ft[:2], .10), .054, .064, 2.1)], look["pants"], 22, 18)
        x = ft[0]
        add("shoe", "foot" + s, [((x, -.045, .032), .050, .142, 2.6), ((x, -.045, .065), .048, .136, 2.5),
            ((x, -.020, .10), .044, .098, 2.3), ((x, .012, .135), .042, .058, 2.1)], look["shoes"], 10, 20)
        add("shoe", "foot" + s, [((x, -.046, .0), .053, .148, 2.7), ((x, -.046, .034), .054, .149, 2.7)], look["sole"], 3, 20)
    if not bronze:
        add("cloth", "chest", [((0, .175, 1.02), .125, .070, 3.2), ((0, .185, 1.10), .140, .085, 3.2),
            ((0, .180, 1.32), .135, .078, 3), ((0, .165, 1.43), .100, .045, 2.4)], look["pack"], 12, 24)
        for k in (-1, 1):
            add("cloth", "chest", [((.105 * k, -.112, 1.12), .018, .022, 3), ((.112 * k, -.125, 1.26), .018, .020, 3),
                ((.108 * k, -.104, 1.40), .018, .026, 3), ((.100 * k, -.02, 1.482), .018, .060, 3)], look["pack"], 9, 10)
    return out


def weights(bone, P):
    """[(кость, вес по вершинам)]: плавный переход у суставов."""
    z = P[:, 2]
    sm = lambda a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((z - a) / (b - a), 0, 1))
    if bone is None:
        c, s = sm(1.18, 1.36), sm(1.0, 1.14)
        nk = sm(1.48, 1.54)
        return [("hips", 1 - s), ("spine", s * (1 - c)), ("chest", c * (1 - nk)), ("neck", nk)]
    if bone in ("Larm", "Rarm"):
        s = bone[0]
        top, low = sm(1.42, 1.50), sm(1.12, 1.20)
        return [("chest", top * .5), ("arm" + s, low * (1 - top * .5)), ("fore" + s, 1 - low)]
    if bone in ("Lleg", "Rleg"):
        s = bone[0]
        top, low = sm(.86, .98), sm(.45, .55)
        return [("hips", top), ("leg" + s, low * (1 - top)), ("shin" + s, 1 - low)]
    return [(bone, np.ones(len(z)))]


def statue(height=4.2, pedestal=4.6):
    """Временный памятник: фигура в пальто на постаменте (точная версия на этапе 5)."""
    B = Builder()
    g = rgb("#8d7f78")
    B.box("concrete", (0, 0, -.3), (1, 0), (9, 9, .5), .2, color=rgb("#9a9590"))
    B.box("concrete", (0, 0, .2), (1, 0), (6.4, 6.4, .3), .2, color=rgb("#9a9590"))
    B.box("plaza", (0, 0, .5), (1, 0), (2.9, 2.9, pedestal - .8), .2, color=g)
    B.box("plaza", (0, 0, pedestal - .3), (1, 0), (3.2, 3.2, .3), .2, color=g)
    k = height / 1.78
    for m, _, p, n, c in body(coat=True, bronze=True):
        B.tris(m, p * k + np.array([0, 0, pedestal]), None, n, c)
    return B


def rigged(collection, material):
    """Персонаж со скелетом; кости смотрят вверх, чтобы оси были одинаковыми."""
    import bpy
    B = Builder()
    ws = []
    for m, bone, p, n, c in body():
        B.tris(m, p, None, n, c)
    ob = B.to_blender("person", (0, 0, 0), collection, material)
    co = np.empty(len(ob.data.vertices) * 3, "f4")
    ob.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    # вершины после слияния ищем по координатам части тела
    from scipy.spatial import cKDTree
    tree = cKDTree(co)
    for m, bone, p, n, c in body():
        q = p.reshape(-1, 3)
        idx = np.unique(np.concatenate(tree.query_ball_point(q, 2e-4)).astype(int))
        for b, w in weights(bone, co[idx]):
            g = ob.vertex_groups.get(b) or ob.vertex_groups.new(name=b)
            for i, v in zip(idx, w):
                if v > .001:
                    g.add([int(i)], float(v), "REPLACE")
    arm = bpy.data.armatures.new("rig")
    ao = bpy.data.objects.new("rig", arm)
    collection.objects.link(ao)
    bpy.context.view_layer.objects.active = ao
    bpy.ops.object.mode_set(mode="EDIT")
    for name, (parent, h) in BONES.items():
        e = arm.edit_bones.new(name)
        e.head, e.tail = h, (h[0], h[1], h[2] + .08)
        if parent: e.parent = arm.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.parent = ao
    ob.modifiers.new("rig", "ARMATURE").object = ao
    return ao
