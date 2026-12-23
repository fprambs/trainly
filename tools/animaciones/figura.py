"""Figura anatómica de Trainly: cuerpo gris con la musculatura marcada y los músculos que trabajan en color.

El cuerpo y el esqueleto salen de los datos libres de MakeHuman (CC0). La musculatura (musculos.py), el short, el
pelo y los materiales son propios. Cambiando CUERPO o COLORES se obtiene otro personaje.
Unidades: metros. Mira hacia -Y, arriba es +Z y su izquierda es +X.
"""

import gzip
import json
import math
import random
import subprocess
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

import musculos
from comun import enlazar, material, srgb

M = "macrodetails/"
CUERPO = {
    M + "caucasian-male-young": 0.7,
    M + "african-male-young": 0.3,
    M + "universal-male-young-maxmuscle-averageweight": 1.0,
    M + "proportions/male-young-maxmuscle-averageweight-idealproportions": 0.9,
    "torso/torso-muscle-pectoral-incr": 0.45,
    "torso/torso-muscle-dorsi-incr": 0.45,
    "stomach/stomach-tone-incr": 0.6,
    "head/head-square": 0.45,
    "chin/chin-width-incr": 0.35,
    "chin/chin-bones-incr": 0.35,
}
for _l in "lr":
    CUERPO |= {
        f"arms/{_l}-upperarm-shoulder-muscle-incr": 0.35,
        f"arms/{_l}-upperarm-muscle-incr": 0.35,
        f"arms/{_l}-lowerarm-muscle-incr": 0.25,
    }
COLORES = {
    "piel": "#B4B0AE", "surco": "#383433", "tendon": "#B7B3B0", "brillo": "#EFEDEA", "principal": "#D21F1B", "secundario": "#E08C80",
    "short": "#15161C", "vivo": "#5B4FE6", "pelo": "#3A3B40",
}  # fmt: skip

LADO = 3072  # resolución del mapa de músculos
REPO = "https://raw.githubusercontent.com/makehumancommunity/mpfb2/master/src/mpfb/data"


def descargar(cache: Path):
    """Baja los datos de MakeHuman que se usan (unos 9 MB) la primera vez."""
    base = Path(cache) / "makehuman"
    rutas = ["3dobjs/base.obj", "rigs/standard/rig.default.json", "rigs/standard/weights.default.json"]
    for r in rutas + [f"targets/{t}.target.gz" for t in CUERPO]:
        d = base / r
        if not d.exists():
            d.parent.mkdir(parents=True, exist_ok=True)
            tmp = d.with_name(d.name + ".parte")
            subprocess.run(["curl", "-fsSL", "-o", str(tmp), f"{REPO}/{r}"], check=True)
            tmp.rename(d)
    return base


