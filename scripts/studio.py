"""Build an Animal: a small 3D studio for layered animal shorts.

blender -b --python studio.py -- check  STORY.json            finds mistakes, draws nothing
blender -b --python studio.py -- still  STORY.json 3 [0.8]    picture of shot 3 (0..1 = moment in the shot)
blender -b --python studio.py -- sheet  STORY.json            one picture per shot, all on one page
blender -b --python studio.py -- layers STORY.json            the animal alone in 6 stages: is the shape right?
blender -b --python studio.py -- draft  STORY.json            small, fast video
blender -b --python studio.py -- final  STORY.json            full-size video. Stopped? Run it again, it goes on. Only changed shots are drawn again
blender -b --python studio.py -- text   STORY.json            new captions, voice or music on the last final, in seconds
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
try:
    import bpy
    import numpy as np
    from mathutils import Vector
except ImportError:
    sys.exit("Run this with Blender:  blender -b --python studio.py -- still STORY.json 1")

FPS = 10
ADD = ("muscles", "fat", "coat", "blood", "frost", "ears", "horns", "tusks", "beak", "wings", "fins", "back_fin", "tail_fin", "trunk", "feet")
OVER = dict(muscles=1.4, fat=1.5, coat=1.3, blood=.4, frost=1.6)
#        from the side of the face (0 = front, 90 = side, 180 = behind), camera height, what we look at, how much of it fills the picture, lens
VIEWS = dict(whole=(48, .34, "whole", .80, 34), side=(84, .40, "whole", .84, 40), front=(12, .30, "whole", .80, 34), low=(38, .10, "whole", .86, 26), high=(48, 1.25, "whole", .74, 34), far=(60, .35, "whole", .42, 34),
             body=(68, .60, "body", .92, 44), hump=(62, .95, "hump", .90, 46), head=(42, .92, "head", .80, 55), face=(24, .95, "head", 1.15, 60), feet=(38, .20, "feet", .88, 50), tail=(128, .60, "tail", .85, 44), ears=(26, 1.02, "ears", .85, 55), behind=(150, .42, "whole", .80, 34))
MOVES = ("in", "out", "around", "rise", "sink", "still")


def ez(x, a=0., b=1.):
    x = min(1, max(0, (x - a) / max(1e-6, b - a)))
    return x * x * (3 - 2 * x)


def die(msgs):
    print("\n".join("FIX  " + m for m in msgs))
    sys.stdout.flush()
    os._exit(1)


def sound_length(p):
    if p.lower().endswith(".wav"):
        with wave.open(p) as w:
            return w.getnframes() / w.getframerate()
    r = subprocess.run([ff("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True)
    return float(r.stdout.strip())


def ff(name="ffmpeg"):
    p = shutil.which(name) or next((x for x in ("/opt/homebrew/bin/" + name, "/usr/local/bin/" + name) if os.path.exists(x)), None)
    if not p:
        die([name + " is missing. Install ffmpeg first, then run this again."])
    return p


def load(path):
    here = os.path.dirname(path)
    try:
        st = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        die(["the story file can't be read: %s" % e])
    bad = []
    if isinstance(st.get("animal"), str):
        n = st["animal"]
        p = next((q for q in (os.path.join(here, n + ".json"), os.path.join(HERE, "..", "animals", n + ".json")) if os.path.exists(q)), None)
        if not p:
            bad.append("there is no animal file called %s.json" % n)
        else:
            st["animal"] = json.load(open(p, encoding="utf-8"))
    from places import PLACES
    if st.get("place", "ice") not in PLACES:
        bad.append("place must be one of: " + ", ".join(PLACES))
    if not st.get("shots"):
        bad.append("the story has no shots")
    for i, s in enumerate(st.get("shots", []), 1):
        w = "shot %d: " % i
        c = s.setdefault("camera", {})
        if c.get("view", "whole") not in VIEWS:
            bad.append(w + "view must be one of: " + ", ".join(VIEWS))
        if c.get("move", "in") not in MOVES:
            bad.append(w + "move must be one of: " + ", ".join(MOVES))
        for d in s.get("do", []):
            x = d.get("add") or d.get("remove")
            if x and x not in ADD:
                bad.append(w + "can't add '%s'. Possible: %s" % (x, ", ".join(ADD)))
            if x in ("ears", "horns", "tusks", "beak", "wings", "fins", "back_fin", "tail_fin", "trunk") and isinstance(st.get("animal"), dict) and not st["animal"].get(x):
                bad.append(w + "this animal has no '%s' in its description" % x)
            if not x and not any(k in d for k in ("head", "wind", "sink")):
                bad.append(w + "an action needs add, remove, head, wind or sink")
        v = next((q for q in (os.path.join(here, "voice", "%02d%s" % (i, e)) for e in (".wav", ".mp3", ".m4a")) if os.path.exists(q)), None)
        s["voice"] = v
        s["n"] = round((max(float(s.get("seconds", 0)), sound_length(v) + float(s.get("pause", .25))) if v else float(s.get("seconds", 2.5))) * FPS)
        if s["n"] < 12 or s["n"] > 600:
            bad.append(w + "seconds must be between 0.4 and 20")
        words = len(s.get("line", "").split())
        if not v and words > s["n"] / FPS * 3.6:
            print("LOOK " + w + "%d words in %.1f seconds is too fast to say" % (words, s["n"] / FPS))
        for d in s.get("do", []):
            if float(d.get("t", 0)) > s["n"] / FPS:
                bad.append(w + "an action starts after the shot has ended")
            if d.get("on"):                                        # start on a spoken word
                ws = [re.sub(r"\W", "", x).lower() for x in s.get("line", "").split()]
                q = re.sub(r"\W", "", d["on"]).lower()
                if q not in ws:
                    bad.append(w + "the word '%s' is not in the line" % d["on"])
                else:
                    d["t"] = word_times(s)[ws.index(q)][0]
    if bad:
        die(bad)
    return st


def word_times(s):
    """when each word of the line starts and ends, shared out by its length. Give "times": [0.1, 0.4, ...] for exact ones"""
    W = s.get("line", "").split()
    if not W:
        return []
    T = sound_length(s["voice"]) if s.get("voice") else s["n"] / FPS - .25
    if s.get("times") and len(s["times"]) == len(W):
        a = [float(x) for x in s["times"]]
    else:
        k = [len(re.sub(r"\W", "", w)) + 2.2 + (2.5 if w[-1] in ",;:" else 5 if w[-1] in ".!?" else 0) for w in W]
        a = [.05 + (T - .1) * sum(k[:i]) / sum(k) for i in range(len(W))]
    return [(a[i], a[i + 1] if i + 1 < len(W) else T) for i in range(len(W))]


def captions(s):
    """short pieces of the line, 2 to 4 words, never across a comma or full stop"""
    W, T = s.get("line", "").split(), word_times(s)
    out, cur = [], []
    for i, w in enumerate(W):
        cur.append(i)
        text = " ".join(W[j] for j in cur)
        if w[-1] in ",.;:!?" or len(cur) == 4 or len(text) > 17:
            out.append((T[cur[0]][0], T[cur[-1]][1], text.rstrip(".,;:")))
            cur = []
    if cur:
        out.append((T[cur[0]][0], T[cur[-1]][1], " ".join(W[j] for j in cur)))
    return out


class Studio:
    def __init__(s, st, w, h, samples):
        s.st = st
        bpy.ops.wm.read_factory_settings(use_empty=True)
        S = s.sc = bpy.context.scene
        s.asp = w / h
        r = S.render
        r.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in {e.identifier for e in type(r).bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE_NEXT"
        S.eevee.taa_render_samples = samples
        S.eevee.use_raytracing = False
        r.resolution_x, r.resolution_y = w, h
        S.view_settings.view_transform = "Khronos PBR Neutral"
        S.view_settings.exposure = float(st.get("brightness", .2))
        r.image_settings.file_format = "PNG"
        r.use_persistent_data = True
        s.film = None
        if st.get("scene") == "penguin":
            import penguin
            s.film = penguin.Film(w, h)
            return
        from body import Shape
        from layers import Animal
        from places import World
        s.world = World(st.get("place", "ice"), st.get("place_colors"))
        used = {d.get("add") for q in st["shots"] for d in q.get("do", [])}
        s.shape = Shape(st["animal"])
        s.a = Animal(s.shape, used & {"ears", "horns", "tusks", "beak", "wings", "fins", "back_fin", "tail_fin", "trunk", "feet"})
        s.used = used
        s.root = bpy.data.objects.new("root", None)
        S.collection.objects.link(s.root)
        for O in s.a.objs.values():
            for o in O:
                o.parent = s.root
        c = bpy.data.cameras.new("cam")
        s.cam = bpy.data.objects.new("cam", c)
        S.collection.objects.link(s.cam)
        S.camera = s.cam
        c.clip_start, c.clip_end = .02, 400
        P = s.a.skinP
        s.lo, s.hi = P.min(0), P.max(0)

        # extras: drinking pool + eyelashes
        def mat(name, col, rough=.3):
            m=bpy.data.materials.new(name); m.use_nodes=True
            bsdf=m.node_tree.nodes["Principled BSDF"]; bsdf.inputs["Base Color"].default_value=(*col,1); bsdf.inputs["Roughness"].default_value=rough
            return m
        bpy.ops.mesh.primitive_cylinder_add(radius=.27, depth=.03, location=(s.hi[0]-.28,0,.015))
        s.water=bpy.context.object; s.water.scale=(1.3,.8,1); s.water.data.materials.append(mat("pool",(.05,.35,.75),.08))
        s.lashes=[]
        for p0,n0 in s.a.eye_at:
            for a in range(7):
                ang=-.9+a*.3
                bpy.ops.mesh.primitive_cone_add(radius1=.0022, radius2=0, depth=.04, location=tuple(p0+n0*.02+np.array((np.sin(ang)*.015+.01,0,np.cos(ang)*.012+.008))))
                o=bpy.context.object; o.rotation_euler=(ang*.7, -1.1, 0); o.data.materials.append(mat("lash",(.02,.01,.01),.6)); o.parent=s.root; s.lashes.append(o)
        print("animal ready:", ", ".join("%s %d" % q for q in s.a.count.items()), flush=True)

    def state(s, i, t):
        """everything that has happened up to second t of shot i"""
        g = {k: 0. for k in ADD}
        q = dict(down=0., side=0., wind=.15, sink=0.)
        for j in range(i + 1):
            sh = s.st["shots"][j]
            now = t if j == i else 1e9
            for d in sorted(sh.get("do", []), key=lambda d: float(d.get("t", 0))):
                a = float(d.get("t", 0))
                x = d.get("add") or d.get("remove")
                over = float(d.get("over", OVER.get(x, .6)))
                k = min(1., max(0., (now - a) / max(.03, over)))
                if d.get("add"):
                    g[x] = max(g[x], k)
                    if x in ("muscles", "coat"):                    # muscles and coat grow over the blood vessels
                        g["blood"] *= 1 - ez(k)
                elif x:
                    g[x] *= 1 - ez(k)
                e = ez(k)
                if "head" in d:
                    y, z = dict(down=(.9, 0), up=(-.55, 0), left=(0, .8), right=(0, -.8), ahead=(0, 0), low=(1., 0))[d["head"]]
                    q["down"] += (y - q["down"]) * e
                    q["side"] += (z - q["side"]) * e
                for z in ("wind", "sink"):
                    if z in d:
                        q[z] += (float(d[z]) - q[z]) * e
        return g, q

    def anchor(s, n):
        L, lo, hi = s.shape.L, s.lo, s.hi
        if n == "body":
            S = L["torso"].at(np.array(.52))[0]
            return S[:3], 2.6 * S[3], np.ptp(L["torso"].S[:, 0]) * 1.05
        if n == "hump":
            b = s.a.d["body"]
            S = L["torso"].at(np.array(b["hump_at"]))[0]
            return S[:3] + np.array((0, 0, S[3] * .45)), 2.1 * S[3], 2.6 * S[3]
        if n in ("head", "ears"):
            H = L["head"]
            c = H.at(np.array(.5))[0][:3]
            z = s.shape.hl * s.shape.k
            if n == "ears" and s.shape.flats.get("ears"):
                e = np.array([x[0][-1] for x in s.shape.flats["ears"]]).mean(0)
                return c * .5 + e * .5, max(z * 1.2, (e[2] - c[2]) * 1.9 + z * .5), z * 1.9
            return c, z * 1.25, z * 1.35
        if n == "feet":
            f = L.get("foot_frontL") or L.get("foot_hindL")
            if f is None:
                return s.anchor("whole")
            g = L.get("frontL") or L["hindL"]
            return np.array((f.S[20, 0], 0., g.S[-8, 2] * .72)), max(.26, g.S[-1, 2] + .24), abs(f.S[0, 1]) * 2 + f.S[:, 4].max() * 2.5
        if n == "tail" and "tail" in L:
            S = L["tail"].at(np.array(.45))[0]
            z = float(np.linalg.norm(L["tail"].S[-1, :3] - L["tail"].S[0, :3]))
            return S[:3], z * 1.1, z * 1.1
        return np.array(((lo[0] + hi[0]) / 2, 0, (lo[2] + hi[2]) / 2)), hi[2] - lo[2], hi[0] - lo[0]

    def frame(s, i, t, clock):
        sh = s.st["shots"][i]
        if s.film:
            s.film.frame(i, t, sh["n"] / FPS)
            return
        A, T = s.a, sh["n"] / FPS
        g, q = s.state(i, t)
        O = A.objs

        def show(n, on):
            for o in O.get(n, []):
                o.hide_render = not on
        c = g["coat"]
        flesh = c < 1
        for n in ("bones", "bone_eyes"):
            show(n, flesh)
        show("muscles", flesh and g["muscles"] > 0)
        show("fat", flesh and g["fat"] > 0)
        show("blood", flesh and g["blood"] > .02)
        show("frost", g["frost"] > .01)
        show("coat", c > 0)
        show("coat_eyes", True)
        show("coat_dark", c > .95)
        show("coat_feet", c > .95)
        for n in ("horns", "tusks", "beak"):
            show("h_" + n, True)
        for n in A.pivot:
            k = g[n[2:]]
            hard = n[2:] in ("horns", "tusks", "beak")
            show(n, k > .01 and (hard or c < .97))
            if k > .01 and (hard or c < .97):
                A.grow(n, k)
        for v in A.drive["muscles"]:
            v.node.outputs[0].default_value = 9. if g["muscles"] >= 1 else -.03 + 1.12 * ez(g["muscles"])
        for v in A.drive["coat"]:
            v.node.outputs[0].default_value = 9. if c >= 1 else -.03 + 1.12 * ez(c)
        A.drive["warm"][0].node.outputs[0].default_value = -clock * 11
        A.drive["cold"][0].node.outputs[0].default_value = -clock * 9
        if flesh and g["fat"] > 0:
            A.fat_at(g["fat"])
        if g["frost"] > .01:
            A.frost_at(g["frost"])
        s.water.hide_render = (i != 3)
        s.water.scale=(1.3+.05*math.sin(clock*3),.8,1)
        for o in s.lashes: o.hide_render = (i < 4)
        A.head(q["down"] + .06 * math.sin(clock * 1.1), q["side"] + .05 * math.sin(clock * .7 + 1))
        swim = "neck" not in s.shape.L
        s.root.rotation_euler = ((.010 if not swim else .05) * math.sin(clock * 1.3), (.006 if not swim else .035) * math.sin(clock * 1.7 + 1), (.012 if not swim else .06) * math.sin(clock * .9))
        s.root.location = (0, 0, -.10 * q["sink"] + (.03 * math.sin(clock * 1.1) if swim else 0))
        s.root.scale = [1 + .004 * math.sin(clock * 2.2)] * 3
        # camera
        cam = sh["camera"]
        az, high, what, fillk, lens = VIEWS[cam.get("view", "whole")]
        mid, tall, long = s.anchor(what)
        u = ez(t / T)
        mv = cam.get("move", "in")
        if what == "whole" and s.asp < 1 and long > tall * .9 and 25 < az < 130:      # a long animal in a tall picture: more from the front
            az *= .72
        az += float(cam.get("turn", 0)) + ((u - .5) * 40 if mv == "around" else (u - .5) * 7 if mv != "still" else 0)
        z = float(cam.get("zoom", 1)) * {"in": .90 + .20 * u, "out": 1.12 - .22 * u}.get(mv, 1.)
        a = math.radians(az)
        across = long * abs(math.sin(a)) + ((s.hi[1] - s.lo[1]) * (1 if "neck" in s.shape.L else .3) if what == "whole" else tall * .4) * abs(math.cos(a))
        need = max(tall, across / s.asp / (.97 if what == 'whole' else 1)) / fillk / z
        d = need / (2 * math.tan(math.atan(12 / lens)))
        if what == "whole" and "neck" in s.shape.L:          # seen from the front the head is much closer: step back so it stays in the picture
            k = min(1., max(0., (math.cos(a) - .80) / .17))
            d += long * .55 * k * k * (3 - 2 * k)
        aim = Vector(mid) + Vector(cam.get("aim", (0, 0, 0)))
        if s.asp < 1:
            aim.z -= need * .045                               # leave room for the words
        aim.z = max(aim.z, need * .16) if "neck" in s.shape.L else aim.z
        hz = high * s.hi[2] if what == "whole" else mid[2] + (high - mid[2] / max(.01, s.hi[2])) * .5 * s.hi[2]
        hz += {"rise": (u - .5) * .5, "sink": (.5 - u) * .5}.get(mv, 0) * need
        p = Vector((aim.x + math.cos(a) * d, aim.y - math.sin(a) * d, max(.07, hz + float(cam.get("height", 0)))))
        p += Vector((math.sin(clock * 1.9), math.sin(clock * 1.5 + 1), math.sin(clock * 2.2 + 2))) * .003
        ground = s.world.z(p.x, p.y) + .06
        p.z = max(p.z, ground)
        s.cam.location = p
        s.cam.rotation_euler = (aim - p).to_track_quat("-Z", "Y").to_euler()
        C = s.cam.data
        C.sensor_fit, C.sensor_height, C.lens = "VERTICAL", 24, lens
        C.dof.use_dof = what != "whole"
        C.dof.focus_distance = max(.1, (aim - p).length - (.10 if what in ("head", "ears") else .05))
        C.dof.aperture_fstop = 5.6
        L = sh.get("sun", {})
        s.world.aim_light(p, aim, L.get("side"), L.get("height"))
        s.world.blow(clock, q["wind"], p)

    def shoot(s, path):
        s.sc.render.filepath = path[:-4] + ".part.png"
        bpy.ops.render.render(write_still=True)
        os.replace(path[:-4] + ".part.png", path)


def caption_picture(words, w, h, path):
    """clean white words on a see-through picture"""
    sc = bpy.data.scenes.new("cap")
    c = bpy.data.curves.new("cap", "FONT")
    font = os.path.join(HERE, "font", "Montserrat-ExtraBold.ttf")
    if os.path.exists(font):
        c.font = bpy.data.fonts.load(font, check_existing=True)
    c.body, c.align_x, c.align_y, c.size = words, "CENTER", "CENTER", 1.
    m = []
    for name, col, alpha in (("w", 1., 1.), ("b", .0, .13)):
        k = bpy.data.materials.new(name)
        k.use_nodes = True
        t = k.node_tree
        o = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL")
        e, x, y = (t.nodes.new("ShaderNode" + q) for q in ("Emission", "BsdfTransparent", "MixShader"))
        e.inputs[0].default_value = (col, col, col, 1)
        y.inputs[0].default_value = alpha
        t.links.new(x.outputs[0], y.inputs[1]); t.links.new(e.outputs[0], y.inputs[2]); t.links.new(y.outputs[0], o.inputs[0])
        k.surface_render_method = "BLENDED"
        m.append(k)
    first = None
    for z, fat, dy, k in [(0, 0, 0, 0)] + [(-.05 * (j + 1), .012 + .014 * j, -.035, 1) for j in range(6)]:     # soft shadow from a few see-through copies
        q = c.copy()
        q.offset = fat
        q.materials.append(m[k])
        o = bpy.data.objects.new("t", q)
        o.location = (0, dy, z)
        sc.collection.objects.link(o)
        first = first or o
    cd = bpy.data.cameras.new("capcam")
    cd.type = "ORTHO"
    cam = bpy.data.objects.new("capcam", cd)
    cam.location.z = 10
    sc.collection.objects.link(cam)
    sc.camera = cam
    r = sc.render
    r.engine = bpy.context.scene.render.engine if "EEVEE" in bpy.context.scene.render.engine else "BLENDER_EEVEE"
    r.resolution_x, r.resolution_y, r.film_transparent = w, h, True
    sc.view_settings.view_transform = "Standard"
    r.image_settings.file_format, r.image_settings.color_mode, r.filepath = "PNG", "RGBA", path
    sc.eevee.taa_render_samples = 16
    sc.view_layers[0].update()
    units = max(24. if w > h else 11.2, first.dimensions.x / .86)
    cd.sensor_fit, cd.ortho_scale = "HORIZONTAL", units
    cam.location.y = units * h / w * (.38 if w > h else .235)
    bpy.ops.render.render(write_still=True, scene=sc.name)
    bpy.data.scenes.remove(sc)


def pixels(p):
    i = bpy.data.images.load(p)
    a = np.array(i.pixels[:], "f").reshape(i.size[1], i.size[0], 4)
    bpy.data.images.remove(i)
    return a


def save(a, p):
    i = bpy.data.images.new("o", a.shape[1], a.shape[0])
    i.pixels.foreach_set(a.astype("f").ravel())
    i.file_format, i.filepath_raw = "PNG", p
    i.save()
    bpy.data.images.remove(i)


def lay_over(p, layer):
    a, b = pixels(p), pixels(layer)
    k = b[..., 3:]
    a[..., :3] = a[..., :3] * (1 - k) + b[..., :3] * k
    save(a, p)


def page(files, out, cols):
    A = [pixels(f)[:, :, :] for f in files]
    A += [A[0] * 0 + (0, 0, 0, 1)] * (-len(A) % cols)
    save(np.vstack([np.hstack(A[i:i + cols]) for i in range(0, len(A), cols)][::-1]), out)


def mark(st, i):
    """a fingerprint of everything that decides how shot i looks"""
    q = [st.get("scene"), st.get("animal"), st.get("place"), st.get("place_colors"), st.get("brightness"), st.get("size"), i, sum(x["n"] for x in st["shots"][:i]), st["shots"][i]["n"]]
    q += [x.get("do") for x in st["shots"][:i + 1]] + [st["shots"][i].get("camera"), st["shots"][i].get("sun")]
    return hashlib.md5(json.dumps(q, sort_keys=True).encode()).hexdigest()


def video(st, here, D, name, w, h):
    n = sum(x["n"] for x in st["shots"])
    c = [ff(), "-v", "error", "-y"]
    lst = os.path.join(D, "list.txt")
    with open(lst, "w") as f:
        for i, x in enumerate(st["shots"]):
            for q in range(x["n"]):
                f.write("file 'shot%02d/%04d.png'\nduration %.6f\n" % (i + 1, q, 1 / FPS))
    c += ["-f", "concat", "-safe", "0", "-r", str(FPS), "-i", lst]
    k, last, G, z = 1, "0:v", [], 0
    shutil.rmtree(os.path.join(D, "words"), ignore_errors=True)
    os.makedirs(os.path.join(D, "words"))
    for i, x in enumerate(st["shots"]):
        for a, b, t in captions(x) if st.get("captions", True) else []:
            p = os.path.join(D, "words", "%03d.png" % k)
            caption_picture(t, w, h, p)
            c += ["-i", p]
            G.append("[%s][%d:v]overlay=enable='between(n,%d,%d)'[v%d]" % (last, k, z + round(a * FPS), min(z + x["n"], z + round(b * FPS)) - 1, k))
            last, k = "v%d" % k, k + 1
        z += x["n"]
    sound, z = [], 0
    for x in st["shots"]:
        if x["voice"]:
            c += ["-i", x["voice"]]
            G.append("[%d:a]aresample=48000,aformat=channel_layouts=stereo,adelay=%d:all=1[s%d]" % (k, round(z / FPS * 1000), k))
            sound.append("[s%d]" % k)
            k += 1
        z += x["n"]
    m = next((os.path.join(here, q) for q in ("music.mp3", "music.wav", "music.m4a") if os.path.exists(os.path.join(here, q))), None)
    full = next((os.path.join(here, q) for q in ("sound.wav", "sound.mp3", "sound.m4a") if os.path.exists(os.path.join(here, q))), None)
    if full:
        c += ["-i", full]
        G = [g for g in G if ":a]" not in g]
        G.append("[%d:a]aresample=48000,apad[aout]" % k)
        sound = [1]
    elif m or sound:
        if m:
            c += ["-stream_loop", "-1", "-i", m]
            G.append("[%d:a]aresample=48000,aformat=channel_layouts=stereo,volume=%.3f[s%d]" % (k, .13 if sound else .8, k))
            sound.append("[s%d]" % k)
        G.append("%samix=inputs=%d:duration=longest:normalize=0,apad,alimiter=limit=0.9[aout]" % ("".join(sound), len(sound)))
    out = os.path.join(here, name + ".mp4")
    if G:
        with open(os.path.join(D, "graph.txt"), "w") as f:
            f.write(";\n".join(G))
        c += ["-filter_complex", ";".join(G)]
    c += ["-map", "[%s]" % last if last != "0:v" else "0:v"]
    if sound:
        c += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    subprocess.run(c + ["-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", str(FPS), "-t", "%.4f" % (n / FPS), "-movflags", "+faststart", out], check=True)
    print("saved", out, "" if sound else "(silent: put your voice in voice/01.wav, voice/02.wav ... one file per shot)", flush=True)


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(a) < 2 or a[0] not in ("check", "still", "sheet", "layers", "draft", "final", "text"):
        sys.exit(__doc__)
    cmd, path = a[0], os.path.abspath(a[1])
    st, here = load(path), os.path.dirname(path)
    print("story ok: %d shots, %.1f seconds, %d words" % (len(st["shots"]), sum(x["n"] for x in st["shots"]) / FPS, sum(len(x.get("line", "").split()) for x in st["shots"])), flush=True)
    if cmd == "check":
        return
    W, H = st.get("size", [1080, 1920])
    k = {"draft": .4, "sheet": .4, "layers": .4}.get(cmd, 1)
    w, h = int(W * k) // 2 * 2, int(H * k) // 2 * 2
    starts, z = [], 0
    for x in st["shots"]:
        starts.append(z)
        z += x["n"]
    P = os.path.join(here, "stills")
    if cmd == "layers":
        Q = [("whole", []), ("whole", ["muscles"]), ("whole", ["muscles", "fat"]), ("whole", ["muscles", "fat", "coat"]), ("side", ["muscles", "coat"]), ("face", ["muscles", "coat"])]
        st = dict(st, shots=[dict(n=60, camera=dict(view=v, move="still"), do=[dict(add=x, t=0, over=.01) for x in d]) for v, d in Q])
        for i, x in enumerate(st["shots"]):                    # each picture stands alone
            x["do"] = ([dict(remove=y, t=0, over=.01) for y in ("muscles", "fat", "coat")] if i else []) + [dict(d, t=.1) for d in x["do"]]
        os.makedirs(P, exist_ok=True)
        s = Studio(st, w, h, 24)
        F = []
        for i in range(6):
            s.st = dict(st, shots=[st["shots"][i]])
            F.append(os.path.join(P, "layer%d.png" % (i + 1)))
            s.frame(0, 1.5, 1.5)
            s.shoot(F[-1])
        page(F, os.path.join(P, "layers.png"), 3 if w > h else 6)
        print("saved", os.path.join(P, "layers.png"))
        return
    if cmd in ("still", "sheet"):
        os.makedirs(P, exist_ok=True)
        s = Studio(st, w, h, 24 if cmd == "sheet" else 48)
        F = []
        for i in range(len(st["shots"])) if cmd == "sheet" else [int(a[2]) - 1 if len(a) > 2 else 0]:
            x = st["shots"][i]
            m = float(a[3]) if len(a) > 3 else float(x.get("still", .75))
            t = m * x["n"] / FPS
            s.frame(i, t, starts[i] / FPS + t)
            o = os.path.join(P, "shot%02d.png" % (i + 1))
            s.shoot(o)
            for p, q, words in captions(x) if st.get("captions", True) else []:
                if p <= t < q:
                    caption_picture(words, w, h, o[:-4] + "_w.png")
                    lay_over(o, o[:-4] + "_w.png")
                    os.remove(o[:-4] + "_w.png")
            print("saved", o, flush=True)
            F.append(o)
        if cmd == "sheet":
            page(F, os.path.join(P, "sheet.png"), 3 if w > h else 5)
            print("saved", os.path.join(P, "sheet.png"))
        return
    ff()
    name = "final" if cmd == "text" else cmd
    D = os.path.join(here, "frames_" + name)
    s, total, done = None, z, 0
    for i, x in enumerate(st["shots"]):
        if os.environ.get("ONLY_SHOT") and i + 1 != int(os.environ["ONLY_SHOT"]):
            continue
        d = os.path.join(D, "shot%02d" % (i + 1))
        m = mark(st, i)
        f = os.path.join(d, "mark.txt")
        same = os.path.exists(f) and open(f).read() == m
        if cmd == "text":
            if not same or any(not os.path.exists(os.path.join(d, "%04d.png" % q)) for q in range(x["n"])):
                die(["shot %d changed since the last final. Run final again: it only draws what changed." % (i + 1)])
            continue
        if not same:
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d)
            open(f, "w").write(m)
        todo = [q for q in range(x["n"]) if not os.path.exists(os.path.join(d, "%04d.png" % q))]
        if todo and not s:
            s = Studio(st, w, h, 4 if cmd == "draft" else 32)
        for q in todo:
            s.frame(i, q / FPS, (starts[i] + q) / FPS)
            s.shoot(os.path.join(d, "%04d.png" % q))
        done += x["n"]
        print("shot %d of %d done, %d of %d pictures" % (i + 1, len(st["shots"]), done, total), flush=True)
    if os.environ.get("SKIP_VIDEO"):
        print("frames done, skipping video")
        return
    video(st, here, D, name, w, h)


try:
    main()
except SystemExit:
    raise
except BaseException:
    import traceback
    traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1)
