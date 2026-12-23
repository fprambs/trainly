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

import avatar  # noqa: E402
import motor  # noqa: E402

ATLETA = ("Sports_Male_04", "m026", (0.535, 1.0, 1.15))  # avatar, textura y tono de la ropa (índigo Trainly)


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
    nombre, tex, tono = ATLETA
    pj = avatar.Avatar(avatar.descargar(nombre, tex, AQUI / ".cache"), tex, tono)
    maq = ej.maquina()
    medidas = ej.animar(pj, maq, solo=ej.GUIA if o.lamina else None)
    ej.revisar(medidas)
    motor.gimnasio((0, 0, 0.6))
    motor.camara(**ej.CAMARA)
    ancho, alto, muestras = (480, 360, 6) if o.borrador else (960, 720, 14)
    motor.ajustes(ancho, alto, muestras, ej.FPS)

    sc = bpy.context.scene
    n = len(ej.GUIA) if o.lamina else ej.CUADROS
    paso = 2 if o.borrador and not o.lamina else 1
    tmp = Path(tempfile.mkdtemp(prefix="trainly_"))
    for k, f in enumerate(range(1, n + 1, paso)):
        sc.frame_set(f)
        sc.render.filepath = str(tmp / f"{k:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"cuadro {f}/{n}", flush=True)

    o.salida.mkdir(parents=True, exist_ok=True)
    base = o.salida / (ej.NOMBRE + ("_borrador" if o.borrador else ""))
    ent = ["-framerate", ej.FPS / paso, "-i", tmp / "%04d.png"]
    if o.lamina:
        ff(*ent, "-vf", f"tile=2x{(n + 1) // 2}", "-frames:v", 1, "-q:v", 2, f"{base}_fases.jpg")
    else:
        ff(*ent, "-c:v", "libx264", "-preset", "veryslow", "-crf", 23, "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           f"{base}.mp4")  # fmt: skip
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