class Figura:
    def __init__(self, datos: Path, principal=(), secundario=()):
        self.d, self.principal, self.secundario = Path(datos), principal, secundario
        self._leer_malla()
        self._leer_huesos()
        self._leer_pesos()
        self._armadura()
        self._vestir()

    # ---------- datos ----------
    def _leer_malla(self):
        co, self.caras, grupo, vt = [], {}, None, []
        self.uv = {}
        for ln in open(self.d / "3dobjs/base.obj"):
            p = ln.split()
            if not p:
                continue
            if p[0] == "v":
                co.append(Vector(map(float, p[1:4])))
            elif p[0] == "vt":
                vt.append((float(p[1]), float(p[2])))
            elif p[0] == "g":
                grupo = p[1]
            elif p[0] == "f":
                cara = [int(x.split("/")[0]) - 1 for x in p[1:]]
                self.caras.setdefault(grupo, []).append(cara)
                if grupo == "body":
                    self.uv[tuple(cara)] = [vt[int(x.split("/")[1]) - 1] for x in p[1:]]
        for t, w in CUERPO.items():
            for ln in gzip.open(self.d / f"targets/{t}.target.gz", "rt"):
                p = ln.split()
                if len(p) == 4 and p[0] != "#":
                    co[int(p[0])] += w * Vector(map(float, p[1:]))
        co = [Vector((v.x, -v.z, v.y)) * 0.1 for v in co]
        piso = min(co[i].z for f in self.caras["body"] for i in f)
        self.co = [v - Vector((0, 0, piso)) for v in co]
        self.alto = max(self.co[i].z for f in self.caras["body"] for i in f)

    def _leer_huesos(self):
        cubos = {g: sorted({i for f in fs for i in f}) for g, fs in self.caras.items() if g.startswith("joint-")}
        r = json.load(open(self.d / "rigs/standard/rig.default.json"))
        r = r.get("bones", r)

        def punto(e):
            s = e["strategy"]
            if s == "CUBE":
                ids = cubos[e["cube_name"]]
            elif s == "VERTEX":
                ids = [e["vertex_index"]]
            else:
                ids = e["vertex_indices"]
            return sum((self.co[i] for i in ids), Vector()) / len(ids)

        self.huesos = {
            n: dict(h=punto(b["head"]), t=punto(b["tail"]), roll=b["roll"], padre=b["parent"] or None)
            for n, b in r.items()
        }
        orden = []

        def baja(p):
            for n, b in self.huesos.items():
                if b["padre"] == p:
                    orden.append(n)
                    baja(n)

        baja(None)
        self.orden = orden

    def _leer_pesos(self):
        w = json.load(open(self.d / "rigs/standard/weights.default.json"))["weights"]
        self.pesos = [{} for _ in self.co]
        for h, lista in w.items():
            for i, x in lista:
                if x > 1e-4:
                    self.pesos[i][h] = x

    def _armadura(self):
        a = bpy.data.armatures.new("Esqueleto")
        self.arm = enlazar(bpy.data.objects.new("Esqueleto", a))
        bpy.context.view_layer.objects.active = self.arm
        bpy.ops.object.mode_set(mode="EDIT")
        for n in self.orden:
            b = self.huesos[n]
            e = a.edit_bones.new(n)
            e.head, e.tail, e.roll = b["h"], b["t"], b["roll"]
            if b["padre"]:
                e.parent = a.edit_bones[b["padre"]]
        bpy.ops.object.mode_set(mode="OBJECT")
        self.arm.hide_render = True
        self.reposo = {n: a.bones[n].matrix_local.copy() for n in self.orden}

    # ---------- mallas con piel ----------
    def malla(self, nombre, caras, mats, desplazar=None, extra=None):
        """Crea un objeto con las caras dadas (índices de la malla base) y sus pesos."""
        usados = sorted({i for f in caras for i in f})
        idx = {v: k for k, v in enumerate(usados)}
        me = bpy.data.meshes.new(nombre)
        me.from_pydata([self.co[i] for i in usados], [], [[idx[i] for i in f] for f in caras])
        ob = enlazar(bpy.data.objects.new(nombre, me))
        gr = {}
        for k, v in enumerate(usados):
            for h, x in self.pesos[v].items():
                if h not in gr:
                    gr[h] = ob.vertex_groups.new(name=h)
                gr[h].add([k], x, "REPLACE")
        for m in mats:
            me.materials.append(m)
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        if caras and tuple(caras[0]) in self.uv:
            me.uv_layers.new(name="UV").data.foreach_set(
                "uv", [c for f in caras for par in self.uv[tuple(f)] for c in par]
            )
        return ob

    def ligar(self, ob, subdiv=1, grosor=0.0, alisar=0):
        m = ob.modifiers.new("Esqueleto", "ARMATURE")
        m.object = self.arm
        m.use_deform_preserve_volume = True
        if alisar:
            c = ob.modifiers.new("Alisar", "CORRECTIVE_SMOOTH")
            c.iterations = alisar
            c.factor = 0.5
            c.use_only_smooth = False
        if grosor:
            s = ob.modifiers.new("Grosor", "SOLIDIFY")
            s.thickness, s.offset = grosor, -1
        if subdiv:
            s = ob.modifiers.new("Subdiv", "SUBSURF")
            s.levels = s.render_levels = subdiv
        ob.parent = self.arm

    def _cortar(self, ob, cortes, inflar, alisar):
        """Recorta una prenda con planos (punto, normal: se descarta el lado de la normal), la infla y alisa."""
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        for p, n, filtro in cortes:
            geom = [f for f in bm.faces if filtro is None or filtro(f.calc_center_median())]
            es = {e for f in geom for e in f.edges}
            vs = {v for f in geom for v in f.verts}
            bmesh.ops.bisect_plane(bm, geom=list(vs) + list(es) + geom, plane_co=p, plane_no=n)
            fuera = [
                f
                for f in bm.faces
                if (filtro is None or filtro(f.calc_center_median())) and (f.calc_center_median() - p).dot(n) > 0
            ]
            bmesh.ops.delete(bm, geom=fuera, context="FACES")
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0012)
        bm.normal_update()
        for _ in range(alisar):
            nuevo = {}
            for v in bm.verts:
                borde = [e for e in v.link_edges if e.is_boundary]
                vec = [e.other_vert(v).co for e in (borde or v.link_edges)]
                nuevo[v] = v.co.lerp(sum(vec, Vector()) / len(vec), 0.5)
            for v, c in nuevo.items():
                v.co = c
        bm.normal_update()
        normales = {v: v.normal.copy() for v in bm.verts}
        for v, n in normales.items():
            v.co += n * (inflar(v.co) if callable(inflar) else inflar)
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))

    def _ribete(self, prenda, radio, lados=8):
        """Vivo de otro color cosido a los bordes de la prenda (cuello, sisas y dobladillo)."""
        me = prenda.data
        bm = bmesh.new()
        bm.from_mesh(me)
        nombres = [g.name for g in prenda.vertex_groups]
        libres, verts, caras, pesos = {e for e in bm.edges if e.is_boundary}, [], [], []
        while libres:
            e = libres.pop()
            ini, v = e.verts
            lazo = [ini, v]
            while v is not ini:
                sig = next((x for x in v.link_edges if x in libres), None)
                if sig is None:
                    break
                libres.discard(sig)
                v = sig.other_vert(v)
                lazo.append(v)
            if v is not ini or len(lazo) < 12:
                continue
            lazo.pop()
            n = len(lazo)
            cs = [x.co.copy() for x in lazo]
            for _ in range(6):
                cs = [(cs[k - 1] + 2 * cs[k] + cs[(k + 1) % n]) / 4 for k in range(n)]
            b0 = len(verts)
            for k in range(n):
                t = (cs[(k + 1) % n] - cs[k - 1]).normalized()
                u = (lazo[k].normal - t * lazo[k].normal.dot(t)).normalized()
                w = t.cross(u)
                for q in range(lados):
                    a = 2 * math.pi * q / lados
                    verts.append(cs[k] + (u * math.cos(a) + w * math.sin(a) * 1.5) * radio)
                    pesos.append(me.vertices[lazo[k].index].groups)
            for k in range(n):
                for q in range(lados):
                    k2, q2 = (k + 1) % n, (q + 1) % lados
                    caras.append([b0 + k * lados + q, b0 + k2 * lados + q, b0 + k2 * lados + q2, b0 + k * lados + q2])
        bm.free()
        m2 = bpy.data.meshes.new("Ribete")
        m2.from_pydata(verts, [], caras)
        m2.materials.append(self.mat["ribete"])
        m2.polygons.foreach_set("use_smooth", [True] * len(m2.polygons))
        ob = enlazar(bpy.data.objects.new("Ribete", m2))
        for g in nombres:
            ob.vertex_groups.new(name=g)
        for k, gs in enumerate(pesos):
            for g in gs:
                ob.vertex_groups[g.group].add([k], g.weight, "REPLACE")
        self.ligar(ob, subdiv=1, alisar=4)

    # ---------- piel con musculatura ----------
    def _hornear(self):
        """Calcula el mapa de músculos en el espacio de la textura (una vez; queda en caché)."""
        lado = LADO
        clave = musculos.firma(CUERPO, lado)
        ruta = self.d.parent / f"musculos_{lado}_{clave}.npz"
        if ruta.exists():
            z = np.load(ruta, allow_pickle=False)
            return {k: z[k] for k in z.files}
        caras = [f for f in self.caras["body"]]
        brazo = {n for n in self.huesos if n.startswith(("upperarm", "lowerarm", "wrist", "finger", "metacarpal"))}
        pierna = {n for n in self.huesos if n.startswith(("upperleg", "lowerleg", "foot", "toe"))}
        suma = lambda s: [sum(x for h, x in w.items() if h in s) for w in self.pesos]
        fasc = musculos.definir(musculos.Trazador(self.co, caras, self.huesos, suma(brazo), suma(pierna)))
        co = np.array([tuple(c) for c in self.co])
        nor = np.zeros_like(co)
        tri, uvt = [], []
        for f in caras:
            u = self.uv[tuple(f)]
            for k in range(1, len(f) - 1):
                tri.append((f[0], f[k], f[k + 1]))
                uvt.append((u[0], u[k], u[k + 1]))
        tri, uvt = np.array(tri), np.array(uvt)
        fn = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
        for k in range(3):
            np.add.at(nor, tri[:, k], fn)
        nor /= np.linalg.norm(nor, axis=1, keepdims=True) + 1e-12
        idx = np.full((lado, lado), -1, np.int32)
        bar = np.zeros((lado, lado, 3), np.float32)
        px = uvt * lado - 0.5
        for i, (a, b, c) in enumerate(px):  # rasteriza cada triángulo, con un borde de seguridad en las costuras
            x0, y0 = np.floor(np.minimum(np.minimum(a, b), c)).astype(int) - 3
            x1, y1 = np.ceil(np.maximum(np.maximum(a, b), c)).astype(int) + 4
            x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, lado), min(y1, lado)
            gx, gy = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
            den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(den) < 1e-9 or x1 <= x0 or y1 <= y0:
                continue
            u = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / den
            v = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / den
            w = 1 - u - v
            m = np.minimum(np.minimum(u, v), w)
            paso = 3.0 / max(math.sqrt(abs(den)), 1.0)
            sub = idx[y0:y1, x0:x1]
            dentro = m >= -1e-4
            pon = dentro | ((m > -paso) & (sub < 0))
            sub[pon] = i
            bar[y0:y1, x0:x1][pon] = np.stack([u, v, w], -1)[pon]
        ys, xs = np.where(idx >= 0)
        T, B = tri[idx[ys, xs]], bar[ys, xs]
        X = sum(co[T[:, k]] * B[:, k : k + 1] for k in range(3))
        N = sum(nor[T[:, k]] * B[:, k : k + 1] for k in range(3))
        nombres, ident, mejor, segundo, fibra, mismo = musculos.evaluar(X, N, fasc)
        z = dict(ys=ys.astype(np.int16), xs=xs.astype(np.int16), pos=X.astype(np.float32), ident=ident, mejor=mejor,
                 segundo=segundo, fibra=fibra, mismo=mismo, nombres=np.array(nombres), lado=np.array(lado))  # fmt: skip
        for vieja in ruta.parent.glob(f"musculos_{lado}_*.npz"):
            vieja.unlink()
        np.savez(ruta, **z)
        return z

    def _imagen(self, nombre, datos, lado):
        im = bpy.data.images.new(nombre, lado, lado, alpha=False, float_buffer=True)
        im.colorspace_settings.name = "Non-Color"
        im.pixels.foreach_set(datos.astype(np.float32).ravel())
        im.pack()
        return im

    def _piel(self):
        z = self._hornear()
        lado = int(z["lado"])
        alto, color = musculos.pintar(
            z, self.principal, self.secundario, {k: np.array(srgb(v)[:3]) for k, v in COLORES.items()}
        )
        self.mapa = z
        at = lambda v, base: self._rellenar(z, v, base, lado)
        m = material("Piel", "#FFFFFF", rough=0.46)
        nt, b = m.node_tree, m.node_tree.nodes["Principled BSDF"]
        L = nt.links.new
        tc, th = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeTexImage")
        tc.image = self._imagen("Color", at(color, srgb(COLORES["tendon"])[:3]), lado)
        th.image = self._imagen("Relieve", at(np.repeat(alto[:, None], 3, 1), (0.5, 0.5, 0.5)), lado)
        tc.interpolation = th.interpolation = "Cubic"
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = 1.0
        bp.inputs["Distance"].default_value = 0.017
        L(tc.outputs[0], b.inputs["Base Color"])
        L(th.outputs[0], bp.inputs["Height"])
        L(bp.outputs[0], b.inputs["Normal"])
        b.inputs["Subsurface Weight"].default_value = 0.05
        b.inputs["Subsurface Radius"].default_value = (0.006, 0.004, 0.003)
        b.inputs["Subsurface Scale"].default_value = 1.0
        return m

    def _rellenar(self, z, v, base, lado):
        im = np.ones((lado, lado, 4), np.float32)
        im[..., :3] = base
        im[z["ys"], z["xs"], :3] = v
        return im

    def _vestir(self):
        C, H = COLORES, self.huesos
        self.mat = {
            "piel": self._piel(),
            "short": material("Short", C["short"], rough=0.7, sheen=0.25, bump=(900, 0.12)),
            "ribete": material("Vivo", C["vivo"], rough=0.6),
            "pelo": material("Pelo", C["pelo"], rough=0.5),
            "ceja": material("Ceja", "#6E6A68", rough=0.8),
        }
        cuerpo = self.caras["body"]
        cen = lambda f: sum((self.co[i] for i in f), Vector()) / len(f)
        cad, rod = H["upperleg01.L"]["h"], H["lowerleg01.L"]["h"]
        brazo = {n for n in H if n.startswith(("upperarm", "lowerarm", "wrist", "finger", "metacarpal"))}
        w = lambda i, s: sum(x for h, x in self.pesos[i].items() if h in s)
        z_cint = cad.z + 0.055
        piernas = [f for f in cuerpo if rod.z < cen(f).z < z_cint + 0.05 and max(w(i, brazo) for i in f) < 0.2]
        self.short = self.malla("Short", piernas, [self.mat["short"]])
        cortes = [(Vector((0, 0, z_cint)), Vector((0, 0, 1)), None)]
        for s in (1, -1):
            a, b = Vector((s * cad.x, cad.y, cad.z)), Vector((s * rod.x, rod.y, rod.z))
            cortes.append((a.lerp(b, 0.42), (b - a).normalized(), lambda c, s=s: c.x * s > 0))
        self._cortar(self.short, cortes, 0.0085, 2)
        self._ribete(self.short, 0.0022)
        self.ligar(self.short, subdiv=2, grosor=0.002, alisar=5)

        bm = bmesh.new()
        bm.from_mesh(self.short.data)
        borde = [e.verts[0].co.lerp(e.verts[1].co, k / 6) for e in bm.edges if e.is_boundary for k in range(7)]
        kd = KDTree(len(borde))
        for k, v in enumerate(borde):
            kd.insert(v, k)
        kd.balance()
        bvh = BVHTree.FromBMesh(bm)
        bm.free()

        def tapada(f):
            cerca = [bvh.find_nearest(self.co[i], 0.05)[0] for i in f]
            return all(q is not None and kd.find(q)[2] > 0.02 for q in cerca)

        self.cuerpo = self.malla("Cuerpo", [f for f in cuerpo if not tapada(f)], [self.mat["piel"]])
        self.ligar(self.cuerpo, subdiv=2, alisar=4)
        self._cara()
        self._pelo()

    def _rigido(self, ob, hueso):
        g = ob.vertex_groups.new(name=hueso)
        g.add(range(len(ob.data.vertices)), 1.0, "REPLACE")

    def _cara(self):
        """Ojos lisos, como de estatua."""
        ojo = material("Ojo", "#BDBBB9", rough=0.35)
        for lado, g in (("L", "helper-l-eye"), ("R", "helper-r-eye")):
            P = [self.co[i] for i in {i for f in self.caras[g] for i in f}]
            a, b = (Vector([fn(p[k] for p in P) for k in range(3)]) for fn in (min, max))
            bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=(b.x - a.x) / 2)
            ob = bpy.context.object
            ob.name = "Ojo." + lado
            ob.data.transform(Matrix.Translation((a + b) / 2))
            ob.data.materials.append(ojo)
            ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
            self._rigido(ob, "head")
            self.ligar(ob, subdiv=0)

    def _hebras(self, nombre, hebras, radio, mat):
        """Pelo como curvas finas; sigue a la cabeza (rígido)."""
        cu = bpy.data.curves.new(nombre, "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth, cu.bevel_resolution, cu.resolution_u = radio, 0, 2
        for pts in hebras:
            sp = cu.splines.new("POLY")
            sp.points.add(len(pts) - 1)
            for k, p in enumerate(pts):
                sp.points[k].co = (*p, 1)
                sp.points[k].radius = 1.0 - 0.75 * k / (len(pts) - 1)
        ob = enlazar(bpy.data.objects.new(nombre, cu))
        cu.materials.append(mat)
        ob.parent = self.arm
        ob.parent_type = "BONE"
        ob.parent_bone = "head"
        b = self.arm.data.bones["head"]
        ob.matrix_parent_inverse = (b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted()
        return ob

    def _pelo(self):
        rnd = random.Random(7)
        cab = self.huesos["head"]["h"]
        ojo = self.huesos["eye.L"]["h"]
        caras = [f for f in self.caras["body"] if all(self.co[i].z > cab.z - 0.03 for i in f)]
        us = sorted({i for f in caras for i in f})
        ix = {v: k for k, v in enumerate(us)}
        bvh = BVHTree.FromPolygons([self.co[i] for i in us], [[ix[i] for i in f] for f in caras])
        techo = max(self.co[i].z for i in us)
        ymed = (min(self.co[i].y for i in us) + max(self.co[i].y for i in us)) / 2
        centro = Vector((0, ymed + 0.005, ojo.z + 0.025))

        def largo(p):
            """Largo del corte en cada punto (0 = sin pelo): línea frontal, patilla, nuca y degradado."""
            fr = (p.y - ymed) / 0.1  # -1 frente, +1 nuca
            if fr < -0.25:
                lim = ojo.z + 0.058 - 0.010 * (abs(p.x) / 0.06) ** 2
            elif fr < 0.12:
                lim = ojo.z + 0.058 - 0.075 * min(1, (fr + 0.25) / 0.17)
            else:
                lim = ojo.z - 0.017 - 0.05 * min(1, (fr - 0.12) / 0.4)
            if abs(p.x) > 0.062 and p.z < ojo.z + 0.02 and -0.12 < fr < 0.42:
                return 0
            if p.z < lim:
                return 0
            h = (p.z - (ojo.z + 0.02)) / (techo - ojo.z - 0.02)
            return 0.004 + 0.018 * max(0, min(1, h * 1.25)) ** 1.3

        # cuero cabelludo oscuro bajo el pelo
        me = self.cuerpo.data
        at = me.attributes.new("pelo", "FLOAT", "POINT")
        for k, v in enumerate(me.vertices):
            if v.co.z > cab.z - 0.03:
                at.data[k].value = min(1, largo(v.co) / 0.010) * 0.92
        nt = self.mat["piel"].node_tree
        an, mx = nt.nodes.new("ShaderNodeAttribute"), nt.nodes.new("ShaderNodeMixRGB")
        an.attribute_name = "pelo"
        ent = nt.nodes["Principled BSDF"].inputs["Base Color"]
        origen = ent.links[0].from_socket
        mx.inputs[2].default_value = srgb(COLORES["pelo"])
        nt.links.new(an.outputs["Fac"], mx.inputs[0])
        nt.links.new(origen, mx.inputs[1])
        nt.links.new(mx.outputs[0], ent)

        hebras = []
        while len(hebras) < 22000:
            d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized()
            p, n, _, _ = bvh.ray_cast(centro + d * 0.3, -d)
            if p is None:
                continue
            L = largo(p)
            if L <= 0:
                continue
            L *= rnd.uniform(0.8, 1.15)
            if n.dot(d) < 0:
                n = -n
            peine = Vector((0.12 * math.copysign(1, p.x) + rnd.gauss(0, 0.12), 0.55 + rnd.gauss(0, 0.12), -0.25))
            peine -= n * peine.dot(n)
            q, pts, dirn = p - n * 0.002, [], (n * 0.75 + peine).normalized()
            for k in range(4):
                pts.append(q.copy())
                dirn = (dirn + peine * 0.35 - n * 0.12).normalized()
                q = q + dirn * L / 3
            hebras.append(pts)
        self._hebras("Pelo", hebras, 0.00055, self.mat["pelo"])

        cejas = []
        for s in (1, -1):
            for _ in range(420):
                t = rnd.random()
                x = s * (ojo.x - 0.017 + 0.040 * t)
                z = ojo.z + 0.0165 + 0.006 * math.sin(math.pi * min(1, t * 0.8 + 0.1)) - 0.004 * t
                z += rnd.uniform(-1, 1) * 0.0028 * (1 - 0.65 * t)
                p, n, _, _ = bvh.ray_cast(Vector((x, -0.6, z)), Vector((0, 1, 0)))
                if p is None:
                    continue
                d = Vector((s * 0.9, 0, 0.45 - 0.7 * t))
                d = (d - n * d.dot(n)).normalized()
                cejas.append([p, p + (d + n * 0.25) * 0.004, p + (d * 2 + n * 0.2) * 0.004])
        self._hebras("Cejas", cejas, 0.0003, self.mat["ceja"])
