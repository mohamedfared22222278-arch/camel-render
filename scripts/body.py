"""body.py: turns one animal description (JSON) into layers: bones, blood, muscles, fat, extra parts and a coat.
Everything hangs on "limbs of the body" called lofts: a centre line with a half height and a half width at every point.
The animal looks along +x, its left side is +y, up is +z. It is scaled to about 1 unit tall, so cameras and places always fit."""
import math
import bpy
import numpy as np

pi = math.pi
Y = np.array((0., 1., 0.))


def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return np.array([x / 12.92 if x < .04045 else ((x + .055) / 1.055) ** 2.4 for x in c])


def sm(x, a, b):
    x = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def unit(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)


def curve(P, m):
    """smooth line through points, any number of columns"""
    P = np.asarray(P, float)
    u = np.linspace(0, len(P) - 1, m)
    i = np.minimum(u.astype(int), len(P) - 2)
    f = (u - i)[:, None]
    a, b, c, d = P[np.maximum(i - 1, 0)], P[i], P[i + 1], P[np.minimum(i + 2, len(P) - 1)]
    return .5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f ** 2 + (3 * b - a - 3 * c + d) * f ** 3)


def grid(nu, nv, wrap=True):
    w = nu if wrap else nu - 1
    return [(j * nu + i, j * nu + (i + 1) % nu, (j + 1) * nu + (i + 1) % nu, (j + 1) * nu + i) for j in range(nv - 1) for i in range(w)]


def ball(c, r, n=16, m=10):
    a = np.linspace(0, 2 * pi, n + 1)[:-1]
    q = np.linspace(.001, pi - .001, m)
    P = np.stack([np.sin(q)[:, None] * np.cos(a), np.sin(q)[:, None] * np.sin(a), -np.cos(q)[:, None] * np.ones(n)], -1)
    return P.reshape(-1, 3) * np.asarray(r, float) + np.asarray(c, float), grid(n, m)


def tube(C, r, n=10):
    """round tube through points, closed ends. Also gives 0..1 along the tube for every point"""
    m = max(5, 7 * (len(C) - 1))
    Q = curve(C, m)
    R = np.interp(np.linspace(0, 1, m), np.linspace(0, 1, np.size(r)), np.atleast_1d(r)) if np.size(r) > 1 else np.full(m, float(np.ravel(r)[0]))
    T = unit(np.gradient(Q, axis=0))
    up = np.array((0, 0, 1.)) if abs(T[0][2]) < .8 else np.array((1., 0, 0))
    X = unit(np.cross(T, up))
    Z = np.cross(T, X)
    a = np.linspace(0, 2 * pi, n + 1)[:-1]
    R = R.copy()
    R[0] = R[-1] = 1e-4
    P = Q[:, None] + (X[:, None] * np.cos(a)[None, :, None] + Z[:, None] * np.sin(a)[None, :, None]) * R[:, None, None]
    return P.reshape(-1, 3), grid(n, m), np.repeat(np.linspace(0, 1, m), n)


def flat(C, wide, width, thick, n=14):
    """flat piece along a line: ears, fins, wings. wide = direction of the width"""
    m = max(9, 6 * (len(C) - 1))
    Q = curve(C, m)
    T = unit(np.gradient(Q, axis=0))
    W = np.asarray(wide, float)[None] - (T @ np.asarray(wide, float))[:, None] * T
    W = unit(W)
    K = np.cross(T, W)
    v = np.linspace(0, 1, m)
    w = np.interp(v, np.linspace(0, 1, len(width)), width)
    k = np.interp(v, np.linspace(0, 1, len(thick)), thick)
    a = np.linspace(0, 2 * pi, n + 1)[:-1]
    P = Q[:, None] + W[:, None] * (np.cos(a)[None] * w[:, None])[..., None] + K[:, None] * (np.sin(a)[None] * k[:, None])[..., None]
    return P.reshape(-1, 3), grid(n, m), np.repeat(v, n)


