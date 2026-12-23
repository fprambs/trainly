"""Atleta realista: avatar "Sports_Male_04" de Microsoft Rocketbox (licencia MIT), preparado para el motor.

Se reconstruye su esqueleto con los nombres que usa motor.py y se agregan huesos de torsión en brazos y
muslos (el original no los trae y la piel del antebrazo se estrujaba al girar la mano).
Unidades: metros. Mira hacia -Y, arriba es +Z y su izquierda es +X.
"""

import math
import subprocess
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from comun import enlazar, srgb

NOMBRES = {
    "Pelvis": "root", "Spine": "spine04", "Spine1": "spine03", "Spine2": "spine02", "Neck": "neck01", "Head": "head",
}  # fmt: skip
LADO = {
    "Clavicle": "clavicle", "UpperArm": "upperarm01", "Forearm": "lowerarm01", "Hand": "wrist",
    "Thigh": "upperleg01", "Calf": "lowerleg01", "Foot": "foot", "Toe0": "toe2-1",
}  # fmt: skip
for d in range(5):
    for k, f in enumerate(("", "1", "2")):
        LADO[f"Finger{d}{f}"] = f"finger{d + 1}-{k + 1}"
# hueso → (hueso de torsión, siguiente articulación)
TORSION = {"upperarm01": ("upperarm02", "lowerarm01"), "lowerarm01": ("lowerarm02", "wrist"),
           "upperleg01": ("upperleg02", "lowerleg01"), "lowerleg01": ("lowerleg02", "foot")}  # fmt: skip


def traducir(n):
    n = n.replace("Bip01 ", "")
    if n in NOMBRES:
        return NOMBRES[n]
    if n[:2] in ("L ", "R ") and n[2:] in LADO:
        return f"{LADO[n[2:]]}.{n[0]}"
    return None  # huesos de la cara: siguen a la cabeza


REPO = "https://raw.githubusercontent.com/microsoft/Microsoft-Rocketbox/0943055db6ec570bcef9f2c8b41c9e5467c808f9/Assets/Avatars/Professions"


def descargar(nombre, textura, cache: Path):
    """Baja el avatar (unos 75 MB) la primera vez y lo deja en la carpeta de caché."""
    base = Path(cache) / nombre
    rutas = [f"Export/{nombre}.fbx"]
    rutas += [f"Textures/{textura}_{p}_{k}.tga" for p in ("body", "head") for k in ("color", "normal", "specular")]
    for r in rutas:
        destino = base / r
        if destino.exists():
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        print("Descargando", r)
        tmp = destino.with_suffix(".parte")
        subprocess.run(["curl", "-fsSL", "-o", str(tmp), f"{REPO}/{nombre}/{r}"], check=True)
        tmp.rename(destino)
    return base


