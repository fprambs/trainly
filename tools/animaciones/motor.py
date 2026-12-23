"""Motor de animación: poses por cinemática inversa exacta, estudio de grabación y exportación."""

import math
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

from comun import enlazar, material, srgb

X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))


def suave(a, b, t):
    """Transición de 0 a 1 entre a y b, sin tirones al empezar ni al terminar."""
    t = max(0.0, min(1.0, (t - a) / (b - a)))
    return t * t * t * (t * (6 * t - 15) + 10)


def mezcla(a, b, t):
    return a + (b - a) * t


def marco(eje, bisagra):
    """Base ortonormal con `eje` a lo largo del hueso y `bisagra` como eje de la articulación."""
    e = eje.normalized()
    b = (bisagra - e * bisagra.dot(e)).normalized()
    return Matrix((e, b, e.cross(b))).transposed()


class Pose:
    """Pose de un cuadro. Guarda, por hueso, el giro respecto del reposo; los demás huesos siguen al padre."""

    def __init__(self, pj):
        self.pj, self.D, self.P = pj, {}, {}
        self.raiz = Vector()

    def giro(self, h):
        while h is not None:
            if h in self.D:
                return self.D[h]
            h = self.pj.huesos[h]["padre"]
        return Matrix.Identity(3)

    def pos(self, h):
        """Posición de la cabeza del hueso h."""
        b = self.pj.huesos[h]
        if b["padre"] is None:
            return b["h"] + self.raiz
        p = b["padre"]
        return self.pos(p) + self.giro(p) @ (b["h"] - self.pj.huesos[p]["h"])

    def punto(self, h, rest):
        """Dónde queda un punto del reposo que va pegado al hueso h."""
        return self.pos(h) + self.giro(h) @ (rest - self.pj.huesos[h]["h"])

    def rotar(self, h, eje, grados):
        """Suma un giro (ejes del mundo) sobre lo que hereda del padre."""
        self.D[h] = Matrix.Rotation(math.radians(grados), 3, eje) @ self.giro(h)

    def _miembro(self, h1, h1b, h2, h2b, fin, destino, polo, bis_reposo):
        """Dos huesos (muslo-pierna o brazo-antebrazo) hasta `destino`, doblando hacia `polo`."""
        H = self.pj.huesos
        r0, r1, r2 = H[h1]["h"], H[h2]["h"], H[fin]["h"]
        l1, l2 = (r1 - r0).length, (r2 - r1).length
        a = self.pos(h1)
        v = destino - a
        d = min(v.length, (l1 + l2) * 0.9995)
        self.falta = v.length - d
        v = v.normalized()
        pl = (polo - v * polo.dot(v)).normalized()
        ca = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
        ca = max(-1.0, min(1.0, ca))
        cod = a + v * l1 * ca + pl * l1 * math.sqrt(1 - ca * ca)
        fn = a + v * d
        bis = v.cross(pl)
        D1 = marco(cod - a, bis) @ marco(r1 - r0, bis_reposo).transposed()
        D2 = marco(fn - cod, bis) @ marco(r2 - r1, bis_reposo).transposed()
        self.D[h1b] = D1
        # el primer tramo reparte la torsión para que el hombro/cadera no se retuerza
        base = self.giro(H[h1]["padre"])
        eje = (cod - a).normalized()
        q = (base @ (r1 - r0)).rotation_difference(eje).to_matrix() @ base
        self.D[h1] = q.to_quaternion().slerp(D1.to_quaternion(), 0.55).to_matrix()
        self.D[h2] = D2
        self.D[h2b] = D2
        self.angulo = math.degrees((a - cod).angle(fn - cod))
        return cod, fn, D2

    def pierna(self, lado, tobillo, polo):
        """Lleva el tobillo a su sitio; la rodilla apunta hacia `polo`."""
        return self._miembro(
            f"upperleg01.{lado}", f"upperleg02.{lado}", f"lowerleg01.{lado}", f"lowerleg02.{lado}",
            f"foot.{lado}", tobillo, polo, -X,
        )  # fmt: skip

    def pie(self, lado, punta, arriba):
        """Orienta el pie: hacia dónde va la punta y hacia dónde mira el empeine."""
        H = self.pj.huesos
        r = H[f"toe2-1.{lado}"]["h"] - H[f"foot.{lado}"]["h"]
        r = Vector((r.x, r.y, 0))
        self.D[f"foot.{lado}"] = marco(punta, arriba) @ marco(r, Z).transposed()

    def brazo(self, lado, muneca, polo, mano_dir, dorso):
        """Lleva la muñeca a su sitio y orienta la mano (dirección de los dedos y del dorso)."""
        H = self.pj.huesos
        s = 1 if lado == "L" else -1
        r0, r1, r2 = (H[f"{h}.{lado}"]["h"] for h in ("upperarm01", "lowerarm01", "wrist"))
        bis = (r1 - r0).cross(r2 - r1).normalized()  # flexión natural del codo en reposo
        bis = -bis
        cod, fn, D2 = self._miembro(
            f"upperarm01.{lado}", f"upperarm02.{lado}", f"lowerarm01.{lado}", f"lowerarm02.{lado}",
            f"wrist.{lado}", muneca, polo, bis,
        )  # fmt: skip
        dr, nr = self.mano_reposo(lado)
        Dm = marco(mano_dir, dorso) @ marco(dr, nr).transposed()
        self.D[f"wrist.{lado}"] = Dm
        # la pronación se reparte a lo largo del antebrazo
        eje = (fn - cod).normalized()
        q = Dm @ D2.transposed()
        qq = q.to_quaternion()
        tw = Quaternion((qq.w, *(eje * Vector((qq.x, qq.y, qq.z)).dot(eje)))).normalized()
        if tw.w < 0:
            tw = -tw
        self.torsion = math.degrees(tw.angle) * math.copysign(1, Vector(tw.axis).dot(eje)) * s
        idq = Quaternion()
        self.D[f"lowerarm01.{lado}"] = idq.slerp(tw, 0.3).to_matrix() @ D2
        self.D[f"lowerarm02.{lado}"] = idq.slerp(tw, 0.75).to_matrix() @ D2
        return cod

    def mano_reposo(self, lado):
        """Dirección de los dedos y normal del dorso en la pose de reposo."""
        H = self.pj.huesos
        m, i, k = H[f"wrist.{lado}"]["h"], H[f"finger2-1.{lado}"]["h"], H[f"finger5-1.{lado}"]["h"]
        med = H[f"finger3-1.{lado}"]["h"]
        n = (i - m).cross(k - m).normalized() * (1 if lado == "L" else -1)
        if n.z < 0:  # en reposo las palmas miran hacia abajo
            n = -n
        return (med - m).normalized(), n

    def agarre(self, lado, flex=(58, 74, 48), pulgar=((0.62, 0.62, 0.35), (0.93, 0.32, -0.1), (0.86, -0.42, -0.12))):
        """Cierra los dedos alrededor de una barra."""
        H = self.pj.huesos
        dr, nr = self.mano_reposo(lado)
        for d in "2345":
            ac = Matrix.Identity(3)
            for k, g in zip("123", flex):
                h = f"finger{d}-{k}.{lado}"
                e = H[h]["t"] - H[h]["h"]
                ac = ac @ Matrix.Rotation(math.radians(g), 3, nr.cross(e).normalized())
                self.D[h] = self.giro(f"wrist.{lado}") @ ac
        # el pulgar pasa por debajo de la barra y cierra hacia los dedos
        lat = H[f"finger2-1.{lado}"]["h"] - H[f"finger5-1.{lado}"]["h"]
        lat = (lat - dr * lat.dot(dr)).normalized()
        Dm = self.giro(f"wrist.{lado}")
        for k, (a, b, c) in zip("123", pulgar):
            h = f"finger1-{k}.{lado}"
            e = H[h]["t"] - H[h]["h"]
            self.D[h] = Dm @ marco(dr * a - nr * b + lat * c, lat) @ marco(e, lat).transposed()

    def fijar(self, cuadro):
        """Escribe la pose en el esqueleto como fotograma clave."""
        pj, mundo = self.pj, {}
        for h in pj.orden:
            D = self.giro(h)
            R = pj.reposo[h]
            m = Matrix.Translation(self.pos(h)) @ D.to_4x4() @ R.to_3x3().to_4x4()
            mundo[h] = m
            p = pj.huesos[h]["padre"]
            base = mundo[p] @ pj.reposo[p].inverted() @ R if p else R
            pb = pj.arm.pose.bones[h]
            pb.rotation_mode = "QUATERNION"
            loc, q, _ = (base.inverted() @ m).decompose()
            ant = getattr(pj, "_q", {}).get(h)
            if ant is not None and ant.dot(q) < 0:
                q = -q
            pj.__dict__.setdefault("_q", {})[h] = q
            pb.location, pb.rotation_quaternion = loc, q
            pb.keyframe_insert("rotation_quaternion", frame=cuadro)
            if p is None:
                pb.keyframe_insert("location", frame=cuadro)


