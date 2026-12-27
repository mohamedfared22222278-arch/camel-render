"""The ready example: an emperor penguin built in layers on the sea ice. studio.py draws it when a story says "scene": "penguin".
Six shots, one per line of the story. Stretch or shorten a shot and its action stretches with it."""
import bpy, numpy as np
from math import sin, cos, pi, radians as rad
from mathutils import Vector, Matrix
FPS = 30
# ---- timing (seconds from the first picture) : one block per sentence
B = [0, 4.45, 8.1, 10.95, 15.75, 17.65, 21.7]; NF = int(round(B[-1] * FPS))
rng = np.random.default_rng(4)
def ez(x, a=0., b=1.): x = min(1, max(0, (x - a) / (b - a))); return x * x * (3 - 2 * x)
def lp(a, b, k): return np.array(a, float) + (np.array(b, float) - np.array(a, float)) * k
def lin(h): c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]; return tuple(x / 12.92 if x < .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (1,)
S = bpy.context.scene; COL = S.collection
# ---- the body: rings (height, centre x, half depth, half width); every layer is this shape, a bit smaller or bigger
RING = np.array([(.055, .0, .02, .03), (.075, .0, .09, .11), (.12, -.005, .15, .165), (.22, .0, .188, .202), (.35, .014, .204, .214), (.50, .018, .198, .204), (.65, .012, .174, .180), (.78, .008, .136, .142), (.87, .014, .100, .102), (.94, .022, .080, .078), (1.00, .032, .078, .071), (1.06, .040, .080, .068), (1.11, .038, .066, .056), (1.143, .032, .036, .031), (1.152, .030, .004, .004)])
def ring(z):
    z = np.asarray(z, float); R = RING; i = np.clip(np.searchsorted(R[:, 0], z) - 1, 0, len(R) - 2); a, b = R[i], R[i + 1]; pm, pp = R[np.maximum(i - 1, 0)], R[np.minimum(i + 2, len(R) - 1)]; h = (b[..., 0] - a[..., 0]); u = np.clip((z - a[..., 0]) / h, 0, 1)[..., None]
    m0 = (b - pm) / np.maximum(b[..., :1] - pm[..., :1], 1e-6) * h[..., None]; m1 = (pp - a) / np.maximum(pp[..., :1] - a[..., :1], 1e-6) * h[..., None]; return ((2 * u ** 3 - 3 * u ** 2 + 1) * a + (u ** 3 - 2 * u ** 2 + u) * m0 + (-2 * u ** 3 + 3 * u ** 2) * b + (u ** 3 - u ** 2) * m1)[..., 1:]
def surf(a, z, s=1., o=0.): q = ring(z); return np.stack([q[..., 0] + (q[..., 1] * s + o) * np.cos(a), (q[..., 2] * s + o) * np.sin(a), np.asarray(z, float) + 0 * np.asarray(a)], -1)
def sm(x, a, b): x = np.clip((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x)
def paint(a, z):          # feather colours by angle and height
    a = np.abs((a + pi) % (2 * pi) - pi); w = sm(a, 1.62 + .10 * np.sin(z * 9), 1.44 + .10 * np.sin(z * 9)) * sm(z, .905, .865); c = np.array(lin("#0d1220")[:3]) * (1 - w)[..., None] + np.array(lin("#f3f0ea")[:3]) * w[..., None]
    y = w * sm(z, .66, .84); c = c * (1 - y[..., None] * .75) + np.array(lin("#ffd06a")[:3]) * (y * .75)[..., None]
    e = np.exp(-((a - 1.28) / .36) ** 2 - ((z - .955 + .10 * (a - 1.28)) / .052) ** 2); e = sm(e, .28, .55); c = c * (1 - e[..., None]) + np.array(lin("#ffae1c")[:3]) * e[..., None]; g = sm(a, 1.75, 2.5) * (1 - w) * sm(z, .92, .8); return c + g[..., None] * np.array((.018, .026, .045))
# ---- materials
FOG = lin("#c9cfe2")
def mat(n, fog=.0, blend=False):
    m = bpy.data.materials.new(n); m.use_nodes = True; T = m.node_tree; N = T.nodes; N.clear(); O = N.new("ShaderNodeOutputMaterial")
    def t(k, **v):
        o = N.new("ShaderNode" + k)
        for a, b in v.items(): setattr(o, a, b)
        return o
    t.l = lambda a, b: T.links.new(a, b); t.N = N; b = t("BsdfPrincipled"); s = b.outputs[0]
    if fog: d = t("CameraData"); q = t("Math", operation="MULTIPLY"); q.inputs[1].default_value = -fog; t.l(d.outputs[1], q.inputs[0]); e = t("Math", operation="EXPONENT"); t.l(q.outputs[0], e.inputs[0]); em = t("Emission"); em.inputs[0].default_value = FOG; em.inputs[1].default_value = .82; x = t("MixShader"); t.l(e.outputs[0], x.inputs[0]); t.l(em.outputs[0], x.inputs[1]); t.l(s, x.inputs[2]); s = x.outputs[0]
    t.surf = s; t.out = O; t.l(s, O.inputs[0]); return m, t, b
def setb(b, **v):
    for k, x in v.items(): b.inputs[k.replace("_", " ")].default_value = x
def bump(t, b, src, k=.3, d=.01): q = t("Bump"); q.inputs["Strength"].default_value = k; q.inputs["Distance"].default_value = d; t.l(src, q.inputs["Height"]); t.l(q.outputs[0], b.inputs["Normal"]); return q
def tex(t, k, sc, **v): o = t("Tex" + k, **v); o.inputs["Scale"].default_value = sc; g = t("TexCoord"); t.l(g.outputs["Object"], o.inputs["Vector"]); return o
def reveal(m, t, name):          # everything above the line is not there yet, with a warm glowing edge
    g = t("NewGeometry"); xyz = t("SeparateXYZ"); t.l(g.outputs["Position"], xyz.inputs[0]); n = tex(t, "Noise", 22); v = t("Value"); v.name = v.label = "REV"; v.outputs[0].default_value = 9; a = t("Math", operation="MULTIPLY_ADD"); a.inputs[1].default_value = .06; t.l(n.outputs[0], a.inputs[0]); t.l(xyz.outputs[2], a.inputs[2]); c = t("Math", operation="SUBTRACT"); t.l(v.outputs[0], c.inputs[0]); t.l(a.outputs[0], c.inputs[1]); h = t("Math", operation="GREATER_THAN"); h.inputs[1].default_value = 0; t.l(c.outputs[0], h.inputs[0]); tr = t("BsdfTransparent"); x = t("MixShader"); t.l(h.outputs[0], x.inputs[0]); t.l(tr.outputs[0], x.inputs[1])
    e = t("Emission"); e.inputs[0].default_value = lin("#ffc27a"); e.inputs[1].default_value = 3.2; r = t("MapRange"); r.inputs[1].default_value = 0; r.inputs[2].default_value = .022; r.inputs[3].default_value = 1; r.inputs[4].default_value = 0; t.l(c.outputs[0], r.inputs[0]); y = t("MixShader"); t.l(r.outputs[0], y.inputs[0]); t.l(t.surf, y.inputs[1]); t.l(e.outputs[0], y.inputs[2]); t.l(y.outputs[0], x.inputs[2]); t.l(x.outputs[0], t.out.inputs[0]); REV.setdefault(name, []).append(v)
REV = {}
def vcol(t, b): a = t("Attribute"); a.attribute_name = "col"; t.l(a.outputs[0], b.inputs["Base Color"])
mB, t, b = mat("bone"); setb(b, Base_Color=lin("#e9dfc9"), Roughness=.5, Subsurface_Weight=.12, Subsurface_Radius=(.02, .012, .008)); bump(t, b, tex(t, "Noise", 60).outputs[0], .25, .004)
mM, t, b = mat("muscle"); vcol(t, b); setb(b, Roughness=.36, Coat_Weight=.35, Coat_Roughness=.25, Subsurface_Weight=.10, Subsurface_Radius=(.03, .008, .006)); at = t("Attribute"); at.attribute_name = "st"; w = t("Math", operation="SINE"); t.l(at.outputs["Fac"], w.inputs[0]); bump(t, b, w.outputs[0], .55, .003); reveal(mM, t, "mus")
mF, t, b = mat("fat"); setb(b, Base_Color=lin("#ffcf6e"), Roughness=.30, Subsurface_Weight=.45, Subsurface_Radius=(.04, .022, .008), Coat_Weight=.5, Coat_Roughness=.18); bump(t, b, tex(t, "Noise", 45).outputs[0], .3, .005)
mS, t, b = mat("skin", .012); vcol(t, b); setb(b, Roughness=.55, Sheen_Weight=.25, Sheen_Roughness=.4); reveal(mS, t, "fea")
mFe, t, b = mat("feather"); vcol(t, b); setb(b, Roughness=.46, Sheen_Weight=.35, Sheen_Roughness=.35); reveal(mFe, t, "fea")
mP, t, b = mat("pouch"); setb(b, Base_Color=lin("#e58f86"), Roughness=.42, Subsurface_Weight=.4, Subsurface_Radius=(.04, .014, .01)); bump(t, b, tex(t, "Noise", 30).outputs[0], .25, .006)
mE, t, b = mat("egg"); setb(b, Base_Color=lin("#f2ead9"), Roughness=.42, Subsurface_Weight=.25, Subsurface_Radius=(.03, .02, .01)); bump(t, b, tex(t, "Noise", 90).outputs[0], .2, .002)
mK, t, b = mat("dark"); setb(b, Base_Color=lin("#141821"), Roughness=.42, Coat_Weight=.3); bump(t, b, tex(t, "Voronoi", 90).outputs[0], .35, .003)
mBk, t, b = mat("beak"); vcol(t, b); setb(b, Roughness=.25, Coat_Weight=.5)
mEy, t, b = mat("eye"); setb(b, Base_Color=lin("#1a0c06"), Roughness=.05, Coat_Weight=1)
mW, t, b = mat("frost"); setb(b, Base_Color=lin("#dff1ff"), Roughness=.25, Transmission_Weight=.2); setb(b, Emission_Color=lin("#a8dcff"), Emission_Strength=.55)
def tube_mat(n, c, e):
    m, t, b = mat(n); setb(b, Base_Color=lin(c), Roughness=.25, Coat_Weight=.6); a = t("Attribute"); a.attribute_name = "u"; v = t("Value"); v.name = "PH"; s = t("Math", operation="MULTIPLY_ADD"); s.inputs[1].default_value = 34.; t.l(a.outputs["Fac"], s.inputs[0]); t.l(v.outputs[0], s.inputs[2]); q = t("Math", operation="SINE"); t.l(s.outputs[0], q.inputs[0]); r = t("MapRange"); r.inputs[1].default_value = .1; r.inputs[2].default_value = 1; r.inputs[3].default_value = .5; r.inputs[4].default_value = 4.2; t.l(q.outputs[0], r.inputs[0]); setb(b, Emission_Color=lin(e)); t.l(r.outputs[0], b.inputs["Emission Strength"]); return m, v
mAr, PA = tube_mat("artery", "#d3122a", "#ff3a2c"); mVe, PV = tube_mat("vein", "#1d4fd0", "#2f86ff")
mLg, t, b = mat("leg"); setb(b, Base_Color=lin("#ffd9cc"), Roughness=.15, Alpha=.16, Coat_Weight=.6); mLg.surface_render_method = "BLENDED"
# ---- mesh helpers: everything ends up as (points, faces, attributes)
def obj(n, P, F, m, smooth=True, **at):
    me = bpy.data.meshes.new(n); me.from_pydata(np.asarray(P, float).tolist(), [], F); me.materials.append(m); me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    for k, v in at.items(): v = np.asarray(v, np.float32); a = me.attributes.new(k, "FLOAT_COLOR" if v.ndim == 2 else "FLOAT", "POINT"); a.data.foreach_set("color" if v.ndim == 2 else "value", (np.c_[v, np.ones(len(v))] if v.ndim == 2 else v).astype(np.float32).ravel())
    o = bpy.data.objects.new(n, me); COL.objects.link(o); return o
def grid(nu, nv, wrap=False, o=0): w = nu if wrap else nu - 1; return [(o + j * nu + i, o + j * nu + (i + 1) % nu, o + (j + 1) * nu + (i + 1) % nu, o + (j + 1) * nu + i) for j in range(nv - 1) for i in range(w)]
class Mesh_:
    def __init__(s): s.P, s.F, s.A, s.n = [], [], {}, 0
    def add(s, P, F, **a):
        P = np.asarray(P, float).reshape(-1, 3); s.P.append(P); s.F += [tuple(i + s.n for i in f) for f in F]; s.n += len(P)
        for k, v in a.items(): v = np.asarray(v, float); s.A.setdefault(k, []).append(np.broadcast_to(v, (len(P),) + v.shape[-1:] if v.ndim == 2 or (v.ndim == 1 and len(v) == 3) else (len(P),)))
        return s
    def obj(s, n, m, **k): return obj(n, np.vstack(s.P), s.F, m, **{a: np.concatenate(v) for a, v in s.A.items()}, **k)
def tube(C, r, n=12, **k):          # smooth tube through points; r = one or many radii
    C = np.asarray(C, float); m = max(4, 8 * (len(C) - 1)); u = np.linspace(0, len(C) - 1, m); i = np.minimum(u.astype(int), len(C) - 2); f = (u - i)[:, None]; p0, p1, p2, p3 = C[np.maximum(i - 1, 0)], C[i], C[i + 1], C[np.minimum(i + 2, len(C) - 1)]; Q = .5 * (2 * p1 + (p2 - p0) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f ** 2 + (3 * p1 - p0 - 3 * p2 + p3) * f ** 3); R = np.interp(u, np.linspace(0, len(C) - 1, np.size(r)), np.atleast_1d(r)) if np.size(r) > 1 else np.full(m, float(np.ravel(r)[0]))
    T = np.gradient(Q, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]; up = np.array((0, 0, 1.)) if abs(T[0][2]) < .8 else np.array((1., 0, 0)); X = np.cross(T, up); X /= np.linalg.norm(X, axis=1)[:, None]; Y = np.cross(T, X); a = np.linspace(0, 2 * pi, n + 1)[:-1]; e = R.copy(); e[0] = e[-1] = 1e-4
    P = Q[:, None] + (X[:, None] * np.cos(a)[None, :, None] + Y[:, None] * np.sin(a)[None, :, None]) * e[:, None, None]; return P.reshape(-1, 3), grid(n, m, True), np.repeat(np.linspace(0, 1, m), n)
def ball(c, r, n=14, m=9): a = np.linspace(0, 2 * pi, n + 1)[:-1]; q = np.linspace(0.001, pi - .001, m); P = np.stack([np.sin(q)[:, None] * np.cos(a), np.sin(q)[:, None] * np.sin(a), -np.cos(q)[:, None] * np.ones(n)], -1).reshape(-1, 3) * np.asarray(r, float) + np.asarray(c, float); return P, grid(n, m, True)
MIR = np.array((1, -1, 1.))
# ---- bones
M = Mesh_(); SP = [(-.10, 0, .14), (-.115, 0, .24), (-.10, 0, .38), (-.095, 0, .52), (-.085, 0, .66), (-.050, 0, .77), (.012, 0, .85), (.022, 0, .93), (.000, 0, 1.02)]
Q, _, _ = tube(SP, .01, 4); Q = Q.reshape(-1, 4, 3).mean(1); s_ = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
for i in range(30): c = np.array([np.interp((i + .5) / 30 * s_[-1], s_, Q[:, k]) for k in range(3)]); w = .019 if i < 20 else .014; M.add(*ball(c, (w, w * 1.15, .013))); d = -.026 if i < 24 else -.016; M.add(*tube([c, c + (d, 0, -.012)], [.006, .003], 6)[:2])
for i in range(9):
    z = .36 + i * .042; z0 = z + .035; w = .68 + .02 * sin(i)
    for sgn in (1, -1):
        A = np.linspace(pi * .97, .42 + .05 * i * (i > 5), 8); Zr = z0 - .075 * np.sin(np.linspace(0, pi * .8, 8)); P = surf(A, Zr, w); P[:, 1] *= sgn; P[0] = (-.09, sgn * .012, z0); M.add(*tube(P, [.0075, .0095, .0085, .006], 9)[:2])
kl = [(.150, .33), (.166, .42), (.160, .52), (.140, .62), (.115, .68)]
for i in range(len(kl) - 1): M.add(*tube([(kl[i][0], 0, kl[i][1]), (kl[i + 1][0], 0, kl[i + 1][1])], .012, 8)[:2])
nk = 14; zz = np.linspace(.36, .64, nk); xo = np.interp(zz, [k[1] for k in kl], [k[0] for k in kl]); kd = .055 * np.sin(np.linspace(.25, pi * .86, nk)); KP = np.concatenate([np.stack([xo - .06, 0 * zz + s * .012, zz], -1) for s in (1, -1)] + [np.stack([xo - .06 + kd + .035, 0 * zz + s * .003, zz], -1) for s in (1, -1)]); g_ = lambda a, b: [(a * nk + i, a * nk + i + 1, b * nk + i + 1, b * nk + i) for i in range(nk - 1)]; M.add(KP, g_(0, 2) + g_(3, 1) + g_(2, 3) + g_(1, 0))
M.add(*ball((.040, 0, 1.078), (.066, .050, .052), 20, 13)); M.add(*tube([(.085, 0, 1.062), (.15, 0, 1.058), (.205, 0, 1.040)], [.026, .013, .003], 10)[:2]); M.add(*tube([(.05, 0, 1.030), (.13, 0, 1.032), (.19, 0, 1.026)], [.016, .008, .003], 8)[:2]); EYB = Mesh_()
for sg in (1, -1):
    m = lambda *p: [np.array(q) * (1, sg, 1) for q in p]
    M.add(*tube(m((.012, .035, .80), (-.02, .105, .795), (-.055, .13, .72), (-.06, .11, .60)), [.012, .017, .017, .006], 9)[:2]); M.add(*tube(m((.10, .02, .67), (.055, .11, .77), (.0, .150, .79)), [.007, .008, .010], 8)[:2])
    M.add(*tube(m((.0, .160, .79), (-.018, .205, .69), (-.022, .212, .655)), [.015, .013, .016], 9)[:2]); M.add(*tube(m((-.022, .212, .65), (-.024, .218, .55)), [.012, .012], 8)[:2]); M.add(*tube(m((-.045, .212, .645), (-.044, .216, .55)), [.009, .009], 8)[:2]); M.add(*tube(m((-.026, .218, .545), (-.018, .214, .47), (-.004, .206, .40)), [.011, .010, .004], 8)[:2]); M.add(*tube(m((-.044, .217, .545), (-.036, .214, .48), (-.022, .208, .43)), [.008, .007, .003], 8)[:2])
    M.add(*tube(m((-.06, .05, .40), (-.09, .075, .28), (-.085, .055, .18)), [.022, .034, .012], 10)[:2]); M.add(*tube(m((-.05, .082, .31), (.045, .115, .275)), [.017, .014], 9)[:2]); M.add(*ball(np.array((.052, .115 * sg, .268)), .02)); M.add(*tube(m((.048, .113, .262), (-.012, .092, .135)), [.016, .012], 9)[:2]); M.add(*tube(m((.052, .126, .255), (.0, .104, .16)), [.006, .004], 7)[:2]); M.add(*ball(np.array((-.014, .09 * sg, .128)), .018)); M.add(*tube(m((-.012, .09, .125), (.022, .083, .042)), [.019, .016, .018], 10)[:2])
    for k, (dx, dy) in enumerate(((.125, -.036), (.142, .004), (.120, .044))):
        M.add(*tube(m((.024, .083 + dy * .2, .036), (.024 + dx * .5, .083 + dy * .6, .040), (.024 + dx, .083 + dy, .016)), [.012, .011, .009, .006], 9)[:2]); M.add(*ball((.024 + dx * .5, (.083 + dy * .6) * sg, .039), .0125, 10, 7))
BONE = M.obj("Bones", mB)
for sg in (1, -1): EYB.add(*ball((.072, .046 * sg, 1.078), .0145))
EYEB = EYB.obj("EyesIn", mEy)
# ---- muscles: long spindles lying on the body, striped along their length
M = Mesh_(); RED, TEN = np.array(lin("#a3141c")[:3]), np.array(lin("#efe3d3")[:3])
def mus(A, Z, w, th=.018, s=.84, tint=0., ns=26, nw=9, tl=(.10, .10)):          # path given as angles + heights
    for sg in (1, -1):
        u = np.linspace(0, 1, ns); a = np.interp(u, np.linspace(0, 1, len(A)), A); z = np.interp(u, np.linspace(0, 1, len(Z)), Z); c = surf(a * sg, z, s * (.90 if z.max() < .82 else 1)); T = np.gradient(c, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]; N = c - np.stack([ring(z)[:, 0], 0 * z, z], -1); N -= (N * T).sum(1)[:, None] * T; N /= np.linalg.norm(N, axis=1)[:, None] + 1e-9; Bn = np.cross(T, N); f = np.maximum(.05, np.sin(pi * np.clip(u * .96 + .02, 0, 1)) ** .62); v = np.linspace(-1, 1, nw)
        top = c[:, None] + Bn[:, None] * (v[None, :, None] * w * f[:, None, None]) + N[:, None] * (np.sqrt(np.maximum(0, 1 - v ** 2))[None, :, None] * th * f[:, None, None]); k = np.clip(np.maximum(1 - u / tl[0], 1 - (1 - u) / tl[1]), 0, 1) ** 1.3; sh = .86 + .28 * rng.random(); cc = (RED * sh * (1 + tint))[None] * (1 - k)[:, None] + TEN[None] * k[:, None]; cc = np.repeat(cc, nw, 0) * np.tile(.70 + .36 * np.sqrt(1 - v ** 2), ns)[:, None]; F = grid(nw, ns); F = F if sg < 0 else [q[::-1] for q in F]; M.add(top.reshape(-1, 3), F, col=cc, st=np.tile(v * w * 900, ns) + np.repeat(np.sin(u * 5) * 2, nw)); COUNT[0] += 1
COUNT = [0]
for i in range(7): mus([.10 + i * .02, .42 + i * .13, 1.05 + i * .10], [.30 + i * .048, .48 + i * .036, .74 - i * .004], .032 + .002 * (i < 4), .030, .86)          # breast
for i in range(5): mus([2.95 - i * .20, 2.85 - i * .24, 2.6 - i * .22], [.16 + i * .015, .42, .76 - i * .02], .026, .020, .85, -.08)          # back
for i in range(5): mus([1.35 + i * .17, 1.55 + i * .16, 1.85 + i * .12], [.24 + i * .03, .44 + i * .02, .70], .024, .017, .855, .05)          # flank
for i in range(4): mus([.10 + i * .22, .16 + i * .24, .30 + i * .26], [.14, .25, .37], .030, .018, .86, .08, tl=(.18, .15))          # belly
for i in range(3): mus([1.0 + i * .32, 1.2 + i * .30, 1.5 + i * .25], [.13, .21, .36], .034, .028, .84)          # thigh
for i in range(6): mus([.15 + i * .56, .10 + i * .57, .22 + i * .54], [.74, .87, 1.0], .019, .014, .86, -.03)          # neck
for i in range(4): mus([.55 + i * .55, .95 + i * .45, 1.4 + i * .4], [1.01, 1.055, 1.09], .014, .010, .90, .04, 16, 7)          # head
for sg in (1, -1):          # flipper muscles
    for i in range(3): P, F, u = tube([np.array(q) * (1, sg, 1) for q in ((.004 - i * .018, .168, .775), (-.012 - i * .016, .222, .65), (-.012 - i * .010, .222, .50))], [.008, .019, .015, .004], 10); k = np.clip(np.maximum(1 - u / .12, (u - .7) / .3), 0, 1); M.add(P, F, col=RED[None] * (1 - k)[:, None] * .95 + TEN[None] * k[:, None], st=u * 0 + np.tile(np.arange(10) * 2.6, len(u) // 10)); COUNT[0] += 1
MUSC = M.obj("Muscles", mM)
# ---- fat: a shell of soft globules that fills from the bottom up
nF = 520; g = np.arange(nF) + .5; Zf = .105 + .77 * (g / nF) ** .92; Af = g * 2.399963; Rf = .029 - .010 * sm(Zf, .6, .88); C = surf(Af, Zf, .825 - .09 * (1 - sm(Zf, .10, .24))); fp, ff = ball((0, 0, 0), 1, 10, 7); FN = C - np.stack([ring(Zf)[:, 0], 0 * Zf, Zf], -1); FN /= np.linalg.norm(FN, axis=1)[:, None]; jr = rng.uniform(.88, 1.1, (nF, 3)); FP = (fp[None] * (Rf[:, None] * jr)[:, None]); FATP = C[:, None] + FP; FAT = obj("Fat", FATP.reshape(-1, 3), [tuple(i * len(fp) + q for q in f) for i in range(nF) for f in ff], mF); FO = (Zf - Zf.min()) / np.ptp(Zf) + rng.uniform(-.05, .05, nF)
# ---- skin + thousands of small feathers, coloured by place
def body(n, m, nu=72, nv=110, s=1.): z = np.r_[np.linspace(.056, .1515 + 1, nv)]; a = np.linspace(0, 2 * pi, nu + 1)[:-1]; A, Z = np.meshgrid(a, z); return obj(n, surf(A, Z, s).reshape(-1, 3), grid(nu, nv, True), m, col=paint(A, Z).reshape(-1, 3))
SKIN = body("Skin", mS, s=.985); nf = 30000; g = np.arange(nf) + .5; u = g / nf; Z = np.interp(u, np.cumsum(np.r_[0, np.ones(400)]) / 400, np.interp(np.linspace(0, 1, 401), (lambda c: c / c[-1])(np.cumsum(ring(np.linspace(.07, 1.145, 400))[:, 1] + .012)), np.linspace(.07, 1.145, 400))) if True else 0; A = g * 2.399963; lf = .024 - .013 * sm(Z, .8, .98); P0 = surf(A, Z, .985, .001); P1 = surf(A, np.maximum(.045, Z - lf), .985, .0045 + rng.uniform(0, .0022, nf)); PM = surf(A, np.maximum(.05, Z - lf * .55), .985, .0050); d = np.stack([-np.sin(A), np.cos(A), 0 * A], -1) * (lf * .30)[:, None]; V = np.stack([P0 - d * .5, P0 + d * .5, PM + d, P1, PM - d], 1); cf = paint(A, Z) * rng.uniform(.80, 1.12, nf)[:, None]; FEA = obj("Feathers", V.reshape(-1, 3), [tuple(5 * i + k for k in range(5)) for i in range(nf)], mFe, col=np.repeat(cf, 5, 0) * np.tile([.72, .72, 1, 1.15, 1], nf)[:, None])
def flip(m, name):
    M = Mesh_()
    for sg in (1, -1):
        nz, na = 26, 22; v = np.linspace(0, 1, nz); a = np.linspace(0, 2 * pi, na + 1)[:-1]; w = np.interp(v, [0, .12, .35, .7, .92, 1], [.030, .048, .060, .050, .030, .004]); th = np.interp(v, [0, .3, 1], [.024, .014, .003]); cx = np.interp(v, [0, .5, 1], [.0, -.035, -.012]); cy = np.interp(v, [0, .25, .7, 1], [.150, .212, .232, .214]); cz = .82 - .44 * v; P = np.stack([cx[:, None] + w[:, None] * np.cos(a), (cy[:, None] + th[:, None] * np.sin(a)) * sg, cz[:, None] + 0 * a], -1); o_ = np.sin(a) > -.25; c = np.where(o_[None, :, None], np.array(lin("#10151f")[:3]), np.array(lin("#ece7de")[:3])) * np.ones((nz, 1, 1)); M.add(P.reshape(-1, 3), grid(na, nz, True) if sg > 0 else [q[::-1] for q in grid(na, nz, True)], col=c.reshape(-1, 3))
    return M.obj(name, m)
FLIP = flip(mS, "Flippers"); M = Mesh_(); P, F, u = tube([(.100, 0, 1.066), (.155, 0, 1.066), (.212, 0, 1.040), (.232, 0, 1.026)], [.026, .0135, .007, .002], 14); M.add(P, F, col=np.array(lin("#12151c")[:3])); P, F, u = tube([(.098, 0, 1.046), (.150, 0, 1.047), (.205, 0, 1.030)], [.020, .0095, .003], 12); M.add(P, F, col=np.array(lin("#e0705a")[:3])); BEAK = M.obj("Beak", mBk); M = Mesh_()
for sg in (1, -1): M.add(*ball((.082, .060 * sg, 1.078), .0085))
EYES = M.obj("Eyes", mEy); TAIL = Mesh_().add(*tube([(-.12, 0, .13), (-.19, 0, .065), (-.235, 0, .022)], [.05, .03, .012], 12)[:2]).obj("Tail", mK)
def feet(name):
    M = Mesh_()
    for sg in (1, -1):
        M.add(*tube([np.array(q) * (1, sg, 1) for q in ((-.01, .09, .13), (.02, .083, .05))], [.036, .030], 14)[:2]); M.add(*ball((.035, .083 * sg, .034), (.045, .040, .026), 16, 10))
        for dx, dy in ((.125, -.036), (.142, .004), (.120, .044)): M.add(*tube([np.array(q) * (1, sg, 1) for q in ((.03, .083 + dy * .2, .036), (.024 + dx * .5, .083 + dy * .65, .036), (.024 + dx, .083 + dy, .018))], [.022, .020, .013], 12)[:2]); M.add(*tube([np.array(q) * (1, sg, 1) for q in ((.020 + dx, .083 + dy, .022), (.046 + dx, .083 + dy * 1.05, .006))], [.008, .002], 8)[:2])
    return M.obj(name, mK)
FEET = feet("Feet")
# ---- blood: warm goes down, cold comes back up right beside it
art, ven, leg, fro = Mesh_(), Mesh_(), Mesh_(), Mesh_()
for sg in (1, -1):
    n = 26; k = np.linspace(0, 1, n); cx = np.interp(k, [0, .30, .72, 1], [.040, .012, -.010, .024]); cy = np.interp(k, [0, .30, .72, 1], [.108, .100, .092, .084]); cz = np.interp(k, [0, .30, .72, 1], [.30, .215, .125, .050]); w = .026 * np.sin(pi * np.clip(k * 1.05, 0, 1)) ** .5; a = k * 15
    for M_, ph in ((art, 0), (ven, pi)):
        P = np.stack([cx + w * np.cos(a + ph) + .004, (cy + w * np.sin(a + ph)) * sg, cz], -1); q, f, u = tube(P, .0066, 10); M_.add(q, f, u=u if M_ is art else 1 - u)
        for dx, dy in ((.110, -.034), (.128, .004), (.106, .040)): o_ = .006 if M_ is art else -.006; q, f, u = tube([P[-1], np.array((.045, (.083 + dy * .3 + o_) * sg, .052)), np.array((.024 + dx * .6, (.083 + dy * .7 + o_) * sg, .047)), np.array((.024 + dx, (.083 + dy + o_ * .5) * sg, .026))], [.0055, .0045, .0030, .0015], 8); M_.add(q, f, u=(1 + u * .8) if M_ is art else (-u * .8))
    leg.add(*tube([np.array(q) * (1, sg, 1) for q in ((.05, .112, .32), (.02, .102, .22), (-.012, .092, .128), (.024, .083, .05))], [.055, .050, .042, .046], 20)[:2]); leg.add(*ball((.035, .083 * sg, .036), (.055, .046, .030), 18, 11))
    for dx, dy in ((.125, -.036), (.142, .004), (.120, .044)): leg.add(*tube([np.array(q) * (1, sg, 1) for q in ((.03, .083 + dy * .2, .038), (.024 + dx * .5, .083 + dy * .65, .038), (.028 + dx, .083 + dy, .018))], [.024, .021, .013], 14)[:2])
ART, VEN, LEG = art.obj("Artery", mAr), ven.obj("Vein", mVe), leg.obj("Leg", mLg)
nfz = 900; bv = np.empty(len(BONE.data.vertices) * 3); BONE.data.vertices.foreach_get("co", bv); bv = bv.reshape(-1, 3); low = bv[(bv[:, 2] < .17)]; pk = low[rng.integers(0, len(low), nfz)]; tet = np.array([(1, 1, 1), (-1, -1, 1), (-1, 1, -1), (1, -1, -1)]) * .6; FRO = obj("Frost", np.zeros((nfz * 4, 3)), [(4 * i + a, 4 * i + b, 4 * i + c) for i in range(nfz) for a, b, c in ((0, 1, 2), (0, 2, 3), (0, 3, 1), (1, 3, 2))], mW, False); fs = rng.uniform(.0025, .0075, nfz); fo = pk[:, 2] / .17 + rng.uniform(-.12, .12, nfz)
# ---- egg, warm fold, chick
EGG = obj("Egg", ball((0, 0, 0), (.047, .043, .062), 40, 28)[0] * np.array((1, 1, 1)), ball((0, 0, 0), 1, 40, 28)[1], mE)
na, nz_ = 44, 26; pa = np.linspace(-1.15, 1.15, na); POUCH = obj("Pouch", np.zeros((na * nz_, 3)), grid(na, nz_), mP); POUCH.modifiers.new("s", "SOLIDIFY").thickness = .010
M = Mesh_(); gy = np.array(lin("#a4abbb")[:3]); P, F = ball((0, 0, .055), (.052, .056, .062), 30, 20); M.add(P, F, col=gy); P, F = ball((.012, 0, .128), (.034, .033, .034), 26, 18); fc = sm(P[:, 0], .010, .022) * sm(P[:, 2], .158, .146); blk = np.array(lin("#12151c")[:3]); wh = np.array(lin("#f4f1ea")[:3]); M.add(P, F, col=blk * (1 - fc[:, None]) + wh * fc[:, None]); P, F, u = tube([(.040, 0, .124), (.062, 0, .118)], [.009, .002], 8); M.add(P, F, col=blk)
for sg in (1, -1): P, F, u = tube([(.0, .052 * sg, .085), (-.004, .066 * sg, .05)], [.014, .006], 9); M.add(P, F, col=gy * .85)
mCh, t, b = mat("chick"); vcol(t, b); setb(b, Roughness=.9, Sheen_Weight=.8, Emission_Color=(.55, .60, .72, 1), Emission_Strength=.03); bump(t, b, tex(t, "Noise", 260).outputs[0], .9, .006); CHICK = M.obj("Chick", mCh); CEYE = Mesh_().add(*ball((.036, .017, .136), .0052)).add(*ball((.036, -.017, .136), .0052)).obj("ChickEyes", mEy)
# ---- the head can bow: one shape key on everything that has a head
def bow(o, deg=34, z0=.80, z1=1.0):
    n = len(o.data.vertices); P = np.empty(n * 3, np.float32); o.data.vertices.foreach_get("co", P); P = P.reshape(-1, 3); w = sm(P[:, 2], z0, z1); a = rad(deg) * w; c = np.array((.0, 0, .86)); q = P - c; R_ = np.stack([q[:, 0] * np.cos(a) + q[:, 2] * np.sin(a), q[:, 1], -q[:, 0] * np.sin(a) + q[:, 2] * np.cos(a)], -1) + c; o.shape_key_add(name="Basis"); k = o.shape_key_add(name="bow"); k.data.foreach_set("co", R_.astype(np.float32).ravel()); k.slider_min = -1
HEADY = [BONE, EYEB, MUSC, SKIN, FEA, BEAK, EYES]; [bow(o) for o in HEADY]
ROOT = bpy.data.objects.new("ROOT", None); COL.objects.link(ROOT); ALL = [BONE, EYEB, MUSC, FAT, SKIN, FEA, FLIP, BEAK, EYES, TAIL, FEET, ART, VEN, LEG, POUCH]
for o in [BONE, EYEB, MUSC, FAT, SKIN, FEA, FLIP, BEAK, EYES, TAIL, POUCH]: o.parent = ROOT
# ---- sea ice, ridges, far icebergs, snow in the air
def fbm(x, y, sd=0):
    r = np.random.default_rng(sd); h = 0
    for i in range(7): f = .35 * 1.9 ** i; a = r.uniform(0, 2 * pi); h = h + np.sin(x * f * cos(a) + y * f * sin(a) + r.uniform(0, 6)) * np.cos(x * f * sin(a) * .7 - y * f * cos(a) * .7 + r.uniform(0, 6)) / 1.7 ** i
    return h
def H(x, y): r = np.hypot(x, y); return .030 * fbm(x * 1.5, y * 1.5, 1) * sm(r, .25, 1.3) + .55 * np.maximum(0, fbm(x * .16, y * .16, 5) - .2) * sm(r, 6, 16)
q = np.linspace(-1, 1, 420); g1 = np.sign(q) * (np.abs(q) ** 2.6 * 90 + np.abs(q) * 1.4); GX, GY = np.meshgrid(g1, g1); GZ = H(GX, GY); mI, t, b = mat("ice", .018); setb(b, Roughness=.55, Subsurface_Weight=.25, Subsurface_Radius=(.03, .06, .10)); n1 = tex(t, "Noise", 1.1); n1.inputs["Detail"].default_value = 6; rp = t("ValToRGB"); rp.color_ramp.elements[0].position = .42; rp.color_ramp.elements[1].position = .62; rp.color_ramp.elements[0].color = lin("#a9c6e6"); rp.color_ramp.elements[1].color = lin("#f2f5fb"); t.l(n1.outputs[0], rp.inputs[0]); t.l(rp.outputs[0], b.inputs["Base Color"]); rr = t("MapRange"); rr.inputs[1].default_value = .42; rr.inputs[2].default_value = .6; rr.inputs[3].default_value = .16; rr.inputs[4].default_value = .75; t.l(n1.outputs[0], rr.inputs[0]); t.l(rr.outputs[0], b.inputs["Roughness"]); n2 = tex(t, "Noise", 28); n2.inputs["Detail"].default_value = 8; bump(t, b, n2.outputs[0], .35, .02); obj("Ice", np.stack([GX, GY, GZ], -1).reshape(-1, 3), grid(420, 420), mI)
def block(c, s, sd):          # chipped ice block: a rounded, jittered box
    r = np.random.default_rng(sd); P, F = ball((0, 0, 0), 1, 22, 14); d = r.normal(size=(11, 3)); d /= np.linalg.norm(d, axis=1)[:, None]; h = r.uniform(.45, .85, 11); k = (P @ d.T) / h; P = P / np.maximum(1, k.max(1))[:, None]; return P * s + c, F
mBg, t, b = mat("berg", .016); setb(b, Base_Color=lin("#cfe2f5"), Roughness=.4, Subsurface_Weight=.3, Subsurface_Radius=(.2, .4, .8)); bump(t, b, tex(t, "Noise", 3).outputs[0], .5, .08); M = Mesh_(); r_ = np.random.default_rng(12)
for i in range(70): a = r_.uniform(0, 2 * pi); d = 2.6 + 26 * r_.random() ** 1.6; s = (.05 + .018 * d) * r_.uniform(.5, 1.5); x, y = d * cos(a), d * sin(a); M.add(*block((x, y, float(H(np.array(x), np.array(y))) + s * .2), np.array((r_.uniform(.8, 1.6), r_.uniform(.8, 1.5), r_.uniform(.6, 1.3))) * s, i))
for i in range(26): a = i / 26 * 2 * pi + r_.uniform(-.1, .1); d = r_.uniform(52, 80); M.add(*block((d * cos(a), d * sin(a), 1), np.array((r_.uniform(6, 15), r_.uniform(5, 12), r_.uniform(3, 11))), 200 + i))
M.obj("Blocks", mBg, smooth=False); mSn, t, b = mat("snow"); setb(b, Base_Color=(1, 1, 1, 1), Emission_Color=(1, .96, .92, 1), Emission_Strength=.55); NS = 2600; sp = rng.uniform((-3.5, -3.5, 0), (3.5, 3.5, 2.6), (NS, 3)); sz = rng.uniform(.0016, .0052, NS); vel = np.stack([rng.uniform(-1.5, -.7, NS), rng.uniform(-.2, .3, NS), rng.uniform(-.35, -.08, NS)], -1); octa = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float); SNOW = obj("SnowAir", np.zeros((NS * 6, 3)), [tuple(6 * i + q for q in f) for i in range(NS) for f in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5))], mSn)
# ---- the other dads
mS2, mF2 = mS.copy(), mFe.copy()
for m_ in (mS2, mF2): [setattr(n_.outputs[0], 'default_value', 9.) for n_ in m_.node_tree.nodes if n_.type == 'VALUE']
COLN = []; r_ = np.random.default_rng(8)
for i in range(46):
    x, y = -1.9 - 11 * r_.random() ** 1.3, r_.uniform(-6.5, 6.5); y += .7 * np.sign(y) if abs(y) < .5 else 0; e = bpy.data.objects.new("col", None); COL.objects.link(e); e.location = (x, y, float(H(np.array(x), np.array(y)))); e.rotation_euler = (0, 0, r_.uniform(-.7, .7)); e.scale = [r_.uniform(.9, 1.06)] * 3; COLN.append((e, r_.uniform(0, 6)))
    for o in (SKIN, FLIP, BEAK, EYES, FEET, TAIL) + ((FEA,) if x > -3.6 else ()): q = o.copy(); q.parent = e; q.material_slots[0].link = 'OBJECT'; q.material_slots[0].material = {'skin': mS2, 'feather': mF2}.get(o.active_material.name, o.active_material); COL.objects.link(q)
COLO = [o for o in COL.objects if o.parent and o.parent.name.startswith("col")]
# ---- light and sky: low sun from behind on the left, cold sky above
w = bpy.data.worlds.new("w"); S.world = w; w.use_nodes = True; T = w.node_tree; bg = T.nodes["Background"]; g = T.nodes.new("ShaderNodeTexCoord"); sx = T.nodes.new("ShaderNodeSeparateXYZ"); T.links.new(g.outputs["Generated"], sx.inputs[0]); cr = T.nodes.new("ShaderNodeValToRGB"); T.links.new(sx.outputs[2], cr.inputs[0]); T.links.new(cr.outputs[0], bg.inputs[0]); E = cr.color_ramp; E.elements[0].position = 0.; E.elements[0].color = lin("#f3d3c4"); E.elements[1].position = 1.; E.elements[1].color = lin("#28508f")
for p_, c_ in ((.05, "#eccfd0"), (.16, "#b9c3e0"), (.42, "#6c97cf")): E.elements.new(p_).color = lin(c_)
bg.inputs[1].default_value = .62
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 4.4; sun.color = (1, .80, .60); sun.angle = .02; SU = bpy.data.objects.new("sun", sun); COL.objects.link(SU); fill = bpy.data.lights.new("fill", "AREA"); fill.size = 2.4; fill.energy = 46; fill.color = (.80, .90, 1); FI = bpy.data.objects.new("fill", fill); COL.objects.link(FI)
CD = bpy.data.cameras.new("c"); CO = bpy.data.objects.new("c", CD); COL.objects.link(CO); S.camera = CO; CD.clip_start = .02; CD.clip_end = 400; print("animal ready: muscles %d, fat %d, feathers %d" % (COUNT[0], nF, nf), flush=True)
def show(L, on): [setattr(o, "hide_render", not on) for o in L]
def co(o, P): o.data.vertices.foreach_set("co", np.asarray(P, np.float32).ravel()); o.data.update()
TALL = [False]; NEAR = [.92, 1.05, .86, 1.1, .80, .86]          # in a tall picture the camera stands a little closer or further
def apply(t):
    i = max(j for j in range(len(B) - 1) if t >= B[j] - 1e-6); s = t - B[i]; k = s / (B[i + 1] - B[i]); e_ = ez(k); q = dict(cam=(0, 0, 0), aim=(0, 0, 0), lens=50, f=0, bow=.05 * sin(t * 1.1), sun=(-.62, .62, .34), storm=.25, mus=-1., fat=-1., fea=-1., frost=0., blood=0, egg=None, pouch=0., chick=0, col=0)
    if i == 0: q.update(cam=lp((1.80, -1.42, .34), (.98, -1.36, .22), ez(k, .25, 1)), aim=lp((0, 0, .58), (.03, 0, .27), ez(k, .3, 1)), lens=32, frost=ez(s, 2.7, 4.3))
    elif i == 1: q.update(cam=lp((.62, -.46, .22), (.50, -.60, .16), e_), aim=lp((.03, -.05, .17), (.04, -.04, .12), e_), lens=44, frost=1 - ez(s, .5, 2.4), blood=1, f=5.6)
    elif i == 2: m_ = ez(s, 0, .9); q.update(cam=lp((1.42, -1.62, .30), (1.18, -1.52, .26), e_), aim=lp((.08, 0, .56), (.10, 0, .52), e_), lens=31, blood=1, egg=(.34, -.02, .058), bow=.25 + .75 * ez(s, .5, 1.6), mus=-.05 + 1.35 * ez(s, .15, 1.6), frost=0)
    elif i == 3:
        u = ez(s, .05, .85); p = lp((.34, -.02, .058), (.112, 0, .094), u); p[2] += .10 * sin(pi * u); q.update(cam=lp((.78, -.66, .17), (.62, -.60, .20), e_), aim=lp((.11, 0, .15), (.08, 0, .17), e_), lens=42, blood=0, egg=p, bow=1 - .5 * ez(s, 1.6, 3), mus=9., pouch=ez(s, 1.15, 2.6), f=5.6)
    elif i == 4: q.update(cam=lp((1.62, -1.45, .40), (1.15, -1.82, .52), e_), aim=lp((0, 0, .57), (0, 0, .58), e_), lens=33, egg=(.112, 0, .094), pouch=1., mus=9., fat=min(1., max(0., s / 1.55)), bow=.1, storm=1.)
    else: q.update(cam=lp((1.50, -1.50, .50), (1.62, -.98, .26), ez(s, .3, 3.9)), aim=lp((0, 0, .60), (.02, .0, .55), ez(s, .3, 3.6)), lens=31, sun=(.18, -.80, .40), mus=9., fat=1., fea=-.05 + 1.35 * ez(s, 0, 1.25), pouch=1., chick=ez(s, 2.05, 2.7), egg=(.112, 0, .094) if s < 2.05 else None, bow=.05 + .85 * ez(s, 1.7, 2.6), col=1, storm=.4)
    sk = q["fea"] > 1.2; flesh = not sk; show([BONE, EYEB], flesh); show([MUSC], flesh and q["mus"] > -.5); show([FAT], q["fat"] > 0 and flesh); show([SKIN, FEA, FLIP, BEAK, EYES, TAIL, FEET], q["fea"] > -.5); show([TAIL, BEAK, EYES], q["fea"] > .9); show([FEET], q["fea"] > .12); show([FLIP], q["fea"] > -.5); show([ART, VEN], q["blood"] > 0); show([LEG], q["blood"] > 0); show([FRO], q["frost"] > .01); show(COLO, bool(q["col"])); show([POUCH], q["pouch"] > .01 and q["fea"] < .12); show([EGG], q["egg"] is not None and q["fea"] < .12); show([CHICK, CEYE], q["chick"] > .01)
    [setattr(v.outputs[0], "default_value", 9. if q["mus"] > 1.3 else q["mus"]) for v in REV["mus"]]; [setattr(v.outputs[0], "default_value", 9. if q["fea"] > 1.25 else q["fea"]) for v in REV["fea"]]; PA.outputs[0].default_value = -t * 11; PV.outputs[0].default_value = -t * 9
    for o in HEADY: o.data.shape_keys.key_blocks["bow"].value = q["bow"]
    ROOT.rotation_euler = (.012 * sin(t * 1.3), .010 * sin(t * 1.7 + 1), .02 * sin(t * .9)); bz = 0
    if q["fat"] > 0 and flesh: u = np.clip((q["fat"] * 1.25 - FO) / .16, 0, 1); g_ = np.where(u <= 0, .0001, 1 - (1 - u) ** 3 * np.cos(u * 5)); co(FAT, C[:, None] + FN[:, None] * ((1 - u) ** 2 * .22)[:, None, None] + FP * g_[:, None, None])
    if q["frost"] > .01: a = np.clip((q["frost"] * 1.3 - fo) / .2, 0, 1); co(FRO, (pk[:, None] + tet[None] * (fs * a)[:, None, None]))
    if q["egg"] is not None: EGG.location = Vector(q["egg"]); EGG.rotation_euler = (rad(90), 0, (.9 if i == 2 else .9 * (1 - ez(s, .1, .9)) if i == 3 else 0) + .05 * sin(t * 2))
    if q["pouch"] > .01: d_ = q["pouch"]; v = np.linspace(0, 1, nz_)[:, None]; A_ = np.broadcast_to(pa * .92, (nz_, na)); ed = 1 - np.abs(pa / 1.15) ** 3.2; Z_ = .30 - v * (.03 + (.30 - .058 - .03) * d_ * ed); P = surf(A_, np.maximum(Z_, .10), .74 + .16 * v ** .6, .004); bl = np.exp(-(A_ / .50) ** 2 - ((Z_ - .10) / .085) ** 2) * .062; P[..., 0] += bl; P[..., 2] = Z_ + .004 * np.sin(A_ * 11) * v; co(POUCH, P)
    if q["chick"] > .01: c_ = q["chick"]; [setattr(o, "location", (.10 + .085 * c_, 0, .018 + .010 * sin(t * 5))) for o in (CHICK, CEYE)]; [setattr(o, "scale", [(.55 + .45 * c_) * 1.3] * 3) for o in (CHICK, CEYE)]; [setattr(o, "rotation_euler", (0, -.15 * c_, .25 * sin(t * 1.6))) for o in (CHICK, CEYE)]
    for a_, ph in COLN: a_.rotation_euler[1] = .02 * sin(t * 1.4 + ph)
    P = sp + vel * t * (1 + 2.2 * q["storm"]); P[:, :2] = (P[:, :2] + 3.5) % 7 - 3.5; P[:, 2] %= 2.6; n_ = int(NS * (.35 + .65 * q["storm"])); z_ = sz.copy(); z_[n_:] = 0; near = np.linalg.norm(P - np.array(q["cam"]), axis=1) < .85; z_[near] = 0; st = octa[None] * np.array((1 + 3. * q["storm"], 1, 1)); co(SNOW, P[:, None] + st * z_[:, None, None])
    c = Vector(q["cam"]) + Vector((sin(t * 1.9), sin(t * 1.5 + 1), sin(t * 2.2 + 2))) * .003; aim = Vector(q["aim"]); c = aim + (c - aim) * NEAR[i] if TALL[0] else c; aim.z -= (c - aim).length * .05 * TALL[0]; c.z = max(c.z, .09); CO.location = c; CO.rotation_euler = (aim - c).to_track_quat("-Z", "Y").to_euler(); CD.lens = q["lens"]; CD.dof.use_dof = q["f"] > 0; CD.dof.aperture_fstop = q["f"] or 8; CD.dof.focus_distance = (aim - c).length; SU.rotation_euler = (-Vector(q["sun"])).to_track_quat("-Z", "Y").to_euler(); FI.location = c + Vector((.3, -.5, 1.1)); FI.rotation_euler = (aim - FI.location).to_track_quat("-Z", "Y").to_euler()


class Film:
    def __init__(s, w, h):
        TALL[0] = h > w

    def frame(s, i, t, T):
        i = min(i, len(B) - 2)
        apply(B[i] + min(.9999, t / T) * (B[i + 1] - B[i]))