class Bag:
    """collects many small shapes into one object"""
    def __init__(s):
        s.P, s.F, s.A, s.n = [], [], {}, 0

    def add(s, P, F, **at):
        P = np.asarray(P, float).reshape(-1, 3)
        s.P.append(P)
        s.F += [tuple(i + s.n for i in f) for f in F]
        s.n += len(P)
        for k, v in at.items():
            v = np.asarray(v, float)
            color = v.ndim == 2 or (v.ndim == 1 and len(v) == 3)
            s.A.setdefault(k, []).append(np.broadcast_to(v, (len(P), 3) if color else (len(P),)))
        return s

    def pts(s):
        return np.vstack(s.P) if s.P else np.zeros((0, 3))


def make(name, P, F, mat, smooth=True, **at):
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(P, float).reshape(-1, 3).tolist(), [], F)
    me.materials.append(mat)
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    for k, v in at.items():
        v = np.asarray(v, np.float32)
        c = v.ndim == 2
        a = me.attributes.new(k, "FLOAT_COLOR" if c else "FLOAT", "POINT")
        a.data.foreach_set("color" if c else "value", (np.c_[v, np.ones(len(v))] if c else v).astype(np.float32).ravel())
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


class Loft:
    """rows of x, y, z, half height, half width"""
    def __init__(s, name, rows, side=0):
        s.name, s.side = name, side
        s.S = curve(rows, 48)
        s.S[:, 3:] = np.maximum(s.S[:, 3:], .0015)
        s.frame()

    def frame(s):
        s.T = unit(np.gradient(s.S[:, :3], axis=0))
        s.N = unit(np.cross(s.T, Y))
        s.B = np.cross(s.N, s.T)

    def at(s, u):
        u = np.clip(np.asarray(u, float), 0, 1) * 47
        i = np.minimum(u.astype(int), 46)
        f = (u - i)[..., None]
        g = lambda A: A[i] * (1 - f) + A[i + 1] * f
        return g(s.S), unit(g(s.T)), unit(g(s.N)), unit(g(s.B))

    def pt(s, u, a, k=1., o=0.):
        """a point on the surface. a = 0 is the top (the back), pi is the belly, pi/2 is the left side"""
        S, T, N, B = s.at(u)
        a = np.asarray(a, float)
        return S[..., :3] + N * (np.cos(a) * (S[..., 3] * k + o))[..., None] + B * (np.sin(a) * (S[..., 4] * k + o))[..., None]

    def mesh(s, k=1., n=28):
        a = np.linspace(0, 2 * pi, n + 1)[:-1]
        A, U = np.meshgrid(a, np.linspace(0, 1, 48))
        P = s.pt(U, A, k)
        P[0] = P[0].mean(0)
        P[-1] = P[-1].mean(0)
        return P.reshape(-1, 3), grid(n, 48)


# ------------------------------------------------------------------ the shape
DEFAULT = dict(
    body=dict(length=.95, tilt=0, back=[.17, .15], middle=[.18, .16], front=[.20, .15], arch=.0, hump=0, hump_at=.5, hump_wide=.15),
    neck=dict(length=.28, angle=45, thick=[.13, .085], curve=0.),
    head=dict(length=.32, size=.09, width=.075, angle=-15, snout=.5, snout_size=.045),
    legs=dict(count=4, length=.55, top=.085, knee=.042, low=.028, foot=.045, foot_length=.09, foot_height=.03, style="paw", spread=.10, bend=.5),
    tail=dict(length=.35, angle=-50, thick=[.035, .012], curve=.0),
)