class Rangos:
    """Control de técnica: compara cada medida con su rango y corta la producción si alguna falla."""

    def __init__(self):
        self.fallas = []

    def __call__(self, que, v, a, b):
        ok = a <= v <= b
        print(f"  {'ok ' if ok else 'MAL'} {que}: {v} (esperado {a} a {b})")
        if not ok:
            self.fallas.append(que)

    def cerrar(self):
        if self.fallas:
            raise SystemExit("Técnica fuera de rango: " + ", ".join(self.fallas))


# ---------- piezas para máquinas ----------
def pieza(ob, mat, bisel=0.0, padre=None, nombre=None):
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    if bisel:
        b = ob.modifiers.new("Bisel", "BEVEL")
        b.width, b.segments, b.limit_method = bisel, 3, "ANGLE"
    ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
    if bisel:
        ob.modifiers.new("Normales", "WEIGHTED_NORMAL")
    if padre:
        ob.parent = padre
    if nombre:
        ob.name = nombre
    return ob


def caja(tam, pos, mat, bisel=0.004, rot=0, padre=None):
    """Caja centrada en pos; rot = inclinación en grados sobre el eje X."""
    bpy.ops.mesh.primitive_cube_add(size=1)
    ob = bpy.context.object
    ob.data.transform(Matrix.Diagonal((*tam, 1)))
    ob.location, ob.rotation_euler = pos, (math.radians(rot), 0, 0)
    return pieza(ob, mat, bisel, padre)


