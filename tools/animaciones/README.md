# Animaciones de ejercicios

Videos propios de ejercicios hechos en 3D con [Blender](https://www.blender.org/), sin IA generativa: un atleta con
esqueleto, máquinas modeladas a medida y el movimiento calculado con cinemática inversa. Cada video sale de un archivo
de texto, así que se puede corregir una postura y volver a generarlo sin empezar de cero.

## Uso
```bash
pip install bpy                                    # Blender como módulo de Python (requiere Python 3.13) + ffmpeg
python3 producir.py remo_ergometro --borrador      # rápido, para revisar el movimiento
python3 producir.py remo_ergometro                 # final: .mp4, .jpg, .gif y .webp en salida/
python3 producir.py remo_ergometro --lamina        # una imagen con las fases clave
```
La primera vez descarga el avatar (unos 75 MB) a `.cache/`, que no se sube al repositorio.
De `salida/` solo se suben el `.mp4` y el `.jpg`, que son los que usa la app; el `.gif` y el `.webp` se regeneran.

## Archivos
| Archivo | Qué hace |
|---|---|
| `producir.py` | Comando principal: arma la escena, controla la técnica, renderiza y exporta |
| `avatar.py` | El atleta: esqueleto, ropa y materiales de piel y tela |
| `motor.py` | Poses (piernas, brazos, agarre), piezas para máquinas, sala, luces y cámara |
| `comun.py` | Colores y materiales |
| `ejercicios/*.py` | Un archivo por ejercicio: su máquina, su movimiento y su control de técnica |

## Agregar un ejercicio
Crear `ejercicios/<key>.py` (la misma `key` que en el banco) con:
- `NOMBRE`, `FPS`, `CUADROS`, `CAMARA`, `GUIA` (fases clave) y `PORTADA`;
- `maquina()`: construye el equipo;
- `animar(pj, maquina, solo=None)`: la pose de cada cuadro y las medidas;
- `revisar(medidas)`: rangos de ángulos correctos. Si algo se sale, el video no se genera.

## Licencias
- Atleta: `Sports_Male_04` de [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox), licencia MIT
  (© 2020 Microsoft). Permite uso comercial; hay que conservar este aviso si se redistribuye el modelo.
- Reflejos de la sala: `interior.exr`, incluido con Blender (CC0).
- Máquinas, sala y movimiento: propios de este proyecto.