def fill(d, base):
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in base.items()}
    for k, v in d.items():
        out[k] = dict(out[k], **v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def rot(a):
    a = math.radians(a)
    return np.array((math.cos(a), 0, math.sin(a)))


class Shape:
    """all lofts of one animal, plus the flat and hard parts"""
    def __init__(s, d):
        s.d = d = fill(d, DEFAULT)
        s.L, s.flats, s.hard = {}, {}, {}
        b, n, h, g, t = (d[k] for k in ("body", "neck", "head", "legs", "tail"))
        swim = int(g["count"]) == 0
        fwd = rot(b["tilt"])
        up = np.array((-fwd[2], 0, fwd[0]))
        mid = np.array((0, 0, (g["length"] + b["middle"][0] * .55) if not swim else .55))
        if int(g["count"]) == 2:
            mid = mid + fwd * b["length"] * .12
        LB = b["length"]
        us = [0, .05, .16, .34, .52, .70, .86, .96, 1.]
        hh = np.interp(us, [0, .16, .5, .84, 1], [b["back"][0] * .8, b["back"][0], b["middle"][0], b["front"][0], b["front"][0] * .75])
        ww = np.interp(us, [0, .16, .5, .84, 1], [b["back"][1] * .8, b["back"][1], b["middle"][1], b["front"][1], b["front"][1] * .75])
        cap = np.array([.05, .62, 1, 1, 1, 1, .98, .66, .05])
        if swim:
            cap = np.array([.10, .30, .62, .90, 1, 1, .97, .92, .85])
        rows = []
        for u, H, W, c in zip(us, hh, ww, cap):
            q = b["hump"] * math.exp(-((u - b["hump_at"]) / b["hump_wide"]) ** 2)
            p = mid + fwd * (u - .5) * LB + up * (b["arch"] * (1 - (2 * u - 1) ** 2) + q * .5)
            rows.append([*p, H * c + q * .5, W * c])
        s.L["torso"] = Loft("torso", rows)
        T = s.L["torso"]
        a0 = T.at(.80 if not swim else .93)[0]
        base = a0[:3] + up * a0[3] * (.25 if not swim else 0)
        nd = rot(n["angle"])
        if swim:
            tip = T.at(1.)[0]
            hs, hw, he = tip[3], tip[4], tip[:3]
            hd = rot(h["angle"])
            base = he - hd * h["length"] * .25
        else:
            NL = n["length"]
            side = np.array((-nd[2], 0, nd[0]))
            pts = [base, base + nd * NL * .34 + side * n["curve"] * NL * .6, base + nd * NL * .7 + side * n["curve"] * NL * .5, base + nd * NL]
            r0, r1 = n["thick"]
            s.L["neck"] = Loft("neck", [[*pts[0], r0 * 1.12, r0 * .85], [*pts[1], r0 * .9, r0 * .72], [*pts[2], (r0 + r1) / 2, (r0 + r1) * .42], [*pts[3], r1, r1 * .85]])
            hd = rot(h["angle"])
            hs, hw = h["size"], h["width"]
            base = pts[3] - hd * h["size"] * .55
        sn, ss = h["snout"], h["snout_size"]
        HL = h["length"]
        low = np.array((-hd[2], 0, hd[0]))
        x1 = 1 - sn
        s.L["head"] = Loft("head", [[*(base), hs * .45, hw * .45], [*(base + hd * HL * x1 * .30), hs * .95, hw * .95], [*(base + hd * HL * x1 * .68), hs, hw],
                                    [*(base + hd * HL * (x1 + sn * .12) - low * hs * .18), hs * .62 + ss * .3, hw * .60 + ss * .3], [*(base + hd * HL * (x1 + sn * .55) - low * hs * .34), ss * 1.05, ss * .92],
                                    [*(base + hd * HL * .95 - low * hs * .36), ss * .86, ss * .80], [*(base + hd * HL - low * hs * .36), ss * .2, ss * .2]])
        if swim:                                   # the head of a swimmer grows straight out of the body
            s.L["head"] = Loft("head", [[*(base), hs * .9, hw * .9], [*(base + hd * HL * .35), hs * .96, hw * .95], [*(base + hd * HL * .62), hs * .78, hw * .78],
                                        [*(base + hd * HL * .85), max(ss, hs * .45), max(ss, hw * .45)], [*(base + hd * HL * .97), ss * .8, ss * .8], [*(base + hd * HL), ss * .15, ss * .15]])
        s.hd, s.hl, s.hlow = hd, HL, low
        # legs
        if not swim:
            k = g["bend"]
            two = int(g["count"]) == 2
            for part, u in ((("hind", .13),) if two else (("hind", .13), ("front", .80))):
                if two:
                    u = .36
                c = T.at(u)[0]
                top = c[2] - c[3] * .1
                for sg in (1, -1):
                    yy = sg * g["spread"]
                    x = c[0]
                    if part == "front":
                        pts = [(x - .01, .82, top, 1.12), (x - .035 * k, 1, top * .60, .74), (x + .012 * k, 1, top * .34, None), (x + .002, 1, top * .13, 0), (x + .008, 1, g["foot_height"] * .9, .1)]
                    elif two:
                        pts = [(x, .8, top, 1.1), (x + .12 * k, 1, top * .72, .8), (x - .10 * k, 1, top * .40, None), (x - .01, 1, top * .12, 0), (x, 1, g["foot_height"] * .9, .1)]
                    else:
                        pts = [(x + .01, .82, top, 1.25), (x + .10 * k, 1, top * .60, .84), (x - .085 * k, 1, top * .33, None), (x - .045 * k, 1, top * .12, 0), (x - .035 * k, 1, g["foot_height"] * .9, .1)]
                    pts = [(pts[0][0], .50, top + c[3] * .22, pts[0][3] * .60)] + pts
                    rad = {None: g["knee"], 0: g["low"], .1: g["low"] * 1.1}
                    rows = [[px, yy * f, pz, rad.get(r, None) or g["top"] * r, (rad.get(r, None) or g["top"] * r) * (.82 if r and r > .2 else .95)] for px, f, pz, r in pts]
                    nm = part + ("L" if sg > 0 else "R")
                    s.L[nm] = Loft(nm, rows, sg)
                    e = rows[-1]
                    fl, fw, fh = g["foot_length"], g["foot"], g["foot_height"]
                    s.L["foot_" + nm] = Loft("foot_" + nm, [[e[0] - fl * .35, yy, fh * .85, fh * .3, fw * .4], [e[0] - fl * .15, yy, fh, fh * 1.05, fw * .85], [e[0] + fl * .28, yy, fh * .92, fh * .95, fw], [e[0] + fl * .58, yy, fh * .72, fh * .7, fw * .85], [e[0] + fl * .70, yy, fh * .5, fh * .2, fw * .3]], sg)
        # tail
        if t["length"] > 0:
            c = T.at(.03)[0]
            p = np.array(c[:3]) + up * c[3] * (.35 if not swim else 0)
            q = -rot(-t["angle"])
            if swim:
                q = -rot(t["angle"])
            q2 = np.array((-q[2], 0, q[0]))
            m = [p + q * t["length"] * v + q2 * t["curve"] * t["length"] * v * v for v in (0, .33, .66, 1)]
            a, z = t["thick"]
            if swim:
                a = max(a, c[3])
            mids = t.get("middle", (a + z) / 2)
            s.L["tail"] = Loft("tail", [[*m[0], a, a * (.9 if not swim else .8)], [*m[1], (a + mids) / 2 if not t.get("middle") else mids, ((a + mids) / 2 if not t.get("middle") else mids) * .9], [*m[2], (mids + z) / 2 if not t.get("middle") else mids, ((mids + z) / 2 if not t.get("middle") else mids) * .85], [*m[3], z * .6, z * .6]])
        # scale to about 1 unit
        P = np.vstack([l.S for l in s.L.values()])
        hi, lo = (P[:, 2] + P[:, 3]).max(), 0.
        long = np.ptp(P[:, 0])
        s.k = min(1. / hi, 1.75 / long) if not swim else 1.75 / long
        dx = -(P[:, 0].max() + P[:, 0].min()) / 2 if not two_legs(d) else 0
        for l in s.L.values():
            l.S[:, 0] += dx
            l.S *= s.k
            if swim:
                l.S[:, 2] += .62 - .55 * s.k
            l.frame()
        s.parts()
        s.head = s.L["head"].at(.4)[0][:3]
        s.samples()

    def parts(s):
        d, H, k = s.d, s.L["head"], s.k
        U = H.d_up = H.at(.5)[2]
        F = H.at(.5)[1]
        for sg in (1, -1):
            W = Y * sg
            e = d.get("ears")
            if e:
                z = e.get("size", .1) * k
                w = e.get("wide", .5) * z
                a = H.pt(np.array(e.get("at", .33)), np.array(math.radians(e.get("angle", 38)) * sg), .82)
                out = unit(U * math.cos(math.radians(e.get("out", 35))) + W * math.sin(math.radians(e.get("out", 35))) - F * e.get("back", .15))
                sh = {"point": [.55, 1, .82, .45, .05], "round": [.6, .95, 1, .8, .25], "leaf": [.35, .8, 1, .7, .1], "big": [.55, 1.1, 1.25, .95, .25]}[e.get("shape", "point")]
                q = [a, a + out * z * .5 + W * z * e.get("droop", 0) * .3, a + out * z - U * z * e.get("droop", 0)]
                wd = F if e.get("shape") == "big" else unit(np.cross(out, F) * .75 + F * .65)
                s.flats.setdefault("ears", []).append((q, wd, [x * w for x in sh], [z * .07, z * .06, z * .045, z * .02], sg))
            o = d.get("horns")
            if o:
                z = o.get("size", .15) * k
                a = H.pt(np.array(o.get("at", .30)), np.array(math.radians(o.get("angle", 25)) * sg), .85)
                kind = o.get("shape", "curved")
                p = {"curved": [(0, 0, 0), (.35, .05, .45), (.45, .15, .85), (.25, .25, 1.15)], "down": [(0, 0, 0), (.42, .0, -.12), (.58, .16, -.55), (.80, .38, -.30)], "straight": [(0, 0, 0), (.06, -.12, .5), (.10, -.25, 1.)],
                     "spiral": [(0, 0, 0), (.3, -.25, .25), (.5, -.35, -.2), (.6, .0, -.45), (.75, .25, -.15)], "knob": [(0, 0, 0), (.05, -.05, .5), (.08, -.1, .9)]}[kind]
                r = o.get("thick", .022) * k
                s.hard.setdefault("horns", []).append(([a + W * x * z + F * y * z + U * h * z for x, y, h in p], [r, r * .9, r * .6, r * .15] if kind != "knob" else [r, r * .8, r * 1.1]))
            o = d.get("tusks")
            if o:
                z = o.get("size", .15) * k
                a = H.pt(np.array(.80), np.array(2.4 * sg), .7)
                r = o.get("thick", .014) * k
                s.hard.setdefault("tusks", []).append(([a, a + F * z * .35 - U * z * .45 + W * z * .12, a + F * z * .95 - U * z * .30 + W * z * .18], [r, r * .9, r * .2]))
            o = d.get("wings")
            if o:
                T = s.L["torso"]
                z = o.get("size", .5) * k
                a = T.pt(np.array(o.get("at", .80)), np.array(1.25 * sg), .95, .004)
                m = T.pt(np.array(max(.05, o.get("at", .80) - .33)), np.array(1.35 * sg), 1.04, .012)
                b = T.pt(np.array(0.0), np.array(.9 * sg), 1.0, .012) - T.T[0] * z * .22
                w = o.get("wide", .2) * z
                s.flats.setdefault("wings", []).append(([a, m, b], T.at(.5)[2], [w * .55, w, w * .9, w * .6, w * .08], [z * .05, z * .06, z * .045, z * .02], sg))
            o = d.get("fins")
            if o:
                T = s.L["torso"]
                z = o.get("size", .3) * k
                a = T.pt(np.array(o.get("at", .74)), np.array(2.0 * sg), .8)
                s.flats.setdefault("fins", []).append(([a, a + W * z * .55 - T.T[24] * z * .22 - T.N[24] * z * .25, a + W * z * .95 - T.T[24] * z * .62 - T.N[24] * z * .35], T.T[24], [z * .18, z * .21, z * .15, z * .02], [z * .05, z * .045, z * .03, z * .01], sg))
        o = d.get("trunk")
        if o:
            z = o.get("size", .5) * k
            a = H.at(.93)[0]
            q = [a[:3] - F * z * .10, a[:3] + F * z * .08 - U * z * .08, a[:3] + F * z * .10 - np.array((0, 0, z * .5)), a[:3] + F * z * .10 - np.array((-z * .02, 0, z * .84)), a[:3] + F * z * .10 - np.array((-z * .20, 0, z * .92))]
            r = o.get("thick", .045) * k
            s.L["trunk"] = Loft("trunk", [[*p, r * f, r * f] for p, f in zip(q, (1.35, 1.15, .74, .50, .40))])
        o = d.get("beak")
        if o:
            z = o.get("size", .15) * k
            r = o.get("thick", .03) * k
            a = H.at(.90)[0][:3]
            c = o.get("hook", .2)
            s.hard["beak"] = [([a - F * z * .15 + U * r * .25, a + F * z * .45 + U * r * .25, a + F * z * .92 - U * z * c * .5, a + F * z - U * z * c], [r * 1.1, r * .8, r * .4, r * .08]), ([a - F * z * .12 - U * r * .45, a + F * z * .42 - U * r * .40, a + F * z * .80 - U * z * c * .45 - U * r * .25], [r * .8, r * .5, r * .08])]
        o = d.get("back_fin")
        if o:
            T = s.L["torso"]
            z = o.get("size", .25) * k
            a = T.pt(np.array(o.get("at", .52)), np.array(0.), .8)
            s.flats["back_fin"] = [([a, a + T.N[24] * z * .55 - T.T[24] * z * .12, a + T.N[24] * z - T.T[24] * z * o.get("sweep", .45)], T.T[24], [z * .42, z * .30, z * .17, z * .02], [z * .07, z * .05, z * .03, z * .01], 0)]
        o = d.get("tail_fin")
        if o and "tail" in s.L:
            e = s.L["tail"]
            z = o.get("size", .3) * k
            a = e.S[-3][:3]
            Wd = Y if o.get("flat", True) else e.N[-3]
            for sg in (1, -1):
                s.flats.setdefault("tail_fin", []).append(([a + e.T[-3] * -.02, a + Wd * sg * z * .45 + e.T[-3] * z * .12, a + Wd * sg * z * .9 + e.T[-3] * z * .5], e.T[-3], [z * .16, z * .20, z * .14, z * .02], [z * .05, z * .04, z * .025, z * .008], sg))

    # nearest place on the body for any point: which loft, how far along, which way the hair lies, how much the head carries it
    def samples(s):
        P, R, T, W, N, Q = [], [], [], [], [], []
        s.names = list(s.L)
        for i, (n, l) in enumerate(s.L.items()):
            P.append(l.S[:, :3])
            R.append((l.S[:, 3] + l.S[:, 4]) / 2)
            u = np.linspace(0, 1, 48)
            back = -l.T if n in ("torso", "neck", "head") else l.T
            T.append(back)
            W.append({"head": u * 0 + 1, "trunk": u * 0 + 1, "neck": sm(u, .12, .95)}.get(n, u * 0))
            N.append(np.full(48, i))
            Q.append(u)
        s.sP, s.sR, s.sT, s.sW, s.sN, s.sU = np.vstack(P), np.maximum(np.concatenate(R), .012), np.vstack(T), np.concatenate(W), np.concatenate(N), np.concatenate(Q)

    def near(s, P):
        out = np.empty(len(P), int)
        for i in range(0, len(P), 20000):
            q = P[i:i + 20000]
            D = np.linalg.norm(q[:, None] - s.sP[None], axis=2) / s.sR[None]
            out[i:i + 20000] = D.argmin(1)
        return out


def two_legs(d):
    return int(d["legs"]["count"]) == 2