def cilindro(a, b, r, mat, bisel=0.0, padre=None, lados=40):
    a, b = Vector(a), Vector(b)
    bpy.ops.mesh.primitive_cylinder_add(vertices=lados, radius=r, depth=(b - a).length)
    ob = bpy.context.object
    ob.location = (a + b) / 2
    ob.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler()
    return pieza(ob, mat, bisel, padre)


def tubo(pts, r, mat, padre=None, cerrado=False):
    cu = bpy.data.curves.new("Tubo", "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", r, 5
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    sp.use_cyclic_u = cerrado
    cu.use_fill_caps = True
    ob = enlazar(bpy.data.objects.new("Tubo", cu))
    cu.materials.append(mat)
    ob.parent = padre
    return ob


def torno(perfil, mat, pos, lados=96, padre=None):
    """Pieza de revolución alrededor del eje X. perfil = [(x, radio), ...]"""
    v, f, n = [], [], len(perfil)
    for i in range(lados):
        a = 2 * math.pi * i / lados
        v += [(x, r * math.cos(a), r * math.sin(a)) for x, r in perfil]
    for i in range(lados):
        j = (i + 1) % lados
        f += [(i * n + k, j * n + k, j * n + k + 1, i * n + k + 1) for k in range(n - 1)]
    me = bpy.data.meshes.new("Torno")
    me.from_pydata(v, [], f)
    ob = enlazar(bpy.data.objects.new("Torno", me))
    ob.location = pos
    pieza(ob, mat, 0, padre)
    e = ob.modifiers.new("Aristas", "EDGE_SPLIT")
    e.split_angle = math.radians(35)
    return ob


def rotulo(texto, tam, pos, mat, rot, padre=None, fuente=None):
    """Texto en relieve finito, como un vinilo pegado. rot en grados (x, y, z)."""
    cu = bpy.data.curves.new("Rotulo", "FONT")
    cu.body, cu.size, cu.extrude, cu.align_x, cu.align_y = texto, tam, 0.0004, "CENTER", "CENTER"
    if fuente:
        cu.font = bpy.data.fonts.load(fuente, check_existing=True)
    ob = enlazar(bpy.data.objects.new("Rotulo", cu))
    cu.materials.append(mat)
    ob.location, ob.rotation_euler, ob.parent = pos, [math.radians(a) for a in rot], padre
    return ob


# ---------- estudio ----------
def _nodo(nt, tipo, **ent):
    n = nt.nodes.new(tipo)
    for k, v in ent.items():
        n.inputs[k].default_value = v
    return n


def _caucho():
    """Piso de gimnasio: caucho oscuro con motas y juntas entre planchas de 1 m."""
    m = material("Caucho", "#2B2D33", rough=0.78)
    nt, b = m.node_tree, m.node_tree.nodes["Principled BSDF"]
    L = nt.links.new
    co = nt.nodes.new("ShaderNodeTexCoord")
    vo = _nodo(nt, "ShaderNodeTexVoronoi", Scale=230.0)
    ram = nt.nodes.new("ShaderNodeValToRGB")
    ram.color_ramp.interpolation = "CONSTANT"
    e = ram.color_ramp.elements
    e[0].position, e[0].color = 0, srgb("#34363D")
    e[1].position, e[1].color = 0.93, srgb("#5A5E6A")
    x = e.new(0.975)
    x.color = srgb("#5C58A0")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    L(co.outputs["Object"], vo.inputs["Vector"])
    L(vo.outputs["Color"], sep.inputs[0])
    L(sep.outputs[0], ram.inputs[0])
    lad = _nodo(nt, "ShaderNodeTexBrick", Scale=1.0, **{"Mortar Size": 0.0025, "Brick Width": 1.0, "Row Height": 1.0})
    lad.offset = 0
    lad.inputs["Color1"].default_value = lad.inputs["Color2"].default_value = (1, 1, 1, 1)
    lad.inputs["Mortar"].default_value = (0.25, 0.25, 0.25, 1)
    L(co.outputs["Object"], lad.inputs["Vector"])
    mx = _nodo(nt, "ShaderNodeMixRGB", Fac=1.0)
    mx.blend_type = "MULTIPLY"
    L(ram.outputs[0], mx.inputs[1])
    L(lad.outputs[0], mx.inputs[2])
    L(mx.outputs[0], b.inputs["Base Color"])
    ru = _nodo(nt, "ShaderNodeTexNoise", Scale=260.0, Detail=4.0)
    bp = _nodo(nt, "ShaderNodeBump", Strength=0.35, Distance=0.002)
    L(co.outputs["Object"], ru.inputs["Vector"])
    L(ru.outputs[0], bp.inputs["Height"])
    L(bp.outputs[0], b.inputs["Normal"])
    return m


def _muro():
    m = material("Muro", "#C9CCD6", rough=0.9)
    nt, b = m.node_tree, m.node_tree.nodes["Principled BSDF"]
    co = nt.nodes.new("ShaderNodeTexCoord")
    ru = _nodo(nt, "ShaderNodeTexNoise", Scale=1.3, Detail=8.0, Roughness=0.62)
    ram = nt.nodes.new("ShaderNodeValToRGB")
    e = ram.color_ramp.elements
    e[0].position, e[0].color = 0.32, srgb("#B4B8C4")
    e[1].position, e[1].color = 0.70, srgb("#D3D6DF")
    nt.links.new(co.outputs["Object"], ru.inputs["Vector"])
    nt.links.new(ru.outputs[0], ram.inputs[0])
    nt.links.new(ram.outputs[0], b.inputs["Base Color"])
    return m


def gimnasio(centro):
    """Sala de gimnasio: piso de caucho, muro de concreto claro, reflejos de un interior real y luces suaves."""
    sc = bpy.context.scene
    w = bpy.data.worlds.new("Sala")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    hdr = nt.nodes.new("ShaderNodeTexEnvironment")
    ruta = Path(bpy.utils.resource_path("LOCAL")) / "datafiles/studiolights/world/interior.exr"
    if not ruta.exists():
        ruta = next(Path(bpy.__file__).parent.parent.glob("bpy/*/datafiles/studiolights/world/interior.exr"))
    hdr.image = bpy.data.images.load(str(ruta))
    nt.links.new(hdr.outputs[0], nt.nodes["Background"].inputs[0])
    nt.nodes["Background"].inputs[1].default_value = 0.55

    bpy.ops.mesh.primitive_plane_add(size=16)
    pieza(bpy.context.object, _caucho(), nombre="Piso")
    bpy.ops.mesh.primitive_plane_add(size=16, location=(2.3, 0, 0), rotation=(0, math.radians(-90), 0))
    pieza(bpy.context.object, _muro(), nombre="Muro")
    caja((0.03, 16, 0.12), (2.285, 0, 0.06), material("Zocalo", "#2A2C34", rough=0.6), 0.004)

    c = Vector(centro)
    for n, p, e, t, col in (
        ("Principal", (-2.3, -1.9, 2.9), 135, 1.5, (1, 0.96, 0.91)),
        ("Relleno", (-3.2, 2.4, 1.7), 38, 2.4, (0.90, 0.94, 1)),
        ("Contraluz", (1.7, 1.5, 2.6), 95, 1.0, (0.95, 0.97, 1)),
        ("Muro", (1.2, -0.4, 3.2), 55, 2.4, (1, 1, 1)),
    ):
        l = bpy.data.lights.new(n, "AREA")
        l.energy, l.size, l.color = e, t, col
        o = enlazar(bpy.data.objects.new(n, l))
        o.location = c + Vector(p)
        o.rotation_euler = (c + Vector((0, 0, 0.1)) - o.location).to_track_quat("-Z", "Y").to_euler()


def estudio(centro):
    """Fondo liso para la figura anatómica: solo se guarda la sombra, y el color de fondo se pone al exportar."""
    sc = bpy.context.scene
    w = bpy.data.worlds.new("Estudio")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.30
    bpy.ops.mesh.primitive_plane_add(size=14)
    bpy.context.object.is_shadow_catcher = True
    sc.render.film_transparent = True
    c = Vector(centro)
    for n, p, e, t in (
        ("Principal", (-2.6, -2.3, 2.6), 100, 1.0),
        ("Relleno", (2.6, -2.6, 1.4), 13, 2.2),
        ("Contraluz", (2.0, 2.4, 2.4), 85, 1.2),
        ("Contraluz 2", (-2.4, 2.2, 1.8), 45, 1.2),
    ):
        l = bpy.data.lights.new(n, "AREA")
        l.energy, l.size = e, t
        o = enlazar(bpy.data.objects.new(n, l))
        o.location = c + Vector(p)
        o.rotation_euler = (c - o.location).to_track_quat("-Z", "Y").to_euler()


def camara(centro, giro, altura, ancho, dist=6.0, f=5.6):
    """giro: 0 = perfil exacto; positivo = se asoma por delante. ancho = metros visibles."""
    cam = enlazar(bpy.data.objects.new("Camara", bpy.data.cameras.new("Camara")))
    c = Vector(centro)
    g = math.radians(giro)
    cam.location = c + Vector((-math.cos(g) * dist, -math.sin(g) * dist, altura))
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 36 * dist / ancho
    if f:  # el muro queda apenas desenfocado, como en una foto
        cam.data.dof.use_dof = True
        cam.data.dof.focus_distance = (c - cam.location).length
        cam.data.dof.aperture_fstop = f
    bpy.context.scene.camera = cam
    return cam


def ajustes(ancho, alto, muestras, fps):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = muestras
    sc.cycles.use_denoising = True
    sc.cycles.denoising_quality = "BALANCED"
    sc.cycles.adaptive_threshold = 0.05
    sc.cycles.max_bounces = 4
    sc.cycles.sample_clamp_indirect = 3
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = ancho, alto
    sc.render.fps = fps
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = 0.35
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"


def ajustes_estudio():
    """Colores limpios y fondo transparente, para la figura anatómica."""
    sc = bpy.context.scene
    sc.view_settings.view_transform = "Khronos PBR Neutral"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0
    sc.render.image_settings.color_mode = "RGBA"
