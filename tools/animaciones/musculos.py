"""Mapa de músculos de la figura.

Cada músculo se describe con sus fascículos: curvas sobre la piel (origen → inserción) con un ancho. De ahí se
"hornea" una textura con el relieve, los surcos, la dirección de las fibras y a qué músculo pertenece cada punto.
Todo se define del lado izquierdo (+X) y se refleja al derecho.
"""

import hashlib
import math
from pathlib import Path

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# nombres de `musculo` del banco de ejercicios → músculos del mapa
BANCO = {
    "Pectorales": ["pectoral", "pectoral_alto"], "Deltoides": ["deltoide"], "Tríceps": ["triceps"], "Bíceps": ["biceps"],
    "Antebrazos": ["antebrazo"], "Dorsales": ["dorsal"], "Espalda alta": ["espalda_alta", "trapecio"],
    "Trapecios": ["trapecio"], "Lumbares": ["lumbar"], "Abdominales": ["abdominal", "oblicuo"],
    "Glúteos": ["gluteo"], "Cuádriceps": ["cuadriceps"], "Isquiotibiales": ["isquio"],
    "Pantorrillas": ["pantorrilla"], "Abductores": ["abductor"], "Aductores": ["aductor"],
}  # fmt: skip


# cuánto se ensancha cada músculo hasta tocar a sus vecinos (los límites los decide el que domina en cada punto)
LLENADO = {"deltoide": 1.75, "pectoral": 1.5, "abdominal": 1.18, "oblicuo": 1.45, "dorsal": 1.75, "trapecio": 1.7,
           "espalda_alta": 1.6, "antebrazo": 1.35, "biceps": 1.5, "triceps": 1.5, "cuadriceps": 1.95, "isquio": 2.0,
           "aductor": 1.9, "pantorrilla": 1.9, "tibial": 2.0, "abductor": 1.8, "pectoral_alto": 1.5, "lumbar": 1.7, "cuello": 1.5}  # fmt: skip


# músculos que pasan por encima de sus vecinos: ganan terreno donde se cruzan
ENCIMA = {"deltoide": 0.80, "trapecio": 0.92}


class Trazador:
    """Ubica puntos anatómicos sobre la piel: torso por ángulo y altura, miembros por avance y ángulo."""

    def __init__(self, co, caras, huesos, peso_brazo, peso_pierna):
        H = {k: v["h"] for k, v in huesos.items()}
        torso = [f for f in caras if max(peso_brazo[i] for i in f) < 0.35 and max(peso_pierna[i] for i in f) < 0.9]
        brazo = [f for f in caras if min(peso_brazo[i] for i in f) > 0.3 and co[f[0]].x > 0]
        pierna = [f for f in caras if min(peso_pierna[i] for i in f) > 0.3 and co[f[0]].x > 0]
        arbol = lambda fs: BVHTree.FromPolygons(co, fs)
        self.todo, self.torso = arbol(caras), arbol(torso)
        S, E, W = H["upperarm01.L"], H["lowerarm01.L"], H["wrist.L"]
        C, R, K = H["upperleg01.L"], H["lowerleg01.L"], H["foot.L"]
        flex = ((S - E).normalized() + (W - E).normalized()).normalized()
        bis = (E - S).cross(W - E).normalized()
        if bis.dot(Vector((1, 0, 1))) < 0:
            bis = -bis
        ade, lat = Vector((0, -1, 0)), Vector((1, 0, 0))
        self.seg = {
            "brazo": (S, E, flex, bis, arbol(brazo)), "antebrazo": (E, W, flex, bis, arbol(brazo)),
            "muslo": (C, R, ade, lat, arbol(pierna)), "pierna": (R, K, ade, lat, arbol(pierna)),
        }  # fmt: skip
        self.S = S

    def t(self, ang, z):
        """Punto del torso: ang 0 = frente, 90 = costado, 180 = espalda."""
        a = math.radians(ang)
        fr = self.torso.ray_cast(Vector((0.012, -1, z)), Vector((0, 1, 0)))[0]
        es = self.torso.ray_cast(Vector((0.012, 1, z)), Vector((0, -1, 0)))[0]
        c = Vector((0, (fr.y + es.y) / 2, z)) if fr and es else Vector((0, 0, z))
        d = Vector((math.sin(a), -math.cos(a), 0))
        p = self.torso.ray_cast(c + d * 0.8, -d)[0]
        return p if p else self.torso.find_nearest(c + d * 0.15)[0]

    def p(self, x, z, lado=-1):
        """Punto visto de frente (lado -1) o de espaldas (+1) en la posición x, z."""
        p = self.todo.ray_cast(Vector((x, lado, z)), Vector((0, -lado, 0)))[0]
        return p if p else self.todo.find_nearest(Vector((x, 0.06 * lado, z)))[0]

    def m(self, seg, t, ang):
        """Punto de un miembro: t = avance 0..1; ang 0 = cara anterior, 90 = lateral, 180 = posterior, -90 = medial."""
        a, b, ade, lat, bvh = self.seg[seg]
        e = (b - a).normalized()
        u = (ade - e * ade.dot(e)).normalized()
        v = (lat - e * lat.dot(e) - u * lat.dot(u)).normalized()
        g = math.radians(ang)
        c, d = a.lerp(b, t), u * math.cos(g) + v * math.sin(g)
        p = bvh.ray_cast(c + d * 0.25, -d)[0]
        return p if p else bvh.find_nearest(c + d * 0.05)[0]

    def x(self, x, y, z):
        """Punto de la piel más cercano a unas coordenadas."""
        return self.todo.find_nearest(Vector((x, y, z)))[0]


