"""Remo ergómetro.

Técnica: el tirón empuja con piernas → abre la cadera → termina con los brazos; la recuperación es al revés.
 - Ataque:  tibias verticales, brazos rectos, tronco inclinado ~28° adelante, espalda neutra.
 - Final:   piernas extendidas sin bloquear, tronco ~16° atrás, mango bajo el pecho, muñecas rectas.
 - El mango viaja en línea recta y pasa las rodillas antes de que vuelvan a doblarse.
"""

import math

from mathutils import Matrix, Vector

import bpy
from comun import enlazar, material
from motor import X, Z, Pose, caja, cilindro, mezcla, pieza, rotulo, suave, torno, tubo

NOMBRE = "remo_ergometro"
FUENTE = None  # tipografía de los rótulos (la define producir.py)
FPS = 30
CUADROS = 78  # 2,6 s por palada ≈ 23 paladas/min
TIRON = 0.38  # el tirón ocupa ~1/3 del ciclo; la recuperación, el resto
CAMARA = dict(centro=(0, -0.045, 0.60), giro=20, altura=0.85, ancho=2.80)
PORTADA = 0.17  # momento del ciclo que se usa como imagen fija
GUIA = (0.0, 0.17, 0.30, 0.395, 0.55, 0.75)  # fases para la lámina de control

ADELANTE, ATRAS = 28, -16
ASIENTO_Z = 0.37  # alto de la superficie del asiento
TALON = Vector((0, -0.05, 0.160))  # apoyo del talón
PLACA = 42  # inclinación del apoyapiés
SALIDA = Vector((0, -0.76, 0.60))  # por donde sale la cadena
MANGO_FINAL_Z = 0.72


def fase(t):
    """t en [0,1) → (piernas extendidas, tronco abierto, brazos flexionados), cada uno de 0 a 1."""
    if t < TIRON:
        u = t / TIRON
        return suave(-0.05, 0.72, u), suave(0.30, 0.90, u), suave(0.56, 1.0, u)
    u = (t - TIRON) / (1 - TIRON)
    return 1 - suave(0.30, 1.0, u), 1 - suave(0.14, 0.58, u), 1 - suave(0.02, 0.32, u)


def maquina():
    m = {
        "alu": material("Aluminio", "#C4C8D2", rough=0.34, metal=1.0, bump=(500, 0.05)),
        "osc": material("Carcasa", "#1B1D24", rough=0.46, coat=0.12, bump=(700, 0.18)),
        "neg": material("Goma", "#121318", rough=0.68, bump=(400, 0.25)),
        "gris": material("Gris", "#4A4F5E", rough=0.45),
        "ac": material("Acento", "#5B4FE6", rough=0.4, coat=0.3),
        "cro": material("Acero", "#D5D8E0", rough=0.2, metal=1),
        "pan": material("Pantalla", "#A9BBA8", rough=0.18, coat=0.6),
        "lcd": material("Digitos", "#1C231D", rough=0.4),
        "bla": material("Vinilo", "#E9EAF1", rough=0.4),
    }
    # riel
    caja((0.055, 1.58, 0.085), (0, 0.52, 0.245), m["alu"], 0.008)
    caja((0.075, 1.50, 0.012), (0, 0.55, 0.293), m["cro"], 0.003)
    caja((0.064, 0.05, 0.10), (0, 1.315, 0.245), m["osc"], 0.012)
    for x in (-0.0285, 0.0285):  # ranura del perfil y marcas de fábrica
        caja((0.002, 1.50, 0.010), (x, 0.55, 0.238), m["gris"], 0)
    rotulo("TRAINLY", 0.052, (-0.0296, 0.98, 0.262), m["osc"], (90, 0, -90), fuente=FUENTE)
    # pata trasera
    cilindro((0, 1.22, 0.23), (0, 1.27, 0.03), 0.024, m["osc"])
    cilindro((-0.22, 1.27, 0.03), (0.22, 1.27, 0.03), 0.024, m["osc"], 0.006)
    # cuerpo delantero
    caja((0.078, 0.80, 0.10), (0, -0.58, 0.318), m["osc"], 0.014, rot=-12)
    for y, z in ((-0.36, 0.268), (-0.82, 0.366)):  # tornillos
        for s in (-1, 1):
            cilindro((s * 0.036, y, z), (s * 0.044, y, z), 0.011, m["cro"], 0.002, lados=6)
    rotulo("TRAINLY", 0.060, (-0.0398, -0.60, 0.322), m["bla"], (90, -12, -90), fuente=FUENTE)
    # volante: jaula ventilada
    vol = Vector((0, -1.07, 0.44))
    R = 0.265
    torno([(-0.085, 0.0), (-0.088, 0.075), (-0.085, 0.085)], m["osc"], vol)
    torno([(0.085, 0.085), (0.088, 0.075), (0.085, 0.0)], m["osc"], vol)
    torno(
        [(-0.066, R - 0.022), (-0.078, R - 0.012), (-0.070, R), (0.070, R), (0.078, R - 0.012), (0.066, R - 0.022)],
        m["osc"], vol,
    )  # fmt: skip
    for s in (-1, 1):
        for k in range(40):
            a = 2 * math.pi * k / 40
            d0, d1 = (Vector((0, math.cos(a + g), math.sin(a + g))) for g in (0, 0.22))
            p = vol + X * s * 0.084
            q = vol + X * s * 0.074
            cilindro(p + d0 * 0.078, q + d1 * (R - 0.016), 0.0032, m["osc"], lados=8)
        for r in (0.13, 0.19):
            pts = [vol + X * s * 0.082 + Vector((0, math.cos(a), math.sin(a))) * r for a in
                   [2 * math.pi * k / 16 for k in range(16)]]  # fmt: skip
            tubo(pts, 0.003, m["osc"], cerrado=True)
        torno([(0, 0), (0.004, 0.055), (0, 0.06)] if s > 0 else [(0, 0.06), (-0.004, 0.055), (0, 0)],
              m["ac"], vol + X * s * 0.0885)  # fmt: skip
        for k in range(6):
            a = 2 * math.pi * k / 6
            p = vol + Vector((0, math.cos(a), math.sin(a))) * (R - 0.011)
            cilindro(p + X * s * 0.074, p + X * s * 0.081, 0.006, m["cro"], 0.001, lados=6)
    eje = enlazar(bpy.data.objects.new("Volante", None))
    eje.location = vol
    for k in range(12):
        a = 2 * math.pi * k / 12
        c = Vector((0, math.cos(a), math.sin(a))) * 0.165
        caja((0.10, 0.13, 0.004), c, m["alu"], 0, rot=math.degrees(a), padre=eje)
    torno([(-0.052, 0), (-0.052, 0.235), (-0.046, 0.235), (-0.046, 0)], m["gris"], (0, 0, 0), padre=eje)
    # patas delanteras
    for s in (-1, 1):
        cilindro((s * 0.05, -0.94, 0.27), (s * 0.27, -1.12, 0.03), 0.018, m["osc"])
        cilindro((s * 0.27, -1.08, 0.028), (s * 0.27, -1.17, 0.028), 0.027, m["neg"], 0.006)
    cilindro((-0.27, -1.12, 0.03), (0.27, -1.12, 0.03), 0.014, m["osc"])
    # salida de la cadena
    caja((0.06, 0.20, 0.085), SALIDA + Vector((0, -0.10, -0.01)), m["osc"], 0.016, rot=-8)
    caja((0.05, 0.12, 0.26), (0, -0.84, 0.46), m["osc"], 0.014, rot=0)
    # monitor
    tubo([(0, -0.88, 0.62), (0, -0.84, 0.80), (0, -0.74, 0.98)], 0.013, m["osc"])
    caja((0.17, 0.035, 0.145), (0, -0.725, 1.04), m["osc"], 0.012, rot=18)
    caja((0.135, 0.004, 0.085), (0, -0.7062, 1.0462), m["pan"], 0.002, rot=18)
    g = math.radians(18)
    ar, fr = Vector((0, -math.sin(g), math.cos(g))), Vector((0, math.cos(g), math.sin(g)))
    pc = Vector((0, -0.7062, 1.0462)) + fr * 0.0026
    for t, h, x, z in (("2:04", 0.036, 0, 0.018), ("23 s/m", 0.017, -0.034, -0.022), ("1250 m", 0.017, 0.034, -0.022)):
        rotulo(t, h, pc - X * x + ar * z, m["lcd"], (90 + 18, 0, 180), fuente=FUENTE)
    for x in (-0.05, 0, 0.05):
        caja((0.028, 0.006, 0.012), Vector((x, 0, 0)) + pc - ar * 0.056, m["gris"], 0.003, rot=18)
    # apoyapiés
    g = math.radians(PLACA)
    dirp, nor = Vector((0, -math.cos(g), math.sin(g))), Vector((0, math.sin(g), math.cos(g)))
    for s in (-1, 1):
        c = TALON + X * s * 0.105 + dirp * 0.135 - nor * 0.017
        caja((0.118, 0.335, 0.020), c, m["gris"], 0.008, rot=-PLACA)
        caja((0.118, 0.020, 0.05), TALON + X * s * 0.105 - dirp * 0.028 + nor * 0.012, m["gris"], 0.007, rot=-PLACA)
    caja((0.30, 0.05, 0.04), TALON + dirp * 0.13 - nor * 0.045, m["osc"], 0.008, rot=-PLACA)
    # asiento
    asi = enlazar(bpy.data.objects.new("Asiento", None))
    _asiento(m["neg"], asi)
    caja((0.10, 0.17, 0.05), (0, 0, ASIENTO_Z - 0.052), m["gris"], 0.008, padre=asi)
    for y in (-0.06, 0.06):
        cilindro((-0.058, y, 0.305), (0.058, y, 0.305), 0.016, m["neg"], 0.003, padre=asi)
    # mango
    man = enlazar(bpy.data.objects.new("Mango", None))
    cilindro((-0.25, 0, 0), (0.25, 0, 0), 0.0135, m["neg"], 0.004, padre=man)
    caja((0.05, 0.05, 0.034), (0, -0.018, 0), m["ac"], 0.01, padre=man)
    cad = cilindro((0, 0, -0.5), (0, 0, 0.5), 0.0042, m["cro"], lados=10)
    cad.name = "Cadena"
    return dict(volante=eje, asiento=asi, mango=man, cadena=cad, m=m, dirp=dirp, nor=nor)


