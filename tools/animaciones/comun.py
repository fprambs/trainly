"""Colores, materiales y utilidades compartidas."""

import bpy


def srgb(h, a=1.0):
    c = [int(h.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return (*[x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c], a)


def material(nombre, color, rough=0.5, metal=0.0, sss=0.0, sheen=0.0, coat=0.0, bump=None):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(color) if isinstance(color, str) else color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Sheen Weight"].default_value = sheen
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (0.012, 0.005, 0.003)
        b.inputs["Subsurface Scale"].default_value = 1.0
    if bump:
        escala, fuerza = bump
        n = nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = escala
        co = nt.nodes.new("ShaderNodeTexCoord")
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = fuerza
        bp.inputs["Distance"].default_value = 0.002
        nt.links.new(co.outputs["Object"], n.inputs["Vector"])
        nt.links.new(n.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def enlazar(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob
