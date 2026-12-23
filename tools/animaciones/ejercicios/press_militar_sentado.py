"""Press militar sentado con mancuernas.

Técnica:
 - Respaldo casi vertical, espalda y glúteos apoyados, pies planos y rodillas a 90°.
 - Abajo: mancuernas a la altura de las orejas, antebrazos verticales y codos algo por delante del tronco
   (plano de la escápula, ~30°), nunca abiertos en cruz.
 - Arriba: brazos casi extendidos sin bloquear, con las mancuernas sobre los hombros y sin chocarlas.
 - Muñecas rectas todo el recorrido; se baja más lento de lo que se sube.
"""

import math

import bpy
from mathutils import Matrix, Vector

from comun import enlazar, material
from motor import X, Y, Z, Pose, caja, cilindro, mezcla, suave, torno

NOMBRE = "press_militar_sentado"
ESTILO = "anatomico"
PRINCIPAL, SECUNDARIO = ["deltoide"], ["triceps", "trapecio", "pectoral_alto"]
FPS = 30
PAUSA_ABAJO, SUBIDA, PAUSA_ARRIBA, BAJADA = 4, 28, 2, 56  # en cuadros: sube en ~1 s y baja en ~2 s
CUADROS = PAUSA_ABAJO + SUBIDA + PAUSA_ARRIBA + BAJADA  # 3 s por repetición
CAMARA = dict(centro=(0, -0.10, 0.845), giro=57, altura=0.42, ancho=2.74, f=None)
PORTADA = 0.0
GUIA = (0.0, 0.16, 0.22, 0.37, 0.65, 0.80)

RESPALDO = -8  # inclinación del tronco hacia atrás, en grados desde la vertical
PLANO = 30  # cuánto se adelantan los codos respecto del plano del cuerpo
AGARRE = Vector((0.078, 0.026))  # centro del mango en la mano: hacia los dedos, hacia la palma


def fase(t):
    """0 = abajo, 1 = arriba. La bajada dura justo el doble, así la subida reutiliza sus mismas poses."""
    f = round(t * CUADROS, 6)
    if f <= PAUSA_ABAJO:
        return 0.0
    if f <= PAUSA_ABAJO + SUBIDA:
        return suave(0, 1, (f - PAUSA_ABAJO) / SUBIDA)
    return suave(0, 1, 1 - max(0, f - PAUSA_ABAJO - SUBIDA - PAUSA_ARRIBA) / BAJADA)


def mancuerna(m):
    e = enlazar(bpy.data.objects.new("Mancuerna", None))
    torno([(-0.066, 0.012), (-0.03, 0.0145), (0, 0.0155), (0.03, 0.0145), (0.066, 0.012)], m["cro"], (0, 0, 0), padre=e)
    for s in (-1, 1):
        p = [(0.066, 0.0), (0.066, 0.052), (0.071, 0.060), (0.092, 0.062), (0.094, 0.0585), (0.097, 0.0585),
             (0.099, 0.062), (0.128, 0.060), (0.134, 0.052), (0.134, 0.030)]  # fmt: skip
        torno([(s * x, r) for x, r in p][::s], m["neg"], (0, 0, 0), padre=e)
        q = [(0.133, 0.031), (0.1355, 0.030), (0.1355, 0.0)]
        torno([(s * x, r) for x, r in q][::s], m["cro"], (0, 0, 0), padre=e)
    return e


def maquina():
    m = {
        "neg": material("Goma", "#1D1E23", rough=0.5, bump=(500, 0.12)),
        "tap": material("Tapizado", "#24252C", rough=0.55, coat=0.08, bump=(650, 0.15)),
        "mar": material("Estructura", "#8D9099", rough=0.35, metal=0.55),
        "cro": material("Acero", "#C9CCD4", rough=0.24, metal=1),
    }
    return dict(m=m, mancuernas={l: mancuerna(m) for l in "LR"})


def banco(mq, asiento_z, cad, espalda, giro):
    """Banco armado a la medida: `espalda` es el punto del respaldo donde toca la zona alta de la espalda."""
    m = mq["m"]
    caja((0.30, 0.36, 0.07), (0, cad.y - 0.10, asiento_z - 0.035), m["tap"], 0.022)
    caja((0.24, 0.32, 0.016), (0, cad.y - 0.10, asiento_z - 0.078), m["mar"], 0.004)
    u, n = Vector((0, -math.sin(math.radians(giro)), math.cos(math.radians(giro)))), None
    n = Vector((0, u.z, -u.y))  # hacia atrás
    abajo, arriba = asiento_z + 0.035, espalda.z + 0.075
    p = lambda z: espalda + u * ((z - espalda.z) / u.z)
    c = p((abajo + arriba) / 2) + n * 0.033
    caja((0.29, 0.066, (arriba - abajo) / u.z), c, m["tap"], 0.022, rot=giro)
    caja((0.07, 0.03, (arriba - abajo) * 0.75), c + n * 0.047, m["mar"], 0.006, rot=giro)
    # estructura
    y0, y1 = cad.y - 0.20, cad.y + 0.42
    caja((0.06, y1 - y0, 0.06), (0, (y0 + y1) / 2, 0.075), m["mar"], 0.008)
    cilindro((0, y0 + 0.04, 0.09), (0, cad.y - 0.14, asiento_z - 0.08), 0.026, m["mar"])
    cilindro((0, y1 - 0.06, 0.09), p(asiento_z + 0.30) + n * 0.09, 0.022, m["mar"])
    cilindro((0, cad.y - 0.05, asiento_z - 0.09), p(asiento_z + 0.05) + n * 0.085, 0.022, m["mar"])
    for y in (y0, y1):
        cilindro((-0.24, y, 0.036), (0.24, y, 0.036), 0.026, m["mar"])
        for s in (-1, 1):
            cilindro((s * 0.225, y, 0.036), (s * 0.262, y, 0.036), 0.035, m["neg"], 0.006)