def _asiento(mat, padre):
    """Asiento contorneado: bordes redondos, dos huecos para los isquiones y muesca atrás."""
    nx, ny, v, f = 36, 28, [], []
    for capa in (1, 0):
        for j in range(ny + 1):
            for i in range(nx + 1):
                u, w = 2 * i / nx - 1, 2 * j / ny - 1
                # cuadrado → superelipse, para esquinas bien redondeadas
                k = (abs(u) ** 5 + abs(w) ** 5) ** 0.2
                k = max(abs(u), abs(w)) / k if k else 1
                x, y = u * k * 0.155, w * k * 0.122
                borde = max(abs(u), abs(w))
                z = ASIENTO_Z - 0.030
                if capa:
                    hueco = sum(math.exp(-(((x - s * 0.055) / 0.042) ** 2 + ((y - 0.015) / 0.055) ** 2)) for s in (-1, 1))
                    z = ASIENTO_Z + 0.004 - 0.012 * hueco - 0.020 * borde**8
                v.append((x, y, z))
    n = (nx + 1) * (ny + 1)
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            f.append((a, a + 1, a + nx + 2, a + nx + 1))
            f.append((n + a, n + a + nx + 1, n + a + nx + 2, n + a + 1))
    aro = [i for i in range(nx)] + [j * (nx + 1) + nx for j in range(ny)]
    aro += [ny * (nx + 1) + i for i in range(nx, 0, -1)] + [j * (nx + 1) for j in range(ny, 0, -1)]
    for a, b in zip(aro, aro[1:] + aro[:1]):
        f.append((a, n + a, n + b, b))
    me = bpy.data.meshes.new("Asiento")
    me.from_pydata(v, [], f)
    ob = enlazar(bpy.data.objects.new("AsientoGoma", me))
    pieza(ob, mat, 0, padre)
    ob.modifiers.new("Subdiv", "SUBSURF").render_levels = 1


def correas(mq, pose_pies):
    """Correa sobre el empeine de cada zapatilla."""
    for s, c in pose_pies:
        d, n = mq["dirp"], mq["nor"]
        pts = [c + X * 0.056 + n * -0.02, c + X * 0.055 + n * 0.035, c + X * 0.03 + n * 0.076, c + n * 0.084,
               c - X * 0.03 + n * 0.076, c - X * 0.055 + n * 0.035, c - X * 0.056 + n * -0.02]  # fmt: skip
        for k in (-0.009, -0.003, 0.003, 0.009):
            tubo([p + d * k for p in pts], 0.0042, mq["m"]["neg"])


