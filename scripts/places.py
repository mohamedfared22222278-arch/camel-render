"""places.py: the world around the animal. Ground, rocks, plants, far shapes, sky, sun and what flies through the air."""
import math
import bpy
import numpy as np
from mathutils import Vector
from body import Bag, ball, flat, grid, lin, make, sm, tube
from layers import Mat, co

pi = math.pi
# sky: bottom to top. sun: side (0 = from behind the camera side, 180 = from behind the animal), height, color, power
PLACES = {
    "ice": dict(sky=["#f3d3c4", "#eccfd0", "#b9c3e0", "#6c97cf", "#28508f"], fog=("#c9cfe2", .018), sun=(135, 21, "#ffcc99", 4.4), ground=("#a9c6e6", "#f2f5fb"), ripple=.030, far="berg", rocks=("#cfe2f5", 70), air=("#ffffff", 2600, (-1.1, .05, -.2), .55), bump=.35),
    "snow": dict(sky=["#ffe0bd", "#f7cdb6", "#b4c2e2", "#5f8fd0", "#2a5599"], fog=("#dfd9e4", .020), sun=(140, 18, "#ffc58a", 4.6), ground=("#c9d8ee", "#ffffff"), ripple=.055, far="peaks", rocks=("#8b8f9c", 26), air=("#ffffff", 1900, (-.35, .1, -.32), .5), plants="pines", bump=.25),
    "desert": dict(sky=["#ffe3b0", "#f8d3a4", "#a9c4dd", "#5b97d4", "#24589f"], fog=("#edd0a4", .016), sun=(135, 23, "#ffd09a", 4.8), ground=("#b9793a", "#e0a861"), ripple=.022, waves=True, far="dunes", rocks=("#8a5c39", 60), air=("#ffe2b4", 900, (-1.2, .1, .02), .22), bump=.35),
    "grassland": dict(sky=["#ffd58f", "#fbc58a", "#c3c6c4", "#6ea3cf", "#2f69a8"], fog=("#efcf9c", .018), sun=(140, 19, "#ffbd77", 4.8), ground=("#7c6a2f", "#a98f45"), ripple=.030, far="hills", rocks=("#8b7355", 24), air=("#ffe9b8", 500, (-.25, .1, .04), .5), plants="grass", bump=.45),
    "mountain": dict(sky=["#ffd9c0", "#e9c4c8", "#a5b8dd", "#5784c4", "#213f7d"], fog=("#c8c6da", .022), sun=(135, 21, "#ffc79a", 4.6), ground=("#5d5a58", "#8d8a83"), ripple=.075, far="peaks", rocks=("#77736f", 150), air=("#ffffff", 900, (-.8, .1, -.18), .5), plants="tufts", bump=.7),
    "sea": dict(sky=["#1d86ab", "#1f8fb4", "#2ba3c4", "#5cc6d8", "#c4f3f2"], fog=("#1d86ab", .085), sun=(120, 58, "#f0fbff", 4.6), ground=("#8e9a86", "#cfcaa4"), ripple=.035, waves=True, far=None, rocks=("#4f6a70", 60), air=("#d8fbff", 1500, (-.10, .03, .07), .9), plants="kelp", bump=.3),
}


def fbm(x, y, seed=0):
    r = np.random.default_rng(seed)
    h = 0
    for i in range(7):
        f, a = .35 * 1.9 ** i, r.uniform(0, 2 * pi)
        h = h + np.sin(x * f * np.cos(a) + y * f * np.sin(a) + r.uniform(0, 6)) * np.cos(x * f * np.sin(a) * .7 - y * f * np.cos(a) * .7 + r.uniform(0, 6)) / 1.7 ** i
    return h