def _evaluado(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    e = ob.evaluated_get(dg)
    me = e.to_mesh()
    vs = [e.matrix_world @ v.co for v in me.vertices]
    e.to_mesh_clear()
    return vs


def animar(pj, mq, solo=None):
    H, med = pj.huesos, []
    cad_r = (H["upperleg01.L"]["h"] + H["upperleg01.R"]["h"]) / 2
    tob_z = H["foot.L"]["h"].z
    LM = (H["lowerleg01.L"]["h"] - H["upperleg01.L"]["h"]).length
    LP = (H["foot.L"]["h"] - H["lowerleg01.L"]["h"]).length
    LB = (H["lowerarm01.L"]["h"] - H["upperarm01.L"]["h"]).length
    LA = (H["wrist.L"]["h"] - H["lowerarm01.L"]["h"]).length
    cad = Vector((0, 0, tob_z + LP + 0.005))
    plano = math.radians(PLANO)

    def cuerpo(ps):
        ps.raiz = Vector()
        ps.D["root"] = Matrix.Rotation(math.radians(RESPALDO), 3, "X")
        ps.raiz = cad - ps.punto("root", cad_r)
        ps.rotar("neck01", X, -RESPALDO * 0.45)
        ps.rotar("head", X, -RESPALDO * 0.45)
        for l, s in (("L", 1), ("R", -1)):
            ab = math.radians(14)
            tob = Vector((s * 0.205, cad.y - LM * 0.965, tob_z))
            ps.pierna(l, tob, Vector((s * 0.12, -1, 0.35)))
            ps.pie(l, Vector((s * math.sin(ab), -math.cos(ab), 0)), Z)

    for f in range(CUADROS):
        t = f / CUADROS
        if solo is not None:
            t = solo[f] if f < len(solo) else 0
        k = fase(t)
        ps = Pose(pj)
        cuerpo(ps)
        rodilla = ps.angulo
        for l, s in (("L", 1), ("R", -1)):  # la escápula sube y rota junto con el brazo
            ps.rotar(f"clavicle.{l}", Y, -s * mezcla(5, 21, k))
        for l, s in (("L", 1), ("R", -1)):
            hom = ps.pos(f"upperarm01.{l}")
            ade = Vector((s * math.cos(plano), -math.sin(plano), 0))  # plano de la escápula
            a = math.radians(mezcla(72, 90, k))
            abajo = hom + (ade * math.sin(a) - Z * math.cos(a)) * LB + Vector((-s * 0.025, 0.0, 1)).normalized() * LA
            arriba = Vector((s * 0.205, hom.y - 0.035, 0))
            alc = (LB + LA) * 0.990
            dh = Vector((arriba.x - hom.x, arriba.y - hom.y, 0)).length
            arriba.z = hom.z + math.sqrt(alc**2 - dh**2)
            if k == 0 or "_abajo" not in mq:
                mq.setdefault("_abajo", {})
            base = mq["_abajo"].setdefault(l, abajo.copy())
            # sube casi recto y se cierra hacia el centro en la segunda mitad
            mu = Vector((mezcla(base.x, arriba.x, k**1.9), mezcla(base.y, arriba.y, k), mezcla(base.z, arriba.z, k)))
            polo = (ade + Z * mezcla(-0.35, -0.1, k)).normalized()
            md = Vector((-s * mezcla(0.03, 0.0, k), mezcla(0.05, 0.03, k), 1)).normalized()
            do = (Y - md * md.y).normalized()
            cod = ps.brazo(l, mu, polo, md, do)
            md = (md * 0.45 + (mu - cod).normalized() * 0.55).normalized()  # la mano acompaña al antebrazo
            do = (Y - md * md.y).normalized()
            cod = ps.brazo(l, mu, polo, md, do)
            ps.agarre(l)
            g = mu + md * AGARRE.x - do * AGARRE.y
            o = mq["mancuernas"][l]
            o.location = g
            o.keyframe_insert("location", frame=f + 1)
            if l == "L":
                ante = math.degrees((mu - cod).angle(Z))
                med.append(dict(t=round(t, 3), k=round(k, 2), pose=round(k, 5), codo=round(ps.angulo), antebrazo=round(ante), g=g.copy(),
                                cod=cod.copy(), hom=hom.copy(), rodilla=round(rodilla), falta=ps.falta,
                                cabeza=ps.pos("head").z, muneca=round(math.degrees((mu - cod).angle(md)))))  # fmt: skip
        ps.fijar(f + 1)

    # banco a la medida del cuerpo ya sentado
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    vs = _evaluado(pj.short)
    asiento = min(v.z for v in vs if abs(v.y - cad.y) < 0.06) + 0.014
    piel = _evaluado(pj.cuerpo)
    g = math.radians(RESPALDO)
    u = Vector((0, -math.sin(g), math.cos(g)))
    n = Vector((0, u.z, -u.y))
    zona = [v for v in piel + vs if abs(v.x) < 0.14 and asiento + 0.06 < v.z < asiento + 0.58]
    tope = max(zona, key=lambda v: v.dot(n))
    esp = u * 0.52 + n * (tope.dot(n) - 0.010)
    esp = esp + u * ((asiento + 0.52 - esp.z) / u.z)
    banco(mq, asiento, cad, Vector((0, esp.y, esp.z)), RESPALDO)
    med[0]["asiento"] = round(asiento, 3)
    return med


def revisar(med):
    from motor import Rangos

    r = Rangos()
    ab, ar = med[0], max(med, key=lambda m: m["k"])
    r("abajo: antebrazo respecto de la vertical", ab["antebrazo"], 0, 8)
    r("abajo: ángulo del codo", ab["codo"], 65, 100)
    d = ab["cod"] - ab["hom"]
    r("abajo: codo por delante del cuerpo (grados)", round(math.degrees(math.atan2(-d.y, d.x))), 15, 45)
    r("abajo: codo apenas bajo el hombro (m)", round(-d.z, 3), 0.02, 0.14)
    r("abajo: mancuerna a la altura de la cabeza (m)", round(ab["g"].z - ab["cabeza"], 3), -0.08, 0.14)
    r("arriba: codo extendido sin bloquear", ar["codo"], 158, 176)
    r("arriba: mancuerna sobre el hombro, adelante/atrás (m)", round(abs(ar["g"].y - ar["hom"].y), 3), 0, 0.08)
    r("arriba: las mancuernas no chocan (m entre ellas)", round(2 * (ar["g"].x - 0.1355), 3), 0.02, 0.25)
    r("muñeca recta en todo el recorrido (grados)", max(m["muneca"] for m in med), 0, 15)
    r("rodillas a 90°", ab["rodilla"], 80, 105)
    r("asiento a altura real (m)", ab["asiento"], 0.38, 0.52)
    r("los brazos siempre alcanzan (m)", round(max(m["falta"] for m in med), 4), 0, 0.003)
    r.cerrar()