def animar(pj, mq, solo=None):
    """Anima todo el ciclo y devuelve medidas para revisar la técnica."""
    H = pj.huesos
    med = []
    dirp, nor = mq["dirp"], mq["nor"]
    tob_r = {l: H[f"foot.{l}"]["h"] for l in "LR"}
    bola_r = {l: Vector((H[f"toe2-1.{l}"]["h"].x, H[f"toe2-1.{l}"]["h"].y, 0)) for l in "LR"}
    talon_y = tob_r["L"].y + 0.055
    cad_r = (H["upperleg01.L"]["h"] + H["upperleg01.R"]["h"]) / 2
    ALTO_CADERA = ASIENTO_Z + 0.098
    LM = (H["lowerleg01.L"]["h"] - H["upperleg01.L"]["h"]).length
    LP = (H["foot.L"]["h"] - H["lowerleg01.L"]["h"]).length

    def pies(ps, alza):
        out = {}
        g = math.radians(alza)
        d = dirp * math.cos(g) - nor * math.sin(g)
        n = nor * math.cos(g) + dirp * math.sin(g)
        for l, s in (("L", 1), ("R", -1)):
            largo = talon_y - bola_r[l].y
            bola = TALON + X * s * 0.105 + dirp * largo
            ps.pie(l, d + X * s * 0.05, n)
            D = ps.D[f"foot.{l}"]
            out[l] = bola + D @ (tob_r[l] - bola_r[l])
        return out

    centro_correa = [(s, TALON + X * s * 0.108 + dirp * 0.165) for s in (1, -1)]
    correas(mq, centro_correa)

    aspas = 12
    for f in range(CUADROS):
        t = f / CUADROS
        if solo is not None:
            t = solo[f] if f < len(solo) else 0
        L, B, A = fase(t)
        ps = Pose(pj)
        tob = pies(ps, 13 * (1 - L) ** 2)
        # cadera: del ataque (tibia vertical) a la pierna casi extendida
        ta = tob["L"]
        # al inclinarse, el glúteo se aplasta contra el asiento: la cadera baja un poco
        alto = ALTO_CADERA - mezcla(0.055, 0.008, B)
        dz = ta.z - alto
        rod = Vector((0, ta.y + 0.02, ta.z + LP))
        y0 = rod.y + math.sqrt(LM**2 - (rod.z - alto) ** 2)
        y1 = ta.y + math.sqrt(((LM + LP) * 0.985) ** 2 - dz**2)
        cad = Vector((0, mezcla(y0, y1, L), alto))
        ang = mezcla(ADELANTE, ATRAS, B)
        # tronco: la pelvis lleva casi toda la inclinación, la columna acompaña apenas
        ps.raiz = Vector()
        ps.D["root"] = Matrix_rx(ang * 0.72)
        ps.raiz = cad - ps.punto("root", cad_r)
        for h, k in (("spine04", 0.11), ("spine03", 0.10), ("spine02", 0.07)):
            ps.rotar(h, X, ang * k)
        # hombros: se dejan llevar adelante en el ataque y se juntan atrás al final
        for l, s in (("L", 1), ("R", -1)):
            ps.rotar(f"clavicle.{l}", Z, s * mezcla(-9 * (1 - 0.4 * L), 11, A))
        ps.rotar("neck01", X, -ang * 0.35)
        ps.rotar("head", X, -ang * 0.38)
        for l, s in (("L", 1), ("R", -1)):
            ps.pierna(l, tob[l], Vector((s * 0.10, -0.55, 1)))
        rodilla = ps.angulo
        falta = ps.falta

        # mango: sobre la recta que une la salida de la cadena con el punto final
        hom = (ps.pos("upperarm01.L") + ps.pos("upperarm01.R")) / 2
        LB = (H["lowerarm01.L"]["h"] - H["upperarm01.L"]["h"]).length
        LA = (H["wrist.L"]["h"] - H["lowerarm01.L"]["h"]).length
        AGX = 0.185
        pecho = ps.punto("spine03", Vector((0, FRENTE_Y, 1.17)))
        y_fin = pecho.y - 0.030
        z_de = lambda y: mezcla(SALIDA.z, MANGO_FINAL_Z, max(0, min(1, (y - SALIDA.y) / (0.62 - SALIDA.y))))
        # con el brazo recto: buscar y tal que hombro–muñeca = casi todo el largo
        alc = (LB + LA) * 0.992
        y = hom.y - 0.6
        for _ in range(12):
            mu = muneca(ps, "L", Vector((AGX, y, z_de(y))), mano_dir(ps, y, z_de(y), hom, A))
            sh = ps.pos("upperarm01.L")
            hh = math.sqrt(max(0.01, alc**2 - (mu.z - sh.z) ** 2 - (mu.x - sh.x) ** 2))
            y += (sh.y - hh) - mu.y
        y = mezcla(y, y_fin, A)
        mango = Vector((0, y, z_de(y)))
        cods = {}
        for l, s in (("L", 1), ("R", -1)):
            g = mango + X * s * AGX
            md = mano_dir(ps, y, mango.z, hom, A)
            polo = Vector((s * mezcla(0.55, 0.62, A), mezcla(0.15, 0.75, A), mezcla(-0.8, -0.42, A)))
            cods[l] = ps.brazo(l, muneca(ps, l, g, md), polo, md, dorso(md))
            ps.agarre(l)
        codo = ps.angulo
        ps.fijar(f + 1)

        mq["asiento"].location = (0, cad.y + 0.015, 0)
        mq["asiento"].keyframe_insert("location", frame=f + 1)
        mq["mango"].location = mango
        mq["mango"].keyframe_insert("location", frame=f + 1)
        cb = mango + Vector((0, -0.04, 0))
        c = mq["cadena"]
        c.location = (cb + SALIDA) / 2
        c.rotation_euler = (SALIDA - cb).to_track_quat("Z", "Y").to_euler()
        c.scale = (1, 1, (SALIDA - cb).length)
        for p in ("location", "rotation_euler", "scale"):
            c.keyframe_insert(p, frame=f + 1)
        # el volante gira siempre, y más rápido en el tirón; en un ciclo avanza un número entero de aspas
        giro = 2 * math.pi / aspas * (9 * t) + 0.35 * math.sin(2 * math.pi * (t - 0.06))
        mq["volante"].rotation_euler = (giro, 0, 0)
        mq["volante"].keyframe_insert("rotation_euler", frame=f + 1)

        rk = ps.pos("lowerleg01.L")
        tibia = math.degrees(math.atan2(rk.y - tob["L"].y, rk.z - tob["L"].z))
        med.append(dict(t=round(t, 3), tronco=round(ang, 1), rodilla=round(rodilla), codo=round(codo),
                        tibia=round(tibia), mango=[round(mango.y, 3), round(mango.z, 3)], cadera=round(cad.y, 3),
                        pecho=round(pecho.y, 3), rod=[round(rk.y, 3), round(rk.z, 3)], falta=round(falta, 4),
                        torsion=round(ps.torsion), codo_x=round(cods["L"].x, 2)))  # fmt: skip
    return med