class Avatar:
    def __init__(self, carpeta: Path, textura: str, color_ropa=None):
        self.c, self.tex, self.color_ropa = Path(carpeta), textura, color_ropa
        fbx = next((self.c / "Export").glob("*[0-9].fbx"))
        bpy.ops.import_scene.fbx(filepath=str(fbx))
        viejo = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        malla = next(o for o in bpy.data.objects if o.type == "MESH")
        self._huesos(viejo)
        self._malla(malla, viejo)
        for o in [o for o in bpy.data.objects if o not in (malla, self.arm)]:
            bpy.data.objects.remove(o)
        self.co = [v.co.copy() for v in malla.data.vertices]
        for m in malla.data.materials:
            self._material(m)

    def _huesos(self, viejo):
        mw, H = viejo.matrix_world, {}
        for b in viejo.data.bones:
            n = traducir(b.name)
            if n:
                p = b.parent
                while p and not traducir(p.name):
                    p = p.parent
                H[n] = dict(h=mw @ b.head_local, padre=traducir(p.name) if p else None)
        for s in "LR":
            H[f"upperleg01.{s}"]["padre"] = "root"
            H[f"clavicle.{s}"]["padre"] = "spine02"
            for a, (b, c) in TORSION.items():
                H[f"{b}.{s}"] = dict(h=H[f"{a}.{s}"]["h"].lerp(H[f"{c}.{s}"]["h"], 0.5), padre=f"{a}.{s}")
                H[f"{c}.{s}"]["padre"] = f"{b}.{s}"
        for n, b in H.items():  # la punta de cada hueso es la articulación siguiente
            hijos = [x["h"] for m, x in H.items() if x["padre"] == n]
            if n.startswith("finger") and n[8] == "3":
                p = H[b["padre"]]["h"]
                b["t"] = b["h"] + (b["h"] - p) * 0.85
            elif n.startswith("wrist"):
                b["t"] = H[n.replace("wrist", "finger3-1")]["h"].copy()
            elif n == "head":
                b["t"] = b["h"] + Vector((0, 0, 0.2))
            elif n.startswith("toe"):
                b["t"] = b["h"] + Vector((0, -0.07, 0))
            elif n == "root":
                b["t"] = H["spine04"]["h"].copy()
            elif n == "spine02":
                b["t"] = H["neck01"]["h"].copy()
            else:
                b["t"] = hijos[0].copy()
        self.huesos, self.orden = H, []

        def baja(p):
            for n, b in H.items():
                if b["padre"] == p:
                    self.orden.append(n)
                    baja(n)

        baja(None)
        a = bpy.data.armatures.new("Esqueleto")
        self.arm = enlazar(bpy.data.objects.new("Esqueleto", a))
        bpy.context.view_layer.objects.active = self.arm
        bpy.ops.object.mode_set(mode="EDIT")
        for n in self.orden:
            e = a.edit_bones.new(n)
            e.head, e.tail = H[n]["h"], H[n]["t"]
            if H[n]["padre"]:
                e.parent = a.edit_bones[H[n]["padre"]]
        bpy.ops.object.mode_set(mode="OBJECT")
        self.reposo = {n: a.bones[n].matrix_local.copy() for n in self.orden}

    def _malla(self, ob, viejo):
        me = ob.data
        mw = ob.matrix_world.copy()
        ob.parent = None
        ob.modifiers.clear()
        me.transform(mw)
        ob.matrix_world = Matrix.Identity(4)
        grupos = {g.index: (traducir(g.name) or "head") for g in ob.vertex_groups}
        pesos = []
        for v in me.vertices:
            w = {}
            for g in v.groups:
                n = grupos[g.group]
                base, _, s = n.partition(".")
                if base in TORSION:
                    t2, sig = TORSION[base]
                    a, b = self.huesos[n]["h"], self.huesos[f"{sig}.{s}"]["h"]
                    t = max(0, min(1, (v.co - a).dot(b - a) / (b - a).length_squared))
                    t = max(0, min(1, (t - 0.12) / 0.76))
                    t = t * t * (3 - 2 * t)
                    w[f"{t2}.{s}"] = w.get(f"{t2}.{s}", 0) + g.weight * t
                    w[n] = w.get(n, 0) + g.weight * (1 - t)
                else:
                    w[n] = w.get(n, 0) + g.weight
            pesos.append(w)
        ob.vertex_groups.clear()
        self._quitar_forro(me)
        gr = {n: ob.vertex_groups.new(name=n) for n in self.orden}
        for i, w in enumerate(pesos):
            for n, x in w.items():
                if x > 1e-4:
                    gr[n].add([i], x, "REPLACE")
        self.pesos, self.malla = pesos, ob
        m = ob.modifiers.new("Esqueleto", "ARMATURE")
        m.object = self.arm
        m.use_deform_preserve_volume = True
        c = ob.modifiers.new("Alisar", "CORRECTIVE_SMOOTH")
        c.iterations, c.factor = 5, 0.5
        s = ob.modifiers.new("Subdiv", "SUBSURF")
        s.levels, s.render_levels = 1, 2
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        ob.parent = self.arm

    def _quitar_forro(self, me):
        """Prepara la ropa para sentarse: saca la pierna oculta dentro del short y sube el dobladillo a la cintura."""
        img = bpy.data.images.load(str(self.c / f"Textures/{self.tex}_body_color.tga"))
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(h, w, 4)
        uv, clase = me.uv_layers[0].data, {}
        for f in me.polygons:
            c = f.center
            if not (0.45 < c.z < 1.25 and abs(c.x) < 0.27) or "body" not in me.materials[f.material_index].name:
                continue
            u = sum((uv[i].uv for i in f.loop_indices), Vector((0, 0))) / len(f.loop_indices)
            R, G, B = (float(x) for x in px[int(u.y * h) % h, int(u.x * w) % w, :3])
            clase[f.index] = (
                "negro" if max(R, G, B) < 0.06 else "camiseta" if B > R * 1.5 else "piel" if R > B * 1.25 else "short"
            )
        z = lambda k, fn: fn(me.vertices[i].co.z for f, c in clase.items() if c == k for i in me.polygons[f].vertices)
        ruedo, dobladillo = z("short", min), z("camiseta", min)
        malas = [
            f for f, c in clase.items()
            if (c == "negro" and me.polygons[f].center.z < dobladillo - 0.02)
            or (c == "piel" and ruedo + 0.012 < min(me.vertices[i].co.z for i in me.polygons[f].vertices))
            and me.polygons[f].center.z < 1.0
        ]  # fmt: skip
        self.ropa = dict(ruedo=round(ruedo, 3), dobladillo=round(dobladillo, 3), quitadas=len(malas))
        for v in me.vertices:  # estira el short hacia arriba y acorta la camiseta, más por delante que por detrás
            c = v.co
            if abs(c.x) > 0.26 or not dobladillo - 0.16 < c.z < dobladillo + 0.34:
                continue
            t = (c.z - dobladillo) / (0.34 if c.z > dobladillo else 0.16)
            campana = (1 - t * t) ** 2
            frente = max(0, min(1, (0.10 - c.y) / 0.14))
            c.z += campana * (0.040 + 0.045 * frente)
        de = lambda k: {i for f, c in clase.items() if c == k for i in me.polygons[f].vertices}
        v_short = de("short")
        solo_piel = (de("piel") | de("negro")) - v_short - de("camiseta")
        for i in solo_piel:  # bajo el ruedo la pierna se afina, así la tela siempre queda por fuera
            c = me.vertices[i].co
            if not (0.5 < c.z < dobladillo + 0.1 and abs(c.x) < 0.27):
                continue
            s = "L" if c.x > 0 else "R"
            a, b = self.huesos[f"upperleg01.{s}"]["h"], self.huesos[f"lowerleg01.{s}"]["h"]
            eje = a.lerp(b, (a.z - c.z) / (a.z - b.z))
            k = 0.12 * max(0, min(1, (c.z - ruedo + 0.035) / 0.035)) + 0.38 * max(0, min(1, (c.z - ruedo) / 0.09))
            c.x, c.y = c.x + (eje.x - c.x) * k, c.y + (eje.y - c.y) * k
        for i in v_short:  # la entrepierna sube: sentado, el peso va en los glúteos y no en la costura
            c = me.vertices[i].co
            atras = max(0, min(1, (c.y + 0.085) / 0.04))
            c.z += 0.075 * atras * math.exp(-((c.x / 0.06) ** 2)) * max(0, min(1, (0.93 - c.z) / 0.07))
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i in malas], context="FACES_ONLY")
        bm.to_mesh(me)
        bm.free()

    def _material(self, m):
        parte = "head" if "head" in m.name else "body"
        nt = m.node_tree
        nt.nodes.clear()
        N, L = nt.nodes.new, nt.links.new
        b, o = N("ShaderNodeBsdfPrincipled"), N("ShaderNodeOutputMaterial")
        L(b.outputs[0], o.inputs[0])

        def imagen(k, datos):
            t = N("ShaderNodeTexImage")
            t.image = bpy.data.images.load(str(self.c / f"Textures/{self.tex}_{parte}_{k}.tga"))
            t.interpolation = "Cubic"
            if datos:
                t.image.colorspace_settings.name = "Non-Color"
            return t.outputs[0]

        color = imagen("color", False)
        sep = N("ShaderNodeSeparateColor")
        L(color, sep.inputs[0])

        def mate(op, a, c, clamp=True):
            n = N("ShaderNodeMath")
            n.operation, n.use_clamp = op, clamp
            for i, x in enumerate((a, c)):
                if isinstance(x, (int, float)):
                    n.inputs[i].default_value = x
                else:
                    L(x, n.inputs[i])
            return n.outputs[0]

        # la piel es lo que tiene bastante más rojo que azul; la ropa azul es lo contrario
        piel = mate("MULTIPLY", mate("SUBTRACT", mate("DIVIDE", sep.outputs[0], mate("ADD", sep.outputs[2], 0.01), False), 1.35), 3.0)
        if parte == "body" and self.color_ropa:
            tono = N("ShaderNodeHueSaturation")
            tono.inputs["Hue"].default_value, tono.inputs["Saturation"].default_value, tono.inputs["Value"].default_value = self.color_ropa
            azul = mate("MULTIPLY", mate("SUBTRACT", mate("DIVIDE", sep.outputs[2], mate("ADD", sep.outputs[0], 0.004), False), 1.6), 2.0)
            L(color, tono.inputs["Color"])
            mx = N("ShaderNodeMixRGB")
            L(azul, mx.inputs[0])
            L(color, mx.inputs[1])
            L(tono.outputs[0], mx.inputs[2])
            color = mx.outputs[0]
        L(color, b.inputs["Base Color"])
        L(mate("MULTIPLY", piel, 0.14), b.inputs["Subsurface Weight"])
        b.inputs["Subsurface Radius"].default_value = (0.011, 0.0045, 0.0025)
        b.inputs["Subsurface Scale"].default_value = 1.0
        esp = imagen("specular", True)
        # tela mate, piel satinada con brillo donde el mapa lo indica
        rug = mate("SUBTRACT", mate("SUBTRACT", 0.80, mate("MULTIPLY", piel, 0.24)), mate("MULTIPLY", esp, 0.45))
        L(rug, b.inputs["Roughness"])
        n = N("ShaderNodeNormalMap")
        L(imagen("normal", True), n.inputs[1])
        # poros y trama: relieve finísimo encima del mapa de normales
        co, ru, bp = N("ShaderNodeTexCoord"), N("ShaderNodeTexNoise"), N("ShaderNodeBump")
        ru.inputs["Scale"].default_value, ru.inputs["Detail"].default_value = 900, 3
        bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = 0.10, 0.001
        L(co.outputs["UV"], ru.inputs["Vector"])
        L(ru.outputs[0], bp.inputs["Height"])
        L(n.outputs[0], bp.inputs["Normal"])
        L(bp.outputs[0], b.inputs["Normal"])