def definir(q):
    """Lista de (músculo, puntos, anchos en metros, fibras a lo largo)."""
    t, m, x, S = q.t, q.m, q.x, q.S
    L = []

    def f(nombre, pts, anchos, largo=True):
        k = LLENADO.get(nombre, 1.6)
        L.append((nombre, pts, [a * k for a in anchos], largo))

    delt = m("brazo", 0.52, 60)
    # --- hombro
    f("deltoide", [x(S.x - 0.075, S.y - 0.06, S.z + 0.035), m("brazo", 0.10, 25), m("brazo", 0.30, 38), delt], [0.020, 0.030, 0.024, 0.008])
    f("deltoide", [x(S.x - 0.066, S.y - 0.08, S.z + 0.004), m("brazo", 0.10, 14), m("brazo", 0.27, 16), m("brazo", 0.42, 34), delt], [0.016, 0.027, 0.024, 0.016, 0.008])
    f("deltoide", [x(S.x - 0.018, S.y + 0.005, S.z + 0.06), m("brazo", 0.08, 88), m("brazo", 0.28, 82), delt], [0.022, 0.032, 0.027, 0.008])
    f("deltoide", [x(S.x - 0.075, S.y + 0.075, S.z + 0.025), m("brazo", 0.06, 150), m("brazo", 0.27, 122), delt], [0.020, 0.032, 0.025, 0.008])
    fr, es = (lambda a, b: q.p(a, b, -1)), (lambda a, b: q.p(a, b, 1))
    # --- pecho: abanico desde clavícula y esternón hacia el húmero
    ins = fr(0.188, 1.378)
    hum = m("brazo", 0.22, -36)  # pasa bajo el deltoides hasta el húmero
    f("pectoral_alto", [fr(0.040, 1.437), fr(0.105, 1.418), fr(0.172, 1.398)], [0.014, 0.022, 0.014])
    for x0, z0, xm, zm, w0, wm in (
        (0.013, 1.402, 0.100, 1.380, 0.019, 0.023), (0.012, 1.360, 0.100, 1.347, 0.020, 0.023),
        (0.012, 1.318, 0.100, 1.313, 0.020, 0.023), (0.018, 1.282, 0.102, 1.281, 0.017, 0.021),
        (0.042, 1.258, 0.112, 1.262, 0.012, 0.016),
    ):  # fmt: skip
        f("pectoral", [fr(x0, z0), fr(xm, zm), ins, hum], [w0, wm, 0.016, 0.010])
    # --- cuello y trapecio
    f("cuello", [x(0.055, 0.0, 1.595), x(0.042, -0.06, 1.53), x(0.018, -0.09, 1.462)], [0.012, 0.012, 0.007])
    acr = x(S.x - 0.030, S.y + 0.035, S.z + 0.055)
    f("trapecio", [x(0.022, 0.09, 1.60), x(0.045, 0.06, 1.545), x(0.095, 0.02, 1.495), acr], [0.012, 0.022, 0.024, 0.010])
    f("trapecio", [es(0.010, 1.492), es(0.085, 1.474), acr], [0.026, 0.026, 0.010])
    f("trapecio", [es(0.010, 1.432), es(0.070, 1.436), es(0.135, 1.446)], [0.030, 0.026, 0.012])
    f("trapecio", [es(0.010, 1.215), es(0.022, 1.300), es(0.055, 1.375), es(0.095, 1.418)], [0.007, 0.018, 0.022, 0.012])
    f("trapecio", [es(0.012, 1.375), es(0.045, 1.392)], [0.024, 0.020])
    # --- espalda alta (infraespinoso y redondos)
    ax = x(S.x - 0.020, S.y + 0.07, S.z - 0.040)
    f("espalda_alta", [es(0.085, 1.398), es(0.140, 1.393), ax], [0.022, 0.024, 0.012])
    f("espalda_alta", [es(0.092, 1.345), es(0.145, 1.352), ax], [0.020, 0.020, 0.010])
    # --- dorsal ancho: abanico desde la columna y la cresta ilíaca hacia la axila
    axd = x(0.178, 0.035, 1.335)
    f("dorsal", [es(0.020, 1.272), es(0.090, 1.288), es(0.150, 1.322), axd], [0.014, 0.020, 0.018, 0.012])
    f("dorsal", [es(0.014, 1.208), es(0.090, 1.228), es(0.155, 1.285), axd], [0.018, 0.022, 0.018, 0.012])
    f("dorsal", [es(0.022, 1.142), es(0.095, 1.168), es(0.153, 1.240), axd], [0.018, 0.022, 0.018, 0.012])
    f("dorsal", [es(0.050, 1.070), es(0.105, 1.108), t(118, 1.195), t(108, 1.295)], [0.016, 0.022, 0.018, 0.010])
    f("dorsal", [t(112, 1.150), t(98, 1.235), t(88, 1.310), m("brazo", 0.10, -84)], [0.014, 0.020, 0.018, 0.010])
    # --- lumbar
    f("lumbar", [es(0.024, 1.000), es(0.027, 1.070), es(0.020, 1.160)], [0.018, 0.020, 0.008])
    # --- abdomen: recto en bloques
    for z0, x1, w in ((1.222, 0.060, 0.022), (1.170, 0.062, 0.026), (1.114, 0.060, 0.027), (1.025, 0.044, 0.056)):
        f("abdominal", [fr(0.020, z0), fr(x1 * 0.62, z0), fr(x1, z0 + 0.004)], [w * 0.95, w, w * 0.88], False)
    # serrato y oblicuo
    for k in range(4):
        z = 1.285 - 0.036 * k
        f("oblicuo", [t(92, z + 0.018), t(72 - 2 * k, z - 0.006), t(54 - 2 * k, z - 0.022)], [0.013, 0.016, 0.009])
    for k in range(5):
        z = 1.150 - 0.033 * k
        f("oblicuo", [t(112 - 3 * k, z + 0.034), t(76, z - 0.004), t(43 + 2 * k, z - 0.040)], [0.016, 0.019, 0.015])
    # --- brazo
    f("biceps", [m("brazo", 0.30, 12), m("brazo", 0.55, 14), m("brazo", 0.78, 10), m("brazo", 0.98, 0)], [0.012, 0.021, 0.020, 0.006])
    f("biceps", [m("brazo", 0.30, -28), m("brazo", 0.55, -26), m("brazo", 0.78, -20), m("brazo", 0.98, -4)], [0.012, 0.020, 0.018, 0.006])
    f("biceps", [m("brazo", 0.58, 62), m("brazo", 0.78, 52), m("brazo", 0.98, 34)], [0.010, 0.014, 0.008])
    f("biceps", [m("brazo", 0.04, -58), m("brazo", 0.24, -56), m("brazo", 0.50, -64)], [0.014, 0.015, 0.006])
    f("triceps", [m("brazo", 0.12, 160), m("brazo", 0.30, 156), m("brazo", 0.48, 162)], [0.014, 0.018, 0.008])
    f("triceps", [m("brazo", 0.22, 128), m("brazo", 0.45, 126), m("brazo", 0.68, 134), m("brazo", 0.88, 158)], [0.012, 0.021, 0.018, 0.006])
    f("triceps", [m("brazo", 0.20, -140), m("brazo", 0.45, -150), m("brazo", 0.66, -160), m("brazo", 0.88, 178)], [0.018, 0.026, 0.021, 0.006])
    f("triceps", [m("brazo", 0.58, -100), m("brazo", 0.76, -108), m("brazo", 0.92, -130)], [0.012, 0.016, 0.008])
    # --- antebrazo
    for a0, a1, a2, w in ((62, 48, 40, 0.017), (100, 92, 80, 0.015), (138, 128, 112, 0.016), (176, 166, 150, 0.015),
                          (-145, -150, -165, 0.015), (-105, -108, -120, 0.017), (-62, -66, -80, 0.017),
                          (-22, -28, -40, 0.016), (18, 10, 0, 0.014)):  # fmt: skip
        f("antebrazo", [m("antebrazo", 0.02, a0), m("antebrazo", 0.28, a1), m("antebrazo", 0.58, a2), m("antebrazo", 0.9, a2)],
          [w * 0.7, w, w * 0.7, 0.005])  # fmt: skip
    # --- cadera
    for z0, a0, w in ((1.005, 160, 0.022), (0.965, 166, 0.027), (0.915, 168, 0.029), (0.868, 166, 0.024)):
        f("gluteo", [t(a0, z0), t(140, z0 - 0.025), m("muslo", 0.16, 128)], [w, w * 1.15, 0.012])
    f("abductor", [t(118, 1.02), t(104, 0.975), m("muslo", 0.06, 100)], [0.022, 0.026, 0.012])
    f("abductor", [t(72, 1.0), m("muslo", 0.06, 62), m("muslo", 0.28, 78), m("muslo", 0.90, 92)], [0.012, 0.020, 0.012, 0.005])
    # --- muslo
    f("cuadriceps", [m("muslo", 0.06, 28), m("muslo", 0.35, 14), m("muslo", 0.66, 6), m("muslo", 0.88, 2)], [0.012, 0.030, 0.026, 0.008])
    f("cuadriceps", [m("muslo", 0.14, 66), m("muslo", 0.42, 56), m("muslo", 0.70, 48), m("muslo", 0.90, 34)], [0.014, 0.032, 0.028, 0.008])
    f("cuadriceps", [m("muslo", 0.42, -34), m("muslo", 0.68, -38), m("muslo", 0.86, -40), m("muslo", 0.95, -28)], [0.010, 0.026, 0.028, 0.010])
    f("aductor", [t(52, 0.985), m("muslo", 0.10, -5), m("muslo", 0.40, -58), m("muslo", 0.75, -92), m("muslo", 0.98, -92)], [0.009, 0.011, 0.011, 0.010, 0.006])
    f("aductor", [m("muslo", 0.02, -38), m("muslo", 0.20, -62), m("muslo", 0.42, -74)], [0.018, 0.026, 0.008])
    f("aductor", [m("muslo", 0.10, -88), m("muslo", 0.30, -98), m("muslo", 0.62, -104)], [0.024, 0.028, 0.008])
    f("isquio", [m("muslo", 0.20, 172), m("muslo", 0.48, 158), m("muslo", 0.76, 146), m("muslo", 1.0, 132)], [0.016, 0.028, 0.023, 0.006])
    f("isquio", [m("muslo", 0.20, -168), m("muslo", 0.48, -160), m("muslo", 0.76, -148), m("muslo", 1.0, -128)], [0.016, 0.028, 0.022, 0.006])
    f("abductor", [m("muslo", 0.24, 104), m("muslo", 0.55, 104), m("muslo", 0.92, 104)], [0.012, 0.014, 0.006])
    # --- pierna
    f("pantorrilla", [m("pierna", 0.03, -158), m("pierna", 0.22, -142), m("pierna", 0.40, -148), m("pierna", 0.52, -165)], [0.012, 0.029, 0.026, 0.008])
    f("pantorrilla", [m("pierna", 0.03, 158), m("pierna", 0.20, 146), m("pierna", 0.36, 150), m("pierna", 0.47, 166)], [0.012, 0.027, 0.024, 0.008])
    f("pantorrilla", [m("pierna", 0.26, 104), m("pierna", 0.48, 118), m("pierna", 0.72, 150)], [0.009, 0.014, 0.007])
    f("pantorrilla", [m("pierna", 0.30, -92), m("pierna", 0.50, -106), m("pierna", 0.74, -145)], [0.008, 0.014, 0.007])
    f("tibial", [m("pierna", 0.08, 34), m("pierna", 0.32, 30), m("pierna", 0.60, 16), m("pierna", 0.88, -8)], [0.012, 0.018, 0.012, 0.005])
    f("tibial", [m("pierna", 0.08, 74), m("pierna", 0.35, 70), m("pierna", 0.70, 74)], [0.011, 0.014, 0.006])
    return L