FRENTE_Y = -0.13  # superficie del abdomen alto en reposo (se mide al armar el personaje)
AGARRE = Vector((0.092, 0.024))  # centro de la barra en la mano: hacia los dedos, hacia la palma


def Matrix_rx(g):
    return Matrix.Rotation(math.radians(g), 3, "X")


def mano_dir(ps, y, z, hom, A):
    """La mano prolonga el antebrazo: apunta al volante, algo caída al llegar con el brazo recto."""
    caida = mezcla(-0.42, 0.02, A)
    return Vector((0, -1, caida)).normalized()


def dorso(md):
    return Vector((0, md.z, -md.y)).normalized()


def muneca(ps, l, g, md):
    return g - md * AGARRE.x + dorso(md) * AGARRE.y


def revisar(med):
    """Controla con números que la ejecución sea correcta; si algo se sale de rango, no se genera el video."""
    ataque, final = med[0], max(med, key=lambda m: m["mango"][0])
    fallas = []

    def rango(que, v, a, b):
        print(f"  {'ok ' if a <= v <= b else 'MAL'} {que}: {v} (esperado {a} a {b})")
        if not a <= v <= b:
            fallas.append(que)

    rango("ataque: tibia respecto de la vertical", ataque["tibia"], -6, 8)
    rango("ataque: inclinación del tronco", ataque["tronco"], 20, 32)
    rango("ataque: codo extendido", ataque["codo"], 158, 178)
    rango("ataque: ángulo de rodilla", ataque["rodilla"], 40, 65)
    rango("final: rodilla extendida sin bloquear", final["rodilla"], 155, 175)
    rango("final: inclinación del tronco hacia atrás", final["tronco"], -22, -10)
    rango("final: codo", final["codo"], 50, 100)
    cruce = [m["mango"][1] - m["rod"][1] for m in med if abs(m["mango"][0] - m["rod"][0]) < 0.12]
    if cruce:
        rango("el mango pasa por encima de las rodillas (m)", round(min(cruce), 3), 0.03, 1)
    rango("las piernas alcanzan siempre el apoyapiés (m)", max(m["falta"] for m in med), 0, 0.003)
    if fallas:
        raise SystemExit("Técnica fuera de rango: " + ", ".join(fallas))