class World:
    def __init__(s, name, over=None):
        p = s.p = dict(PLACES[name], **(over or {}))
        s.name, s.r = name, np.random.default_rng(int(p.get("seed", 12)))
        s.ground(); s.rocks(); s.far(); s.plants(); s.air(); s.light()

    def high(s, x, y):
        r = np.hypot(x, y)
        h = s.p["ripple"] * fbm(x * 1.5, y * 1.5, 1) * sm(r, .25, 1.3)
        if s.p.get("waves"):
            v = x * .86 + y * .5 + .22 * fbm(x * .9, y * .9, 3)
            h = h * .5 + .012 * np.sin(v * 30) * sm(r, .1, .5) * (1 - sm(r, 9, 16))
        k = {"dunes": 1.5, "hills": 1.1, "peaks": .9, "berg": .55, None: .5}[s.p["far"]]
        return h + k * np.maximum(0, fbm(x * .16, y * .16, 5) - .15) * sm(r, 5.5, 17)

    def z(s, x, y):
        return float(s.high(np.array(float(x)), np.array(float(y))))

    def ground(s):
        q = np.linspace(-1, 1, 460)
        g = np.sign(q) * (np.abs(q) ** 2.6 * 90 + np.abs(q) * 1.6)
        X, Yy = np.meshgrid(g, g)
        m = Mat("ground", s.p["fog"], Roughness=.75, Subsurface_Weight=.2 if s.name in ("ice", "snow") else 0., Subsurface_Radius=(.03, .06, .10))
        n = m.tex("Noise", 1.3)
        n.inputs["Detail"].default_value = 7
        c = m.n("ValToRGB")
        c.color_ramp.elements[0].position, c.color_ramp.elements[1].position = .38, .64
        c.color_ramp.elements[0].color, c.color_ramp.elements[1].color = [(*lin(x), 1) for x in s.p["ground"]]
        m.l(n.outputs[0], c.inputs[0]); m.l(c.outputs[0], m.b.inputs[0])
        if s.name == "ice":
            r = m.n("MapRange")
            for i, x in ((1, .42), (2, .6), (3, .16), (4, .75)):
                r.inputs[i].default_value = x
            m.l(n.outputs[0], r.inputs[0]); m.l(r.outputs[0], m.b.inputs["Roughness"])
        f = m.tex("Noise", 34)
        f.inputs["Detail"].default_value = 9
        m.bump(f.outputs[0], s.p["bump"], .02)
        make("ground", np.stack([X, Yy, s.high(X, Yy)], -1).reshape(-1, 3), grid(460, 460, False), m.m)

    def stone(s, c, size, seed, cuts=11, soft=False):
        r = np.random.default_rng(seed)
        P, F = ball((0, 0, 0), 1, 22, 14)
        d = r.normal(size=(cuts, 3))
        d /= np.linalg.norm(d, axis=1)[:, None]
        k = (P @ d.T) / r.uniform(.45, .85, cuts)
        return P / np.maximum(1, k.max(1))[:, None] * size + c, F

    def rocks(s):
        col, n = s.p["rocks"]
        m = Mat("rock", (s.p["fog"][0], s.p["fog"][1] * .9), Base_Color=col, Roughness=.7 if s.name != "ice" else .4, Subsurface_Weight=.3 if s.name == "ice" else 0., Subsurface_Radius=(.2, .4, .8))
        m.bump(m.tex("Noise", 9).outputs[0], .5, .05)
        B = Bag()
        for i in range(n):
            a, d = s.r.uniform(0, 2 * pi), 1.5 + 24 * s.r.random() ** 1.9
            z = (.022 + .016 * d) * s.r.uniform(.4, 1.5) * (1.4 if s.name == "mountain" else 1)
            x, y = d * math.cos(a), d * math.sin(a)
            B.add(*s.stone((x, y, s.z(x, y) + z * .15), np.array((s.r.uniform(.8, 1.6), s.r.uniform(.8, 1.5), s.r.uniform(.5, 1.1))) * z, i))
        make("rocks", B.pts(), B.F, m.m, False)

    def far(s):
        k = s.p["far"]
        if not k:
            return
        B, n = Bag(), 40 if k == "peaks" else 26
        col = {"berg": s.p["rocks"][0], "peaks": "#7d86a3", "dunes": "#c98d4d", "hills": "#7f7a4a"}[k]
        m = Mat("far", (s.p["fog"][0], s.p["fog"][1] * .75), Base_Color=col, Roughness=.8)
        if k == "peaks":                                                 # snow lies on everything that is not steep
            g = m.n("NewGeometry")
            x = m.n("SeparateXYZ")
            m.l(g.outputs["Normal"], x.inputs[0])
            q = m.n("MapRange")
            q.inputs[1].default_value, q.inputs[2].default_value = .42, .60
            m.l(x.outputs[2], q.inputs[0])
            w = m.n("Mix", data_type="RGBA")
            w.inputs[6].default_value, w.inputs[7].default_value = (*lin(col), 1), (*lin("#f4f6fc"), 1)
            m.l(q.outputs[0], w.inputs[0]); m.l(w.outputs[2], m.b.inputs[0])
        for i in range(n):
            a = i / n * 2 * pi + s.r.uniform(-.1, .1)
            d = s.r.uniform(48, 78)
            x, y = d * math.cos(a), d * math.sin(a)
            if k == "berg":
                B.add(*s.stone((x, y, 1), np.array((s.r.uniform(6, 15), s.r.uniform(5, 12), s.r.uniform(3, 11))), 200 + i))
            elif k == "peaks":
                h, w = s.r.uniform(12, 25), s.r.uniform(14, 22)
                t = np.linspace(0, 2 * pi, 49)[:-1]
                v = np.linspace(0, 1, 22)
                T, V = np.meshgrid(t, v)
                rough = 1 + .30 * np.sin(T * 5 + i) * V + .18 * np.sin(T * 11 + i * 2) * V + .10 * np.sin(T * 23 + V * 14 + i)
                P = np.stack([x + np.cos(T) * w * V * rough, y + np.sin(T) * w * V * rough, h * (1 - V) ** 1.25 * (1 + .12 * np.sin(T * 7 + V * 9 + i)) - 5 * V - .5], -1)
                B.add(P, [f[::-1] for f in grid(48, 22)])
            else:
                B.add(*ball((x, y, -1), (s.r.uniform(14, 26), s.r.uniform(12, 22), s.r.uniform(3, 8) * (1. if k == "dunes" else .8)), 40, 18))
        make("far", B.pts(), B.F, m.m, k in ("dunes", "hills"))

    def blades(s, n, hi, spread, colors, wide, name, clear=.42):
        """thousands of thin leaves. Each one is a bent strip of five corners"""
        r = s.r
        a, d = r.uniform(0, 2 * pi, n), clear + spread * r.random(n) ** 1.7
        clump = r.integers(0, max(1, n // 26), n)
        cx, cy = d[clump] * np.cos(a[clump]), d[clump] * np.sin(a[clump])
        x, y = cx + r.normal(0, .045 + .012 * d[clump], n), cy + r.normal(0, .045 + .012 * d[clump], n)
        ok = np.hypot(x, y) > clear * .9
        x, y = x[ok], y[ok]
        n = len(x)
        z = s.high(x, y)
        h = hi * r.uniform(.45, 1.25, n) * np.clip(.45 + np.hypot(x, y) * .35, .5, 1.25)
        t = r.uniform(0, 2 * pi, n)
        W = np.stack([np.cos(t), np.sin(t), 0 * t], -1) * (wide * r.uniform(.7, 1.3, n))[:, None]
        lean = np.stack([r.normal(-.25, .28, n), r.normal(0, .28, n), 0 * t], -1) * h[:, None]
        P = np.stack([x, y, z - .01], -1)
        M = P + lean * .30 + np.stack([0 * h, 0 * h, h * .6], -1)
        T = P + lean + np.stack([0 * h, 0 * h, h], -1)
        V = np.stack([P - W * .5, P + W * .5, M + W * .42, T, M - W * .42], 1)
        c = np.array([lin(q) for q in colors])[r.integers(0, len(colors), n)] * r.uniform(.75, 1.2, n)[:, None]
        m = Mat(name, s.p["fog"], Roughness=.6, Sheen_Weight=.2)
        m.l(m.attr("col", True), m.b.inputs[0])
        make(name, V.reshape(-1, 3), [tuple(5 * i + k for k in range(5)) for i in range(n)], m.m, col=np.repeat(c, 5, 0) * np.tile([.45, .45, .9, 1.25, .9], n)[:, None])

    def plants(s):
        k = s.p.get("plants")
        r = s.r
        if k == "grass":
            s.blades(52000, .15, 15, ["#a88b3a", "#c9a84e", "#8a7a33", "#d8bc68"], .008, "grass", .75)
            m = Mat("trunk", s.p["fog"], Base_Color="#5a4330", Roughness=.9).m
            B, bag = Bag(), []
            for i in range(13):                                          # flat-topped trees
                a, d = i / 13 * 2 * pi + r.uniform(-.2, .2), r.uniform(9, 26)
                x, y, h = d * math.cos(a), d * math.sin(a), r.uniform(2.0, 3.6)
                z = s.z(x, y)
                B.add(*tube([(x, y, z - .1), (x + .1, y, z + h * .5), (x + .05, y + .1, z + h * .9)], [h * .05, h * .032, h * .02], 9)[:2])
                for q in range(6):
                    t, w = r.uniform(0, 6.3), h * r.uniform(.3, .6)
                    e = (x + math.cos(t) * w, y + math.sin(t) * w, z + h * r.uniform(.88, 1.0))
                    B.add(*tube([(x + .05, y + .05, z + h * .6), e], [h * .018, h * .008], 7)[:2])
                    bag.append((e, h * r.uniform(.28, .42)))
            make("trunks", B.pts(), B.F, m)
            s.crowns(bag, ["#5e6b2a", "#7a8436", "#4c5a24"], .22)
        elif k == "tufts":
            s.blades(12000, .07, 9, ["#7d7a45", "#98905a", "#5e6138"], .007, "tufts")
        elif k == "pines":
            c = Mat("pine", s.p["fog"], Roughness=.8)
            c.l(c.attr("col", True), c.b.inputs[0])
            B = Bag()
            for i in range(46):
                a, d = r.uniform(0, 2 * pi), r.uniform(8, 32)
                x, y, h = d * math.cos(a), d * math.sin(a), r.uniform(1.6, 3.6)
                z = s.z(x, y)
                for j in range(6):
                    w, q = h * .27 * (1 - j / 6.6), z + h * (.10 + .145 * j)
                    t = np.linspace(0, 2 * pi, 19)[:-1]
                    R = w * (1 + .28 * np.cos(t * 9))
                    P = np.vstack([[(x, y, q + h * .26)], np.stack([x + np.cos(t) * R * .5, y + np.sin(t) * R * .5, np.full(18, q + h * .10)], -1), np.stack([x + np.cos(t) * R, y + np.sin(t) * R, q - h * .02 * np.cos(t * 9)], -1)])
                    F = [(0, 1 + e, 1 + (e + 1) % 18) for e in range(18)] + [(1 + e, 19 + e, 19 + (e + 1) % 18, 1 + (e + 1) % 18) for e in range(18)]
                    col = np.vstack([[lin("#eef3fb")], np.tile(lin("#dfe8f5"), (18, 1)), np.where((np.cos(t * 9) > .1)[:, None], lin("#2c4a45"), lin("#c9d6ea"))])
                    B.add(P, F, col=col)
            make("pines", B.pts(), B.F, c.m, False, col=np.concatenate(B.A["col"]))
        elif k == "kelp":
            s.blades(5200, .20, 9, ["#3f7f4a", "#6a9a48", "#2a6b5e", "#a08f45"], .013, "kelp", 1.5)
            B = Bag()
            m = Mat("coral", s.p["fog"], Roughness=.6)
            m.l(m.attr("col", True), m.b.inputs[0])
            for i in range(60):
                a, d = r.uniform(0, 2 * pi), 1.0 + 7 * r.random() ** 1.4
                x, y = d * math.cos(a), d * math.sin(a)
                c = lin(["#d9694f", "#e0a14a", "#a4588c", "#d8c7a0"][i % 4])
                for q in range(9):
                    t, h = r.uniform(0, 6.3), r.uniform(.06, .22)
                    P, F, _ = tube([(x, y, s.z(x, y) - .02), (x + math.cos(t) * h * .4, y + math.sin(t) * h * .4, s.z(x, y) + h * .6), (x + math.cos(t) * h * .6, y + math.sin(t) * h * .6, s.z(x, y) + h)], [.014, .011, .012], 7)
                    B.add(P, F, col=c)
            make("coral", B.pts(), B.F, m.m, col=np.concatenate(B.A["col"]))

    def crowns(s, bag, colors, flatk):
        r = s.r
        V, C = [], []
        for e, w in bag:
            n = 520
            q = r.normal(size=(n, 3))
            q = q / np.linalg.norm(q, axis=1)[:, None] * r.uniform(.6, 1, n)[:, None] ** .5 * (w, w, w * flatk)
            t = r.normal(size=(n, 3))
            t /= np.linalg.norm(t, axis=1)[:, None]
            b = np.cross(t, r.normal(size=(n, 3)))
            b /= np.linalg.norm(b, axis=1)[:, None]
            z = w * .10
            P = q + e
            V.append(np.stack([P - t * z, P - b * z * .5, P + t * z, P + b * z * .5], 1))
            C.append(np.array([lin(x) for x in colors])[r.integers(0, len(colors), n)] * (.7 + .5 * (q[:, 2] > 0))[:, None])
        V, C = np.concatenate(V), np.concatenate(C)
        m = Mat("crown", s.p["fog"], Roughness=.7)
        m.l(m.attr("col", True), m.b.inputs[0])
        make("crowns", V.reshape(-1, 3), [tuple(4 * i + k for k in range(4)) for i in range(len(V))], m.m, col=np.repeat(C, 4, 0))

    def air(s):
        col, n, vel, glow = s.p["air"]
        s.n = n
        r = s.r
        m = Mat("air", Base_Color=col, Emission_Color=col, Emission_Strength=glow)
        s.ap = r.uniform((-3.5, -3.5, 0), (3.5, 3.5, 2.6), (n, 3))
        s.az = r.uniform(.0016, .0052, n) * (.7 if s.name in ("desert", "grassland") else 1)
        s.av = np.array(vel) * r.uniform(.6, 1.4, (n, 1)) + r.normal(0, .06, (n, 3))
        s.ao = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float)
        s.aobj = make("air", np.zeros((n * 6, 3)), [tuple(6 * i + q for q in f) for i in range(n) for f in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5))], m.m)
        s.path = 0.

    def blow(s, t, wind, cam):
        """wind 0 = calm, 1 = storm"""
        P = s.ap + s.av * t * (1 + 2.2 * wind)
        P[:, :2] = (P[:, :2] + 3.5) % 7 - 3.5
        P[:, 2] %= 2.6
        z = s.az.copy()
        z[int(s.n * (.40 + .60 * wind)):] = 0
        z[np.linalg.norm(P - np.array(cam), axis=1) < .8] = 0
        co(s.aobj, P[:, None] + s.ao[None] * np.array((1 + 3.5 * wind, 1, 1)) * z[:, None, None])

    def light(s):
        S = bpy.context.scene
        w = bpy.data.worlds.new("sky")
        S.world = w
        w.use_nodes = True
        T = w.node_tree
        bg = next(n for n in T.nodes if n.type == "BACKGROUND")
        g, x, c = (T.nodes.new("ShaderNode" + k) for k in ("TexCoord", "SeparateXYZ", "ValToRGB"))
        T.links.new(g.outputs["Generated"], x.inputs[0]); T.links.new(x.outputs[2], c.inputs[0]); T.links.new(c.outputs[0], bg.inputs[0])
        E = c.color_ramp
        a = s.p["sky"]
        E.elements[0].position, E.elements[0].color = 0., (*lin(a[0]), 1)
        E.elements[1].position, E.elements[1].color = 1., (*lin(a[4]), 1)
        for p, q in zip((.05, .16, .42), a[1:4]):
            E.elements.new(p).color = (*lin(q), 1)
        bg.inputs[1].default_value = .66
        side, high, col, power = s.p["sun"]
        L = bpy.data.lights.new("sun", "SUN")
        L.energy, L.color, L.angle = power, tuple(lin(col)), .02
        s.sun = bpy.data.objects.new("sun", L)
        S.collection.objects.link(s.sun)
        L = bpy.data.lights.new("fill", "AREA")
        L.size, L.energy, L.color = 2.4, 85 * s.p.get("fill", 1.), (.80, .90, 1)
        s.fill = bpy.data.objects.new("fill", L)
        S.collection.objects.link(s.fill)
        s.side, s.height = side, high

    def aim_light(s, cam, aim, side=None, height=None):
        """the sun keeps its angle to the camera, so every shot gets the same warm edge"""
        d = Vector(cam) - Vector(aim)
        a = math.atan2(d.y, d.x) + math.radians(side if side is not None else s.side)
        h = math.radians(height if height is not None else s.height)
        v = Vector((math.cos(a) * math.cos(h), math.sin(a) * math.cos(h), math.sin(h)))
        s.sun.rotation_euler = (-v).to_track_quat("-Z", "Y").to_euler()
        s.fill.location = Vector(cam) + Vector((.3, -.5, 1.1))
        s.fill.rotation_euler = (Vector(aim) - s.fill.location).to_track_quat("-Z", "Y").to_euler()