def _suavizar(pts, anchos, n=14):
    """Curva Catmull-Rom por los puntos, con el ancho interpolado."""
    P = np.array([tuple(p) for p in pts])
    A = np.array(anchos, float)
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    cs, ws = [], []
    k = len(A) - 1
    for j in range(n + 1):
        u = j / n * k
        i = min(int(u), k - 1)
        s = u - i
        p0, p1, p2, p3 = P[i : i + 4]
        cs.append(0.5 * (2 * p1 + (p2 - p0) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s**2 + (3 * p1 - p0 - 3 * p2 + p3) * s**3))
        ws.append(A[i] + (A[i + 1] - A[i]) * (s * s * (3 - 2 * s)))
    return np.array(cs), np.array(ws)


def evaluar(X, N, fasc):
    """Para cada punto X (con normal N): músculo, altura de relieve, surco y fibra."""
    n = len(X)
    mejor, segundo = np.full(n, -1.0, np.float32), np.full(n, -1.0, np.float32)
    ident, fibra = np.full(n, -1, np.int16), np.zeros(n, np.float32)
    ident2 = np.full(n, -1, np.int16)
    nombres = sorted({f[0] for f in fasc})
    der = X[:, 0] < 0
    Xs, Ns = X.copy(), N.copy()
    Xs[der, 0] *= -1
    Ns[der, 0] *= -1
    for k, (nombre, pts, anchos, largo) in enumerate(fasc):
        C, W = _suavizar(pts, anchos)
        mg = W.max() * 1.05
        sel = np.where(np.all((Xs > C.min(0) - mg) & (Xs < C.max(0) + mg), axis=1))[0]
        if not len(sel):
            continue
        p = Xs[sel]
        d2, lat, av = np.full(len(sel), 9.0), np.zeros(len(sel)), np.zeros(len(sel))
        razon = np.full(len(sel), 9.0)
        for j in range(len(C) - 1):
            e = C[j + 1] - C[j]
            L2 = (e @ e) + 1e-12
            u = np.clip((p - C[j]) @ e / L2, 0, 1)
            v = p - (C[j] + u[:, None] * e)
            dd = np.sqrt((v * v).sum(1))
            w = W[j] + (W[j + 1] - W[j]) * u
            r = dd / w
            ok = r < razon
            razon[ok] = r[ok]
            tl = np.cross(Ns[sel][ok], e / math.sqrt(L2))
            lat[ok] = (v[ok] * tl).sum(1) / w[ok]
            av[ok] = (j + u[ok]) / (len(C) - 1)
            d2[ok] = dd[ok]
        # la piel del otro lado del miembro no cuenta
        s = (1 - (razon * ENCIMA.get(nombre, 1.0)) ** 2).astype(np.float32)
        b, g = mejor[sel], segundo[sel]
        gana = s > b
        segundo[sel] = np.where(gana, b, np.maximum(g, s))
        mejor[sel] = np.where(gana, s, b)
        yo = nombres.index(nombre) * 100 + k % 100
        ident2[sel] = np.where(gana, ident[sel], np.where(s > g, yo, ident2[sel]))
        ident[sel[gana]] = yo
        largo_m = float(np.linalg.norm(np.diff(C, axis=0), axis=1).sum())
        coord = lat * W.max() if largo else av * largo_m
        fibra[sel[gana]] = coord[gana]
    mismo = (ident // 100 == ident2 // 100) & (ident2 >= 0)
    return nombres, ident, mejor, segundo, fibra, mismo


def firma(cuerpo, lado):
    """Identifica el mapa: cambia si cambian el cuerpo, los músculos o la resolución."""
    return hashlib.sha1((repr(sorted(cuerpo.items())) + str(lado) + Path(__file__).read_text()).encode()).hexdigest()[:12]


def _ruido(P, escala, semilla=0):
    """Ruido suave de valor en 3D."""
    Q = P * escala + 100
    i = np.floor(Q).astype(np.int64)
    f = Q - i
    f = f * f * (3 - 2 * f)
    tot = np.zeros(len(P), np.float32)
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = (i[:, 0] + dx) * 374761393 + (i[:, 1] + dy) * 668265263 + (i[:, 2] + dz) * 2147483647 + semilla * 1013
                h = (h ^ (h >> 13)) * 1274126177
                v = ((h ^ (h >> 16)) & 0xFFFF) / 65535.0
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                tot += (v * w).astype(np.float32)
    return tot


def pintar(z, principal, secundario, C):
    """Altura (0..1) y color lineal de cada punto a partir del mapa horneado."""
    nombres = [str(n) for n in z["nombres"]]
    b, g, fib, ident, P = z["mejor"], z["segundo"], z["fibra"], z["ident"], z["pos"]
    esc = lambda a, c, v: np.clip((v - a) / (c - a), 0, 1)
    suav = lambda v: v * v * (3 - 2 * v)
    dentro = suav(esc(0.0, 0.16, b))
    domo = np.sqrt(np.clip(b, 0, 1))
    entre = np.where(z["mismo"], 0.40, 1.0)  # las cabezas de un mismo músculo se separan menos
    surco = entre * np.exp(-(((b - np.maximum(g, 0)) / 0.085) ** 2)) * dentro  # donde dos músculos se tocan
    medio = np.exp(-((P[:, 0] / 0.0042) ** 2)) * dentro  # línea alba y surco de la columna
    surco = np.maximum(surco, 0.85 * medio)
    borde = np.exp(-(((b - 0.02) / 0.10) ** 2))  # contorno contra el tendón
    # fibras: estrías finas e irregulares en la dirección del músculo
    ond = _ruido(P, 45) * 3.0
    fs = 0.5 + 0.5 * np.sin(fib * 2 * math.pi / 0.0042 + ond * 2)
    fs = 0.65 * fs + 0.35 * (0.5 + 0.5 * np.sin(fib * 2 * math.pi / 0.0019 + ond * 5))
    fs *= 0.55 + 0.45 * _ruido(P, 90, 3)
    alto = 0.12 + 0.62 * domo * dentro - 0.30 * surco - 0.06 * borde + 0.10 * (fs - 0.4) * dentro

    m = lambda a, c, k: a * (1 - k[:, None]) + c * k[:, None]
    base = m(np.broadcast_to(C["piel"], P.shape), C["tendon"], 1 - dentro)
    musc = np.array([nombres[i // 100] if i >= 0 else "" for i in np.unique(ident)])
    pos = np.searchsorted(np.unique(ident), ident)
    act = np.isin(musc, list(principal))[pos] * dentro
    sec = np.isin(musc, list(secundario))[pos] * dentro
    base = m(base, C["secundario"], sec * 0.85)
    base = m(base, C["principal"], act * 0.93)
    sombra = np.clip(0.80 * surco + 0.40 * borde + 0.36 * (1 - fs) * dentro + 0.42 * (1 - domo) * dentro, 0, 0.80)
    osc = m(np.broadcast_to(C["surco"], P.shape), C["principal"] * 0.28, np.maximum(act, 0))
    base = m(base, osc, sombra)
    base = m(base, C["brillo"], 0.45 * fs * domo**2 * dentro * (1 - surco) * (1 - 0.65 * act))
    return np.clip(alto, 0, 1), base
