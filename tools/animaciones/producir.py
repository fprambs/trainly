"""Genera el video de un ejercicio.

    python3 producir.py remo_ergometro              # calidad final (960×720)
    python3 producir.py remo_ergometro --borrador   # rápido, para revisar el movimiento
    python3 producir.py remo_ergometro --lamina     # una imagen con las fases clave

Los archivos quedan en salida/: .mp4 (el que usa la app), .jpg (portada), .gif y .webp.
"""

import argparse
import importlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI / "ejercicios")]

import bpy  # noqa: E402
from PIL import Image  # noqa: E402

import avatar  # noqa: E402
import figura  # noqa: E402
import motor  # noqa: E402

ATLETA = ("Sports_Male_04", "m026", (0.535, 1.0, 1.15))  # avatar, textura y tono de la ropa (índigo Trainly)


FONDO = "#F3F4F8"  # color liso detrás de la figura anatómica
FONDO_OSCURO = "#30323B"


def fondo(ruta, color, destino=None):
    """Pone el color de fondo detrás de la figura y su sombra."""
    im = Image.open(ruta).convert("RGBA")
    base = Image.new("RGBA", im.size, color)
    base.alpha_composite(im)
    base.convert("RGB").save(destino or ruta)


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ejercicio")
    ap.add_argument("--borrador", action="store_true")
    ap.add_argument("--lamina", action="store_true")
    ap.add_argument("--salida", type=Path, default=AQUI / "salida")
    o = ap.parse_args()

    ej = importlib.import_module(o.ejercicio)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    anatomico = getattr(ej, "ESTILO", "realista") == "anatomico"
    if anatomico:
        if o.borrador:
            figura.LADO = 1536
        pj = figura.Figura(figura.descargar(AQUI / ".cache"), ej.PRINCIPAL, ej.SECUNDARIO)
    else:
        nombre, tex, tono = ATLETA
        pj = avatar.Avatar(avatar.descargar(nombre, tex, AQUI / ".cache"), tex, tono)
    maq = ej.maquina()
    medidas = ej.animar(pj, maq, solo=ej.GUIA if o.lamina else None)
    ej.revisar(medidas)
    (motor.estudio if anatomico else motor.gimnasio)((0, 0, 0.6))
    motor.camara(**ej.CAMARA)
    ancho, alto, muestras = (480, 360, 6) if o.borrador else (960, 720, 16 if anatomico else 14)
    motor.ajustes(ancho, alto, muestras, ej.FPS)
    if anatomico:
        motor.ajustes_estudio()

    sc = bpy.context.scene
    n = len(ej.GUIA) if o.lamina else ej.CUADROS
    paso = 2 if o.borrador and not o.lamina else 1
    tmp = Path(tempfile.mkdtemp(prefix="trainly_"))
    hechas = {}  # poses ya renderizadas: si el ejercicio marca la pose de cada cuadro, las repetidas se copian
    for k, f in enumerate(range(1, n + 1, paso)):
        pose = medidas[f - 1].get("pose", f"cuadro {f}")
        if pose in hechas and not o.lamina:
            for pre in ("", "o") if anatomico else ("",):
                shutil.copy(tmp / f"{pre}{hechas[pose]:04d}.png", tmp / f"{pre}{k:04d}.png")
            continue
        hechas[pose] = k
        sc.frame_set(f)
        sc.render.filepath = str(tmp / f"{k:04d}.png")
        bpy.ops.render.render(write_still=True)
        if anatomico:
            if not o.lamina:
                fondo(sc.render.filepath, FONDO_OSCURO, tmp / f"o{k:04d}.png")
            fondo(sc.render.filepath, FONDO)
        print(f"cuadro {f}/{n}", flush=True)

    o.salida.mkdir(parents=True, exist_ok=True)
    base = o.salida / (ej.NOMBRE + ("_borrador" if o.borrador else ""))
    ent = ["-framerate", ej.FPS / paso, "-i", tmp / "%04d.png"]
    h264 = ["-c:v", "libx264", "-preset", "veryslow", "-crf", 23, "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if o.lamina:
        ff(*ent, "-vf", f"tile=2x{(n + 1) // 2}", "-frames:v", 1, "-q:v", 2, f"{base}_fases.jpg")
    else:
        ff(*ent, *h264, f"{base}.mp4")
        if anatomico:
            ff("-framerate", ej.FPS / paso, "-i", tmp / "o%04d.png", *h264, f"{base}_oscuro.mp4")
        if not o.borrador:
            portada = tmp / f"{round(ej.PORTADA * ej.CUADROS):04d}.png"
            ff("-i", portada, "-q:v", 3, f"{base}.jpg")
            ff(*ent, "-vf", "fps=15,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=160[p];"
               "[b][p]paletteuse=dither=bayer:bayer_scale=4", "-loop", 0, f"{base}.gif")  # fmt: skip
            ff(*ent, "-vf", "fps=15,scale=640:-1:flags=lanczos", "-c:v", "libwebp", "-quality", 62, "-loop", 0,
               f"{base}.webp")  # fmt: skip
    shutil.rmtree(tmp)
    print("Listo:", base)


if __name__ == "__main__":
    main()
