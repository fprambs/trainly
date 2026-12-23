# Animaciones de ejercicios

Videos propios de ejercicios hechos en 3D con [Blender](https://www.blender.org/), sin IA generativa: un atleta con
esqueleto, máquinas modeladas a medida y el movimiento calculado con cinemática inversa. Cada video sale de un archivo
de texto, así que se puede corregir una postura y volver a generarlo sin empezar de cero.

Hay dos estilos, y cada ejercicio elige el suyo con `ESTILO`:
- `anatomico`: figura gris con la musculatura marcada y los músculos que trabajan en rojo, sobre fondo liso.
- `realista` (por defecto): atleta con ropa deportiva en una sala de gimnasio.

## Uso
```bash
pip install bpy                                    # Blender como módulo de Python (requiere Python 3.13) + ffmpeg
python3 producir.py remo_ergometro --borrador      # rápido, para revisar el movimiento
python3 producir.py remo_ergometro                 # final: .mp4, .jpg, .gif y .webp en salida/
python3 producir.py remo_ergometro --lamina        # una imagen con las fases clave
```
La primera vez descarga el personaje a `.cache/` (unos 7 MB el anatómico y 75 MB el realista), que no se sube al
repositorio. El estilo anatómico exporta además `<key>_oscuro.mp4`, el mismo video con fondo oscuro.
De `salida/` solo se suben los `.mp4` y el `.jpg`; el `.gif` y el `.webp` se regeneran.

## Archivos
| Archivo | Qué hace |
|---|---|
| `producir.py` | Comando principal: arma la escena, controla la técnica, renderiza y exporta |
| `avatar.py` | El atleta realista: esqueleto, ropa y materiales de piel y tela |
| `figura.py` | La figura anatómica: cuerpo, esqueleto, short, pelo y colores |
| `musculos.py` | El mapa de músculos: dónde nace e inserta cada uno, y cómo se pinta |
| `motor.py` | Poses (piernas, brazos, agarre), piezas para máquinas, sala, luces y cámara |
| `comun.py` | Colores y materiales |
| `ejercicios/*.py` | Un archivo por ejercicio: su máquina, su movimiento y su control de técnica |

## Agregar un ejercicio
Crear `ejercicios/<key>.py` (la misma `key` que en el banco) con:
- `NOMBRE`, `FPS`, `CUADROS`, `CAMARA`, `GUIA` (fases clave) y `PORTADA`;
- para el estilo anatómico: `ESTILO = "anatomico"`, `PRINCIPAL` (músculos en rojo) y `SECUNDARIO` (en rosa); los nombres
  son los de `musculos.py`, y `musculos.BANCO` traduce los del banco de ejercicios;
- `maquina()`: construye el equipo;
- `animar(pj, maquina, solo=None)`: la pose de cada cuadro y las medidas;
- `revisar(medidas)`: rangos de ángulos correctos. Si algo se sale, el video no se genera.

## Licencias
- Atleta: `Sports_Male_04` de [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox), licencia MIT
  (© 2020 Microsoft). Permite uso comercial; hay que conservar este aviso si se redistribuye el modelo.
- Figura anatómica: malla base, medidas y esqueleto de [MakeHuman / MPFB](https://github.com/makehumancommunity/mpfb2),
  liberados como CC0. La musculatura, el short y los materiales son propios.
- Reflejos de la sala: `interior.exr`, incluido con Blender (CC0).
- Máquinas, sala y movimiento: propios de este proyecto.
