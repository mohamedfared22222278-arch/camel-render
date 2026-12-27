"""layers.py: materials and the layers of the animal. Every layer is its own object, so it can appear on its own word."""
import math
import bpy
import numpy as np
from body import Bag, Loft, ball, curve, flat, grid, lin, make, sm, tube, unit, Y

pi = math.pi
rng = np.random.default_rng(4)


class Mat:
    """a small helper around one Blender material"""
    def __init__(s, name, fog=None, **v):
        s.m = bpy.data.materials.new(name)
        s.m.use_nodes = True
        s.T = s.m.node_tree
        s.T.nodes.clear()
        s.out = s.n("OutputMaterial")
        s.b = s.n("BsdfPrincipled")
        s.surf = s.b.outputs[0]
        s.set(**v)
        if fog:
            col, k = fog
            q = s.math("MULTIPLY", s.n("CameraData").outputs[1], -k)
            e = s.math("EXPONENT", q)
            em = s.n("Emission")
            em.inputs[0].default_value = (*lin(col), 1)
            em.inputs[1].default_value = .85
            x = s.n("MixShader")
            s.l(e, x.inputs[0]); s.l(em.outputs[0], x.inputs[1]); s.l(s.surf, x.inputs[2])
            s.surf = x.outputs[0]
        s.l(s.surf, s.out.inputs[0])

    def n(s, kind, **v):
        o = s.T.nodes.new("ShaderNode" + kind)
        for k, x in v.items():
            setattr(o, k, x)
        return o

    def l(s, a, b):
        s.T.links.new(a, b)

    def math(s, op, a, b=None, c=None):
        o = s.n("Math", operation=op)
        for i, x in enumerate((a, b, c)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                o.inputs[i].default_value = x
            else:
                s.l(x, o.inputs[i])
        return o.outputs[0]

    def set(s, **v):
        for k, x in v.items():
            if isinstance(x, str):
                x = (*lin(x), 1)
            s.b.inputs[k.replace("_", " ")].default_value = x

    def tex(s, kind, scale, **v):
        o = s.n("Tex" + kind, **v)
        o.inputs["Scale"].default_value = scale
        s.l(s.n("TexCoord").outputs["Object"], o.inputs["Vector"])
        return o

    def bump(s, src, k=.3, d=.01):
        q = s.n("Bump")
        q.inputs["Strength"].default_value, q.inputs["Distance"].default_value = k, d
        s.l(src, q.inputs["Height"]); s.l(q.outputs[0], s.b.inputs["Normal"])

    def attr(s, name, color=False):
        a = s.n("Attribute")
        a.attribute_name = name
        return a.outputs[0 if color else 2]

    def value(s, x):
        v = s.n("Value")
        v.outputs[0].default_value = x
        return v.outputs[0]

    def reveal(s, color="#ffc27a", power=3.2):
        """the layer grows along the body with a glowing edge. Returns the number that drives it, 0 = nothing, 1 = all"""
        v = s.value(9.)
        nz = s.tex("Noise", 20)
        a = s.math("MULTIPLY_ADD", nz.outputs[0], .07, s.attr("rv"))
        c = s.math("SUBTRACT", v, a)
        x, y = s.n("MixShader"), s.n("MixShader")
        e = s.n("Emission")
        e.inputs[0].default_value, e.inputs[1].default_value = (*lin(color), 1), power
        r = s.n("MapRange")
        for i, q in ((1, 0), (2, .022), (3, 1), (4, 0)):
            r.inputs[i].default_value = q
        s.l(c, r.inputs[0]); s.l(r.outputs[0], y.inputs[0]); s.l(s.surf, y.inputs[1]); s.l(e.outputs[0], y.inputs[2])
        s.l(s.math("GREATER_THAN", c, 0.), x.inputs[0]); s.l(s.n("BsdfTransparent").outputs[0], x.inputs[1]); s.l(y.outputs[0], x.inputs[2])
        s.l(x.outputs[0], s.out.inputs[0])
        return v


def pulse(name, color, glow):
    m = Mat(name, Base_Color=color, Roughness=.25, Coat_Weight=.6, Emission_Color=glow)
    v = m.value(0.)
    q = m.math("SINE", m.math("MULTIPLY_ADD", m.attr("u"), 34., v))
    r = m.n("MapRange")
    for i, x in ((1, .1), (2, 1), (3, .5), (4, 4.2)):
        r.inputs[i].default_value = x
    m.l(q, r.inputs[0]); m.l(r.outputs[0], m.b.inputs["Emission Strength"])
    return m.m, v


def cells(P, scale, seed=3):
    """distance to the nearest and second nearest random cell centre: used for spots and patches"""
    q = P * scale
    i = np.floor(q)
    best = np.full((len(P), 2), 9.)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = i + (dx, dy, dz)
                h = np.sin(c @ np.array([[127.1, 269.5, 113.5], [311.7, 183.3, 271.9], [74.7, 246.1, 124.6]]).T + seed) * 43758.5453
                d = np.linalg.norm(c + (h - np.floor(h)) * .85 - q, axis=1)
                far = d > best[:, 0]
                best[:, 1] = np.where(far, np.minimum(best[:, 1], d), best[:, 0])
                best[:, 0] = np.minimum(best[:, 0], d)
    return best


def wob(P, f=5., s=0):
    r = np.random.default_rng(s)
    h = 0
    for i in range(5):
        a = r.normal(size=3)
        h = h + np.sin(P @ (a / np.linalg.norm(a)) * f * 1.7 ** i + r.uniform(0, 6)) / 1.6 ** i
    return h * .5


class Animal:
    def __init__(s, shape, extras_in_story):
        s.sh, s.d = shape, shape.d
        s.objs, s.drive, s.count = {}, {}, {}
        s.rise = s.d.get("grow", "back to front" if int(s.d["legs"]["count"]) != 2 else "bottom up")
        s.later = extras_in_story                  # parts that appear on a word: on the anatomy they look like flesh first
        s.materials()
        s.bones(); s.muscles(); s.fat(); s.blood(); s.extras(); s.coat(); s.frost()
        s.bend_keys()

    def order(s, P):
        P = np.asarray(P, float)
        lo, hi = s.box
        i = 2 if s.rise == "bottom up" else 0
        return (P[:, i] - lo[i]) / (hi[i] - lo[i]) * .93

    def materials(s):
        M = s.M = {}
        a = [l.pt(np.linspace(0, 1, 20)[:, None], np.linspace(0, 6.3, 12)[None]).reshape(-1, 3) for l in s.sh.L.values()]
        a = np.vstack(a)
        s.box = a.min(0), a.max(0)
        m = Mat("bone", Base_Color="#e9dfc9", Roughness=.5, Subsurface_Weight=.12, Subsurface_Radius=(.02, .012, .008))
        m.bump(m.tex("Noise", 60).outputs[0], .25, .004); M["bone"] = m.m
        m = Mat("muscle", Roughness=.36, Coat_Weight=.35, Coat_Roughness=.25, Subsurface_Weight=.10, Subsurface_Radius=(.03, .008, .006))
        m.l(m.attr("col", True), m.b.inputs[0]); m.bump(m.math("SINE", m.attr("st")), .55, .003)
        s.drive["muscles"] = [m.reveal()]; M["muscle"] = m.m
        m = Mat("fat", Base_Color="#ffcf6e", Roughness=.30, Subsurface_Weight=.45, Subsurface_Radius=(.04, .022, .008), Coat_Weight=.5, Coat_Roughness=.18)
        m.bump(m.tex("Noise", 45).outputs[0], .3, .005); M["fat"] = m.m
        s.drive["coat"] = []
        for n, r in (("skin", .6), ("hair", .5)):
            m = Mat(n, Roughness=r if s.d.get("coat", {}).get("kind") != "skin" else .42, Sheen_Weight=.3, Sheen_Roughness=.4)
            m.l(m.attr("col", True), m.b.inputs[0])
            if n == "hair":                                            # both sides of a hair catch the same light
                g = m.n("NewGeometry")
                v = m.n("VectorMath", operation="SCALE")
                m.l(g.outputs["Normal"], v.inputs[0])
                m.l(m.math("MULTIPLY_ADD", g.outputs["Backfacing"], -2., 1.), v.inputs["Scale"])
                m.l(v.outputs[0], m.b.inputs["Normal"])
            if n == "skin":
                m.bump(m.tex("Voronoi" if s.d.get("coat", {}).get("kind") == "skin" else "Noise", 55).outputs[0], .22, .004)
            s.drive["coat"].append(m.reveal()); M[n] = m.m
        m = Mat("flesh", Base_Color="#e08a80", Roughness=.42, Subsurface_Weight=.4, Subsurface_Radius=(.04, .014, .01))
        m.bump(m.tex("Noise", 30).outputs[0], .25, .006); M["flesh"] = m.m
        M["dark"] = Mat("dark", Base_Color="#0c0b0d", Roughness=.12, Coat_Weight=.8).m
        M["hoof"] = Mat("hoof", Base_Color=s.d.get("foot_color", "#1b1a1e"), Roughness=.5, Coat_Weight=.2).m
        M["horn"] = Mat("horn", Base_Color=s.d.get("horn_color", "#5b4a3c"), Roughness=.4, Coat_Weight=.4).m
        M["tusk"] = Mat("tusk", Base_Color="#efe6d2", Roughness=.3, Coat_Weight=.5).m
        M["beak"] = Mat("beak", Base_Color=s.d.get("beak", {}).get("color", "#2a2a30"), Roughness=.28, Coat_Weight=.5).m
        M["eye"] = Mat("eye", Base_Color=s.d.get("eye_color", "#1a0c06"), Roughness=.05, Coat_Weight=1).m
        M["frost"] = Mat("frost", Base_Color="#dff1ff", Roughness=.25, Emission_Color="#a8dcff", Emission_Strength=.55).m
        M["warm"], a = pulse("warm", "#d3122a", "#ff3a2c")
        M["cold"], b = pulse("cold", "#1d4fd0", "#2f86ff")
        s.drive["warm"], s.drive["cold"] = [a], [b]

    def put(s, layer, bag, mat, smooth=True, **k):
        P = bag.pts()
        if not len(P):
            return None
        o = make(layer, P, bag.F, s.M[mat], smooth, rv=s.order(P), **{a: np.concatenate(v) for a, v in bag.A.items()}, **k)
        s.objs.setdefault(layer, []).append(o)
        return o

    # ---------------------------------------------------------------- bones
    def bones(s):
        L, B = s.sh.L, Bag()
        T = L["torso"]
        k = s.sh.k
        swim = "neck" not in L
        chain = [T.pt(np.linspace(.06, .92, 9), np.zeros(9), .70)]
        if not swim:
            chain.append(L["neck"].pt(np.linspace(.35, .97, 5), np.zeros(5), .30))
        else:
            chain.append(T.pt(np.array([.97]), np.zeros(1), .5))
        C = curve(np.vstack(chain), 200)
        q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
        n = max(18, int(q[-1] / (.036 * max(.8, k))))
        up = T.N[24]
        for i in range(n):
            u = (i + .5) / n
            c = np.array([np.interp(u * q[-1], q, C[:, j]) for j in range(3)])
            r = (.017 if u < .72 else .014) * max(.8, k ** .5)
            nn = np.array([np.interp(u, [0, .7, 1], [0, 0, 0])])  # keeps the row straight
            B.add(*ball(c, (r * .8, r * 1.1, r), 12, 8))
            tall = r * (2.2 + 1.6 * math.exp(-((u - .55) / .14) ** 2))
            B.add(*tube([c, c + up * tall - T.T[24] * r * .8], [r * .38, r * .22], 6)[:2])
        # ribs, thinner to the back, all hanging from the spine
        nr = 11
        for i in range(nr):
            u = .40 + i * .045
            for sg in (1, -1):
                a = np.linspace(.12, 2.55 - .08 * max(0, 5 - i), 9)
                P = T.pt(u + .05 * np.sin(a / 2) - .02, a * sg, .80)
                P[0] = T.pt(np.array(u), np.array(0.), .68)
                B.add(*tube(P, np.array([.007, .0095, .0095, .008, .006]) * max(.8, k ** .5), 8)[:2])
        B.add(*tube(T.pt(np.linspace(.50, .90, 6), np.full(6, pi), .80), [.010, .013, .013, .009], 9)[:2])
        # shoulder blades, hips, limbs
        for n_, l in L.items():
            if n_.startswith("foot_"):
                S, W = l.S, l.side
                e = L[n_[5:]].S[-1]
                w = S[:, 4].max()
                for j, y in enumerate((-.62, -.2, .2, .62)):
                    a = np.array((e[0], e[1] + y * w * .5, S[:, 2].max()))
                    tip = np.array((S[:, 0].max() * .985 + S[0, 0] * .015, e[1] + y * w * 1.05, S[:, 3].max() * .35))
                    B.add(*tube([a, a * .5 + tip * .5 + (0, 0, S[:, 3].max() * .35), tip], [w * .17, w * .15, w * .10], 8)[:2])
                    B.add(*ball(a * .5 + tip * .5 + (0, 0, S[:, 3].max() * .35), w * .18, 9, 6))
            elif l.side:
                J = [l.at(u)[0] for u in (.17, .40, .60, .80, .98)]
                r = max(.010, l.S[24:, 3].min() * .50)
                P = [j[:3] for j in J]
                B.add(*tube([P[0], P[0] * .5 + P[1] * .5, P[1]], [r * 1.7, r * 1.15, r * 1.5], 12)[:2])
                for y in (-1, 1):
                    B.add(*tube([P[1] + (0, y * r * .5, 0), P[2] + (0, y * r * .45, 0)], [r * .95, r * .7, r * .9], 10)[:2])
                B.add(*tube([P[2], P[3], P[4]], [r * 1.05, r * .8, r * 1.0], 11)[:2])
                for p, f in ((P[0], 1.9), (P[1], 1.65), (P[2], 1.35), (P[3], 1.15)):
                    B.add(*ball(p, r * f, 14, 9))
                # a flat blade at the shoulder or a hip bone, from the joint up to the spine
                u = .80 if n_.startswith("front") else (.09 if not two(s.d) else .28)
                a = T.pt(np.array(u - .02), np.array(.38 * l.side), .74)
                o = l.at(.17)[0][:3]
                B.add(*flat([a, a * .5 + o * .5, o], T.T[24], [r * 3.4, r * 2.6, r * 1.3], [r * .5, r * .45, r * .8])[:2])
        # skull: the head shape a bit smaller, with jaw, teeth line and eye holes
        H = L["head"]
        a = np.linspace(0, 2 * pi, 25)[:-1]
        A, U = np.meshgrid(a, np.linspace(.06, .97, 30))
        z = np.where(np.cos(A) < -.1, .50, .86)
        B.add(H.pt(U, A, z), grid(24, 30))
        for sg in (1, -1):
            j = H.pt(np.array([.30, .42, .70, .93]), np.array([1.9, 2.3, 2.55, 2.8]) * sg, .84)
            B.add(*tube(j, [.012 * k, .016 * k, .012 * k, .008 * k], 9)[:2])
            B.add(*tube(H.pt(np.array([.38, .50, .62]), np.array([1.55, 1.7, 1.75]) * sg, .95), [.006 * k, .008 * k, .005 * k], 8)[:2])
        if "tail" in L:
            t = L["tail"]
            n = max(8, int(np.linalg.norm(t.S[0, :3] - t.S[-1, :3]) / .034))
            for i in range(n):
                u = (i + .5) / n * .96
                S = t.at(np.array(u))[0]
                r = min(.016, max(.005, S[3] * .5)) * (1 - .55 * u)
                B.add(*tube([S[:3] - t.T[int(u * 47)] * r, S[:3] + t.T[int(u * 47)] * r], [r * .9, r * .7, r * .9], 9)[:2])
        for q in s.sh.hard.get("beak", []):
            B.add(*tube(q[0], np.array(q[1]) * .8, 10)[:2])
        for q in s.sh.flats.get("fins", []) + s.sh.flats.get("wings", []) + s.sh.flats.get("tail_fin", []):
            C, W = np.array(q[0]), np.array(q[1])
            for y in (-.5, -.17, .17, .5):
                B.add(*tube([C[0], C[1] + W * q[2][1] * y, C[2] + W * q[2][1] * y * .9], [.009, .008, .003], 7)[:2])
        s.put("bones", B, "bone")
        E = Bag()
        s.eye_at = []
        for sg in (1, -1):
            u, a = s.d.get("eyes", {}).get("at", .50), math.radians(s.d.get("eyes", {}).get("angle", 62)) * sg
            p = H.pt(np.array(u), np.array(a), .86)
            s.eye_at.append((p, unit(p - H.at(np.array(u))[0][:3])))
            E.add(*ball(p, .017 * k * s.d.get("eyes", {}).get("size", 1), 18, 12))
        s.put("bone_eyes", E, "eye")

    # ---------------------------------------------------------------- muscles
    def muscles(s):
        L, B, C = s.sh.L, Bag(), 0
        red, ten = lin("#a3141c"), lin("#efe3d3")
        k = max(.8, s.sh.k ** .5)

        def mus(P, N, w, th, tint=0., tl=(.12, .12), ns=26, nw=9, sg=1):
            nonlocal C
            c = curve(P, ns)
            T = unit(np.gradient(c, axis=0))
            n = curve(N, ns)
            n = unit(n - (n * T).sum(1)[:, None] * T)
            b = np.cross(T, n)
            u, v = np.linspace(0, 1, ns), np.linspace(-1, 1, nw)
            f = np.maximum(.05, np.sin(pi * np.clip(u * .96 + .02, 0, 1)) ** .62)
            X = c[:, None] + b[:, None] * (v[None, :, None] * w * f[:, None, None]) + n[:, None] * (np.sqrt(np.maximum(0, 1 - v ** 2))[None, :, None] * th * f[:, None, None])
            e = np.clip(np.maximum(1 - u / tl[0], 1 - (1 - u) / tl[1]), 0, 1) ** 1.3
            col = red[None] * (.86 + .28 * rng.random()) * (1 + tint) * (1 - e)[:, None] + ten[None] * e[:, None]
            col = np.repeat(col, nw, 0) * np.tile(.70 + .36 * np.sqrt(1 - v ** 2), ns)[:, None]
            B.add(X, grid(nw, ns, False), col=col, st=np.tile(v * w * 900, ns) + np.repeat(np.sin(u * 5) * 2, nw))
            C += 1

        def on(l, U, A, w, th, **q):                   # a muscle lying on one loft, given as places along and around it
            m = max(4, len(U) * 2)
            v = np.linspace(0, 1, m)
            u, a = np.interp(v, np.linspace(0, 1, len(U)), U), np.interp(v, np.linspace(0, 1, len(A)), A)
            P = l.pt(u, a, .86)
            mus(P, P - l.at(u)[0][:, :3], w, th, **q)

        def fan(pts, w, th, center, **q):              # a muscle through free points, bulging away from the middle of the body
            P = np.array(pts)
            mus(P, np.array([p - c for p, c in zip(P, center)]), w, th, **q)
        T = L["torso"]
        girth = lambda l, u: float(l.at(np.array(u))[0][3:].mean())
        g = girth(T, .5)
        for sg in (1, -1):
            for i in range(4):                         # long ones along the back
                on(T, [.02, .30, .58], np.array([.16 + i * .22, .22 + i * .2, .20 + i * .2]) * sg, g * .13, g * .10)
                on(T, [.42, .72, .97], np.array([.18 + i * .2, .20 + i * .22, .16 + i * .3]) * sg, g * .13, g * .10)
            for i in range(6):                         # slanted ones over the side, ribs stay visible between them
                on(T, [.14 + i * .065, .25 + i * .07, .38 + i * .072], np.array([1.05, 1.65, 2.35]) * sg, g * .105, g * .07, tint=.05)
            for i in range(5):                         # small saw-teeth between ribs and shoulder
                on(T, [.55 + i * .045, .63 + i * .042], np.array([2.25 - i * .10, 1.65 - i * .06]) * sg, g * .085, g * .06, tint=.08, tl=(.2, .15))
            for i in range(3):                         # belly
                on(T, [.10, .36, .66], np.array([2.95 - i * .26, 2.98 - i * .24, 2.90 - i * .22]) * sg, g * .13, g * .06, tint=.05)
            for i in range(4):                         # chest
                on(T, [.70, .86, .985], np.array([2.95 - i * .32, 2.7 - i * .30, 2.2 - i * .30]) * sg, g * .15, g * .12)
        for n_, l in L.items():
            if not l.side or n_.startswith("foot_"):
                continue
            sg, hind = l.side, n_.startswith("hind")
            r = girth(l, .22)
            uu = (.02, .26) if hind and not two(s.d) else ((.26, .46) if hind else (.70, .92))
            for i in range(6):                         # the big fan of shoulder or hip
                v = i / 5
                a = T.pt(np.array(uu[0] + (uu[1] - uu[0]) * v), np.array((.45 + .15 * math.sin(v * pi)) * sg), .90)
                c = l.pt(np.array(.46), np.array((.35 + 2.3 * (1 - v)) * sg), .92)
                m = a * .42 + c * .58
                m[1] = sg * max(abs(m[1]) + r * .16, abs(l.at(np.array(.26))[0][1]) + r * .78)
                q = l.at(np.array(.26))[0][:3] * np.array((1, 0, 1))
                fan([a, m, c], r * .30, r * .24, [q, q, l.at(np.array(.46))[0][:3]], tl=(.14, .10))
            ru, rl = girth(l, .42), girth(l, .66)
            for i in range(6):
                on(l, [.24, .42, .58], np.array([.5 + i * 1.05, .45 + i * 1.05, .6 + i * 1.02]) * sg, ru * .50, ru * .32, tl=(.1, .25))
            for i in range(5):
                on(l, [.52, .64, .92], np.array([.3 + i * 1.25, .2 + i * 1.25, .3 + i * 1.2]) * sg, rl * .62, rl * .42, tl=(.12, .55), tint=-.05)
        if "neck" in L:
            l = L["neck"]
            r = girth(l, .5)
            for i in range(8):
                on(l, [.02, .28, .62], np.array([.35 + i * .78, .30 + i * .78, .5 + i * .78]), r * .34, r * .20)
                on(l, [.40, .70, .99], np.array([.70 + i * .78, .62 + i * .78, .5 + i * .78]), r * .30, r * .16, tint=.04)
        H = L["head"]
        r = girth(H, .4)
        for sg in (1, -1):
            for i in range(3):
                on(H, [.22 + i * .03, .33 + i * .03, .44 + i * .04], np.array([.75 + i * .42, 1.15 + i * .42, 1.6 + i * .38]) * sg, r * .24, r * .14, ns=18, nw=7)
            for i in range(3):
                on(H, [.46, .64, .84], np.array([1.1 + i * .5, 1.25 + i * .42, 1.35 + i * .35]) * sg, r * .15, r * .08, ns=18, nw=7, tl=(.15, .3))
        for t, n in (("tail", 5), ("trunk", 7)):
            if t in L and girth(L[t], .3) > .018:
                for i in range(n):
                    for a, b in ((0, .52), (.42, .98)):
                        on(L[t], [a, (a + b) / 2, b], np.full(3, i * 2 * pi / n + a), girth(L[t], .3) * 2.4 / n, girth(L[t], .3) * .22)
        for q in s.sh.flats.get("fins", []) + s.sh.flats.get("wings", []):
            P, W = np.array(q[0]), np.array(q[1])
            K = unit(np.cross(P[1] - P[0], W))
            K = K * (1 if K[2] > 0 or K[1] * q[4] > 0 else -1)
            for y in (-.45, 0, .45):
                mus([P[0] + K * .008, P[1] * .7 + P[0] * .3 + W * q[2][1] * y + K * .012, P[1] * .7 + P[2] * .3 + W * q[2][1] * y * .8 + K * .006], [K, K, K], q[2][1] * .34, .012 * k, tl=(.1, .35))
        s.count["muscles"] = C
        s.put("muscles", B, "muscle")

    # ---------------------------------------------------------------- fat: soft drops that pop in from the bottom up
    def fat(s):
        f = s.d.get("fat", {})
        L, want = s.sh.L, f.get("where", "body")
        C, N, R = [], [], []
        parts = {"body": ("torso", "neck", "tail") if "neck" not in L else ("torso", "neck"), "hump": ("torso",), "tail": ("tail",), "belly": ("torso",)}[want]
        size = f.get("size", .030)
        for p in parts:
            if p not in L:
                continue
            l = L[p]
            S = l.S
            seg = np.linalg.norm(np.diff(S[:, :3], axis=0), axis=1)
            area = float((seg * 2 * pi * (S[1:, 3] + S[1:, 4]) / 2).sum())
            n = int(area / (size * size * 2.1))
            i = np.arange(n) + .5
            c = np.cumsum(np.r_[0, seg * (S[1:, 3] + S[1:, 4])])
            u = np.interp(i / n, c / c[-1], np.linspace(0, 1, 48))
            a = i * 2.399963
            a = (a + pi) % (2 * pi) - pi
            keep = (u > .03) & (u < .985)
            if p == "neck":
                keep &= (u > .15) & (u < .90)
            hb = s.d["body"]
            if want == "hump":
                keep &= (np.abs(u - hb["hump_at"]) < hb["hump_wide"] * 1.35) & (np.abs(a) < 1.15)
            if want == "belly":
                keep &= np.abs(a) > 1.7
            u, a = u[keep], a[keep]
            P = l.pt(u, a, .87)
            C.append(P); N.append(unit(P - l.at(u)[0][:, :3])); R.append(np.minimum(size, l.at(u)[0][:, 3] * .30))
            if want == "hump":                                       # fill the inside too, so the hump is solid
                for q in (.62, .35):
                    P = l.pt(u, a, q); C.append(P); N.append(unit(P - l.at(u)[0][:, :3])); R.append(np.full(len(u), size))
        if not C:
            return
        C, N, R = np.vstack(C), np.vstack(N), np.concatenate(R)
        n = len(C)
        bp, bf = ball((0, 0, 0), 1, 10, 7)
        s.fp = bp[None] * (R[:, None] * rng.uniform(.88, 1.12, (n, 3)))[:, None]
        s.fc, s.fn = C, N
        s.fo = (C[:, 2] - C[:, 2].min()) / np.ptp(C[:, 2]) + rng.uniform(-.05, .05, n)
        B = Bag().add((C[:, None] + s.fp).reshape(-1, 3), [tuple(i * len(bp) + q for q in f) for i in range(n) for f in bf])
        s.count["fat"] = n
        s.put("fat", B, "fat")

    def fat_at(s, k):
        u = np.clip((k * 1.25 - s.fo) / .16, 0, 1)
        g = np.where(u <= 0, .0001, 1 - (1 - u) ** 3 * np.cos(u * 5))
        co(s.objs["fat"][0], s.fc[:, None] + s.fn[:, None] * ((1 - u) ** 2 * .20)[:, None, None] + s.fp * g[:, None, None])

    # ---------------------------------------------------------------- blood: warm out, cold back, right beside it
    def blood(s):
        L = s.sh.L
        where = s.d.get("blood", {}).get("where", "legs")
        W, K = Bag(), Bag()
        for n_, l in L.items():
            if where == "legs" and (not l.side or n_.startswith("foot_")) or where in ("tail", "trunk", "neck") and n_ != where or where == "ears":
                continue
            m = 30
            u = np.linspace(.18 if l.side else .06, .97, m)
            S = l.at(u)[0]
            turn = max(9., float(np.linalg.norm(S[0, :3] - S[-1, :3])) / .024)
            r = np.maximum(.012, S[:, 3] * .92)
            for bag, ph in ((W, 0), (K, pi)):
                a = np.linspace(0, turn, m) + ph
                P = S[:, :3] + l.at(u)[2] * (np.cos(a) * r)[:, None] + l.at(u)[3] * (np.sin(a) * r)[:, None]
                q, f, v = tube(P, max(.0055, S[:, 3].mean() * .13), 9)
                bag.add(q, f, u=v if bag is W else 1 - v)
                if "foot_" + n_ in L:
                    F = L["foot_" + n_]
                    e = F.S
                    for y in (-.6, 0, .6):
                        o = .10 if bag is W else -.12
                        q, f, v = tube([P[-1], (F.pt(np.array(.45), np.array(.0)) + (0, (y + o) * e[:, 4].max() * .8, .004)), (F.pt(np.array(.90), np.array(0.)) + (0, (y + o) * e[:, 4].max(), .002))], [.005, .004, .002], 7)
                        bag.add(q, f, u=(1 + v * .6) if bag is W else -v * .6)
        if where == "ears":
            for q in s.sh.flats.get("ears", []):
                P, X = np.array(q[0]), np.array(q[1])
                out = unit(np.cross(P[2] - P[0], X))
                out = out * (1 if out[0] > 0 else -1)
                for j, y in enumerate((-.55, -.28, 0, .28, .55)):
                    w = q[2][1]
                    bag = W if j % 2 == 0 else K
                    c, f, v = tube([P[0] + out * .012, P[1] * .9 + P[0] * .1 + X * w * y * 1.1 + out * .012, P[1] * .25 + P[2] * .75 + X * w * y * .75 + out * .008], [.0075, .006, .0025], 8)
                    bag.add(c, f, u=v if bag is W else 1 - v)
        s.put("blood", W, "warm")
        s.put("blood", K, "cold")

    # ---------------------------------------------------------------- ears, horns, tusks, beak, fins, wings, trunk: flesh first, coat later
    def extras(s):
        s.pivot = {}
        for n, Q in s.sh.flats.items():
            if n in s.later:
                B = Bag()
                for q in Q:
                    B.add(*flat(q[0], q[1], np.array(q[2]) * .95, q[3])[:2])
                o = s.put("x_" + n, B, "flesh")
                s.pivot["x_" + n] = np.concatenate([np.repeat(np.array(q[0][0])[None], len(flat(q[0], q[1], q[2], q[3])[0]), 0) for q in Q])
        if "trunk" in s.sh.L and "trunk" in s.later:
            P, F = s.sh.L["trunk"].mesh(.9)
            s.put("x_trunk", Bag().add(P, F), "flesh")
            s.pivot["x_trunk"] = np.repeat(s.sh.L["trunk"].S[:1, :3], len(P), 0)
        for n, Q in s.sh.hard.items():
            B, V = Bag(), []
            for q in Q:
                P, F, _ = tube(q[0], q[1], 14)
                B.add(P, F); V.append(np.repeat(np.array(q[0][0])[None], len(P), 0))
            s.put("x_" + n if n in s.later else "h_" + n, B, {"horns": "horn", "tusks": "tusk", "beak": "beak"}[n])
            if n in s.later:
                s.pivot["x_" + n] = np.concatenate(V)
        if "feet" in s.later:
            B, V = Bag(), []
            for n, l in s.sh.L.items():
                if n.startswith("foot_"):
                    P, F = l.mesh(1.02)
                    B.add(P, F); V.append(np.repeat(np.array([[*L_mid(l)]]), len(P), 0))
            s.put("x_feet", B, "flesh")
            s.pivot["x_feet"] = np.concatenate(V)
        s.rest = {n: read(s.objs[n][0]) for n in s.pivot}

    def grow(s, n, k):
        o, p = s.rest[n], s.pivot[n]
        b = 1 + .22 * math.sin(min(1, k) * pi) * (1 - k)
        co(s.objs[n][0], p + (o - p) * max(.001, k * b))

    # ---------------------------------------------------------------- coat: one closed skin, painted, with hair or feathers on it
    def coat(s):
        L, B = s.sh.L, Bag()
        c = dict(dict(kind="fur", back="#8a5a34", side="#a8713f", belly="#e2c9a4", length=.03, pattern="none", pattern_color="#2b1a12"), **s.d.get("coat", {}))
        for n, l in L.items():
            B.add(*l.mesh(1.0))
        for n, Q in s.sh.flats.items():
            for q in Q:
                B.add(*flat(q[0], q[1], q[2], np.maximum(np.array(q[3]), .009), 18)[:2])
        o = make("coat_skin", B.pts(), B.F, s.M["skin"])
        m = o.modifiers.new("one", "REMESH")
        m.mode, m.voxel_size = "VOXEL", .0085
        z = o.modifiers.new("soft", "SMOOTH")
        z.factor, z.iterations = .5, int(c.get('soft', 16))
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        bpy.data.objects.remove(o)
        P = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", P)
        P = P.reshape(-1, 3).astype(float)
        nm = np.empty(len(P) * 3, np.float32)
        me.vertices.foreach_get("normal", nm)
        nm = nm.reshape(-1, 3).astype(float)
        F = [tuple(p.vertices) for p in me.polygons]
        bpy.data.meshes.remove(me)
        i = s.sh.near(P)
        name = np.array(s.sh.names)[s.sh.sN[i]]
        u = s.sh.sU[i]
        col = s.paint(P, nm, name, u, c)
        B = Bag().add(P, F, col=col)
        s.put("coat", B, "skin")
        tri = np.array([(f[0], f[1], f[2]) for f in F] + [(f[0], f[2], f[3]) for f in F if len(f) > 3])
        A = np.linalg.norm(np.cross(P[tri[:, 1]] - P[tri[:, 0]], P[tri[:, 2]] - P[tri[:, 0]]), axis=1)
        if c["kind"] != "skin":
            n = int(c.get("count", 170000 if c["kind"] == "fur" else 34000))
            t = tri[rng.choice(len(tri), n, p=A / A.sum())]
            r = rng.dirichlet((1, 1, 1), n)
            X = (P[t] * r[..., None]).sum(1)
            N = unit((nm[t] * r[..., None]).sum(1))
            j = i[t[:, 0]]
            nn = name[t[:, 0]]
            D = s.sh.sT[j] + np.array((0, 0, -.35))
            D = D + rng.normal(0, .16 if c["kind"] == "fur" else .05, (n, 3))
            D = unit(D - (D * N).sum(1)[:, None] * N)
            ln = np.full(n, float(c["length"]))
            hu = s.sh.sU[j]
            ln *= np.where(nn == "head", 1 - .82 * sm(hu, .15, .65), 1.) * np.where(np.char.startswith(nn.astype(str), "foot"), .30, 1.) * np.where((X[:, 2] < s.d["legs"]["length"] * s.sh.k * .55) & (nn != "tail"), .55, 1.)
            for q, k in c.get("longer", {}).items():                 # {"neck": 2, "tail": 2, "belly": 1.6, "back": 1.5}
                hit = (N[:, 2] < -.35) if q == "belly" else ((N[:, 2] > .5) & (nn == "torso")) if q == "back" else np.char.startswith(nn.astype(str), q)
                ln = np.where(hit, ln * k, ln)
            for e in s.sh.flats.get("ears", []):                      # short hair on ears
                q = curve(np.array(e[0]), 9)
                ln = np.where(np.linalg.norm(X[:, None] - q[None], axis=2).min(1) < max(e[2]) * 1.15, np.minimum(ln, max(e[2]) * .42), ln)
            bare = (c["kind"] == "feathers") & (np.char.startswith(nn.astype(str), "hind") | np.char.startswith(nn.astype(str), "foot")) & (X[:, 2] < s.d["legs"]["length"] * s.sh.k * .74)
            if s.d["legs"]["style"] == "hoof":
                bare = np.char.startswith(nn.astype(str), "foot")
            ln = np.where(bare, .0012, ln)
            ln *= rng.uniform(.65, 1.2, n)
            fur = c["kind"] == "fur"
            lift = .32 if fur else .10
            w = (np.minimum(.0034, ln * .12) if fur else ln * .30)[:, None]
            S = unit(np.cross(N, D)) * w
            tip = X + D * ln[:, None] * (.92 if fur else 1.) + N * ln[:, None] * lift - np.array((0, 0, 1.)) * ln[:, None] * (.12 if fur else 0)
            mid = X + D * ln[:, None] * .5 + N * (ln[:, None] * lift * .75)
            X = X - N * .001
            V = np.stack([X - S * .5, X + S * .5, mid + S * (.75 if fur else 1.), tip, mid - S * (.75 if fur else 1.)], 1)
            cc = col[t[:, 0]] * rng.uniform(.74, 1.18, n)[:, None]
            rv = np.repeat(s.order(X), 5)
            o = make("coat", V.reshape(-1, 3), [tuple(5 * q + k for k in (4, 3, 2, 1, 0)) for q in range(n)], s.M["hair"], col=np.repeat(cc, 5, 0) * np.tile([.80, .80, .98, 1.12, .98], n)[:, None], rv=rv)
            nn_ = np.repeat(unit(N * 1.0 + D * .25), 5, 0)              # the fur takes the light of the body under it, so it looks soft
            o.data.normals_split_custom_set_from_vertices(nn_.tolist())
            s.objs["coat"].append(o)
            s.count["feathers" if not fur else "hairs"] = n
        H = L["head"]
        k = s.sh.k
        E, s.pup, F_ = Bag(), Bag(), H.at(np.array(.5))[1]
        for p, n in s.eye_at:
            r = .0165 * k * s.d.get("eyes", {}).get("size", 1)
            q = s.surface(p, n, P, nm)
            E.add(*ball(q - n * r * .30, r, 20, 13))
            s.pup.add(*ball(q - n * r * .30 + unit(n + F_ * .18) * r * .50, r * .57, 18, 12))
        s.put("coat_eyes", E, "eye")
        E = s.pup
        if not s.d.get("beak") and not s.d.get("trunk") and s.d.get("nose", True):
            S = H.at(np.array(.965))[0]
            E.add(*ball(S[:3] + H.at(np.array(.9))[2] * S[3] * .55, (S[3] * .62 + .006, S[4] * .72 + .004, S[3] * .50 + .005), 18, 12))
        G = Bag()
        if s.d["legs"]["style"] in ("hoof", "claw"):
            for n_, l in L.items():
                if n_.startswith("foot_"):
                    a, w, h = l.S[:, 0].max(), l.S[:, 4].max(), l.S[:, 3].max()
                    y, x0 = l.S[0, 1], l.S[0, 0]
                    if s.d["legs"]["style"] == "hoof":
                        for q in (-.42, .42):
                            G.add(*ball((a * .6 + x0 * .4, y + q * w, h * .75), ((a - x0) * .46, w * .55, h * 1.0), 16, 10))
                    else:
                        for q in (-.55, 0, .55):
                            G.add(*tube([(x0 * .5 + a * .5, y + q * w * .4, h * 1.2), (a * .8 + x0 * .2, y + q * w * 1.1, h * .9), (a * 1.0 + (a - x0) * .12, y + q * w * 1.5, h * .25)], [h * .5, h * .42, h * .12], 10)[:2])
        s.put("coat_feet", G, "hoof")
        s.put("coat_dark", E, "dark")
        s.skinP = P

    def surface(s, p, n, P, nm):
        d = P - p
        a = d @ n
        off = np.linalg.norm(d - a[:, None] * n, axis=1)
        q = off < .02
        return p + n * float(a[q].max() if q.any() else 0)

    def paint(s, P, N, name, u, c):
        nz = N[:, 2] + .18 * wob(P, 9)
        A, B, C = lin(c["back"]), lin(c["side"]), lin(c["belly"])
        w = sm(nz, -.05, .65)[:, None]
        col = B * (1 - w) + A * w
        w = sm(-nz, .15, .70)[:, None]
        if not two(s.d) and "neck" in s.sh.L:
            w = w * (P[:, 2] > s.d["legs"]["length"] * s.sh.k * .5)[:, None]
        else:                                                         # upright birds and swimmers: the whole front or underside
            t = s.sh.L["torso"]
            f = -(P - t.at(np.full(len(P), .5))[0][:, :3]) @ t.N[24] / t.S[:, 3].max()
            w = np.maximum(w[:, 0], sm(f + .15 * wob(P, 7), .05, .55))[:, None]
        col = col * (1 - w) + C * w
        T = c.get("pattern", "none")
        q = lin(c["pattern_color"])
        sc = c.get("pattern_size", 1.)
        fade = (1 - w[:, 0] * c.get("pattern_belly_fade", 1.))
        if T == "spots":
            d = cells(P, 15 / sc)[:, 0]
            k = sm(d, .42, .32) * fade
        elif T == "patches":
            d = cells(P, 7.5 / sc)
            k = sm(d[:, 1] - d[:, 0], .10, .17)
        elif T == "stripes":
            v = np.where(np.isin(name, ("torso", "neck", "head", "tail")), P[:, 0] * 46 / sc, P[:, 2] * 60 / sc)
            k = sm(np.sin(v + 1.5 * wob(P, 6)), .05, .35) * fade
        else:
            k = np.zeros(len(P))
        col = col * (1 - k[:, None]) + q * k[:, None]

        def zone(key, m):
            nonlocal col
            if c.get(key):
                m = np.clip(np.asarray(m, float), 0, 1)[:, None]
                col = col * (1 - m) + lin(c[key]) * m
        g = s.d["legs"]["length"] * s.sh.k
        limb = np.char.startswith(name.astype(str), "hind") | np.char.startswith(name.astype(str), "front") | np.char.startswith(name.astype(str), "foot")
        zone("legs", limb * sm(P[:, 2], g * .75, g * .45))
        zone("feet", limb * sm(P[:, 2], g * .22, g * .12))
        zone("neck", (name == "neck") * sm(u, .1, .35))
        zone("head", (name == "head") * 1.)
        zone("face", (name == "head") * sm(u, .40, .60))
        zone("snout", ((name == "head") * sm(u, .62, .76)))
        zone("tail", (name == "tail") * 1.)
        zone("tail_tip", (name == "tail") * sm(u, .60, .75))
        if c.get("ears") and s.sh.flats.get("ears"):
            m = np.zeros(len(P))
            for e in s.sh.flats["ears"]:
                a, b = np.array(e[0][0]), np.array(e[0][-1])
                h = np.clip(((P - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)
                m = np.maximum(m, sm(np.linalg.norm(P - (a + (b - a) * h[:, None]), axis=1), max(e[2]) * 1.15, max(e[2]) * .95) * sm(h, .02, .12))
            zone("ears", m)
        for n_ in ("wings", "fins", "back_fin", "tail_fin"):
            if c.get(n_) and s.sh.flats.get(n_):
                m = np.zeros(len(P))
                for e in s.sh.flats[n_]:
                    q = curve(np.array(e[0]), 12)
                    d = np.linalg.norm(P[:, None] - q[None], axis=2)
                    W = np.interp(np.linspace(0, 1, 12), np.linspace(0, 1, len(e[2])), e[2])
                    m = np.maximum(m, (d / W[None] < 1.05).any(1) * ((P[:, 1] * (e[4] or 1) > 0) if e[4] else 1))
                zone(n_, m)
        return col * (1 + .10 * wob(P, 26, 5))[:, None]

    # ---------------------------------------------------------------- frost that creeps up from the feet, or anywhere cold
    def frost(s):
        b = s.objs["bones"][0]
        V = read(b)
        H = s.box[1][2]
        lo = V[:, 2].min()
        H -= lo
        V = V - (0, 0, lo)
        low = V[V[:, 2] < H * .20]
        n = 1300
        s.kp = low[rng.integers(0, len(low), n)]
        lift = np.array((0, 0, lo))
        s.kt = np.array([(1, 1, 1), (-1, -1, 1), (-1, 1, -1), (1, -1, -1)]) * .6
        s.ks = rng.uniform(.003, .009, n)
        s.ko = s.kp[:, 2] / (H * .20) + rng.uniform(-.12, .12, n)
        s.kp = s.kp + lift
        B = Bag().add((s.kp[:, None] + s.kt[None] * s.ks[:, None, None]).reshape(-1, 3), [(4 * i + a, 4 * i + b_, 4 * i + c) for i in range(n) for a, b_, c in ((0, 1, 2), (0, 2, 3), (0, 3, 1), (1, 3, 2))])
        s.put("frost", B, "frost", False)

    def frost_at(s, k):
        a = np.clip((k * 1.3 - s.ko) / .2, 0, 1)
        co(s.objs["frost"][0], s.kp[:, None] + s.kt[None] * (s.ks * a)[:, None, None])

    # ---------------------------------------------------------------- the head can go up, down and to the side
    def bend_keys(s):
        s.headed = []
        N = s.sh.L.get("neck")
        T = s.sh.L["torso"]
        c = N.S[4, :3] if N else T.at(np.array(.86))[0][:3]
        skip = set(s.pivot) | {"fat", "frost", "blood"}
        for n, O in s.objs.items():
            if n in skip and not n.startswith("x_"):
                continue
            for o in O:
                P = read(o)
                w = np.empty(len(P))
                w[:] = s.sh.sW[s.sh.near(P)] if N else sm(P[:, 0], c[0], c[0] + .35) * .5
                if n in ("bone_eyes", "coat_eyes", "coat_dark", "h_horns", "h_tusks", "h_beak", "x_horns", "x_tusks", "x_beak", "x_ears", "x_trunk"):
                    if n != "coat_dark":
                        w[:] = 1
                    else:
                        w = np.where(np.linalg.norm(P - s.sh.head, axis=1) < s.sh.hl * s.sh.k * 1.3, 1., 0.)
                if N and s.sh.flats.get("ears") and n in ("coat", "bones", "muscles"):
                    hp = s.sh.head
                    w = np.where((np.linalg.norm(P - hp, axis=1) < .30 * s.sh.k) & (P[:, 2] > hp[2] + .02), np.maximum(w, .999 * (w > .3) + w * (w <= .3)), w)
                if w.max() < .02:
                    continue
                if n.startswith("x_"):
                    s.rest_w = getattr(s, "rest_w", {})
                    s.rest_w[n] = (w, c)
                    continue
                o.shape_key_add(name="Basis")
                for key, ax in (("down", 1), ("side", 2)):
                    a = np.radians(35) * w
                    q = P - c
                    ca, sa = np.cos(a), np.sin(a)
                    R = np.stack([q[:, 0] * ca + q[:, 2] * sa, q[:, 1], -q[:, 0] * sa + q[:, 2] * ca], -1) if ax == 1 else np.stack([q[:, 0] * ca - q[:, 1] * sa, q[:, 0] * sa + q[:, 1] * ca, q[:, 2]], -1)
                    kb = o.shape_key_add(name=key)
                    kb.slider_min = -1
                    kb.data.foreach_set("co", (R + c).astype(np.float32).ravel())
                s.headed.append(o)

    def head(s, down, side):
        for o in s.headed:
            o.data.shape_keys.key_blocks["down"].value = down
            o.data.shape_keys.key_blocks["side"].value = side
        for n, (w, c) in getattr(s, "rest_w", {}).items():             # growing parts follow the head too
            o = s.objs[n][0]
            P = read(o)
            q = P - c
            a, b = np.radians(35) * down * w, np.radians(35) * side * w
            q = np.stack([q[:, 0] * np.cos(a) + q[:, 2] * np.sin(a), q[:, 1], -q[:, 0] * np.sin(a) + q[:, 2] * np.cos(a)], -1)
            q = np.stack([q[:, 0] * np.cos(b) - q[:, 1] * np.sin(b), q[:, 0] * np.sin(b) + q[:, 1] * np.cos(b), q[:, 2]], -1)
            co(o, q + c)


def L_mid(l):
    return l.S[20, 0], l.S[20, 1], 0.


def two(d):
    return int(d["legs"]["count"]) == 2


def co(o, P):
    o.data.vertices.foreach_set("co", np.asarray(P, np.float32).ravel())
    o.data.update()


def read(o):
    P = np.empty(len(o.data.vertices) * 3, np.float32)
    o.data.vertices.foreach_get("co", P)
    return P.reshape(-1, 3).astype(float)
