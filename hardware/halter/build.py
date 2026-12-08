#!/usr/bin/env python3
"""Parametric CAD: Echo Dot 2 / Pi 2/3 portrait cradle, 5 mm recess.

Run: python3 build.py
Dependencies: numpy, manifold3d, trimesh, matplotlib.
parameters.json is the authoritative editable parameter source.
An identical CSG tree emits both the STL and a standalone OpenSCAD file.
No device geometry is included in print exports.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import json
import math
import zipfile
import xml.etree.ElementTree as ET
import numpy as np
import manifold3d as md
import trimesh

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "exports"
REVIEW = ROOT / "review"
P = json.loads((ROOT / "parameters.json").read_text())
SEG = 256


def vec(v):
    return "[" + ", ".join(f"{a:.8g}" for a in v) + "]"


@dataclass
class Shape:
    solid: md.Manifold
    code: str

    def move(self, xyz):
        return Shape(self.solid.translate(xyz), f"translate({vec(xyz)}) {{\n{self.code}\n}}")

    def rotate(self, xyz):
        return Shape(self.solid.rotate(xyz), f"rotate({vec(xyz)}) {{\n{self.code}\n}}")


def box(size, at=(0, 0, 0)):
    return Shape(md.Manifold.cube(size), f"cube({vec(size)});").move(at)


def cylinder(h, r, r2=None, at=(0, 0, 0), segments=SEG):
    r2 = r if r2 is None else r2
    return Shape(md.Manifold.cylinder(h, r, r2, segments),
                 f"cylinder(h={h:.8g}, r1={r:.8g}, r2={r2:.8g}, $fn={segments});").move(at)


def combine(kind, shapes):
    ops = {"union": md.OpType.Add, "difference": md.OpType.Subtract,
           "intersection": md.OpType.Intersect}
    return Shape(md.Manifold.batch_boolean([s.solid for s in shapes], ops[kind]),
                 kind + "() {\n" + "\n".join(s.code for s in shapes) + "\n}")


def union(*shapes):
    return combine("union", shapes)


def subtract(first, *rest):
    return combine("difference", (first, *rest))


def intersect(*shapes):
    return combine("intersection", shapes)


def hull(*shapes):
    return Shape(md.Manifold.batch_hull([s.solid for s in shapes]),
                 "hull() {\n" + "\n".join(s.code for s in shapes) + "\n}")


def rounded_rect(w, h, depth, r=3, at=(0, 0, 0)):
    return hull(*(cylinder(depth, r, at=(x, y, 0), segments=32)
                  for x in (r, w-r) for y in (r, h-r))).move(at)


def world(shape):
    return shape.rotate((P["tilt_degrees"], 0, 0)).move((0, P["frame_base_y"], P["frame_base_z"]))


def world_point(x, y, z):
    a = math.radians(P["tilt_degrees"])
    return np.array([x, P["frame_base_y"] + y*math.cos(a)-z*math.sin(a),
                     P["frame_base_z"] + y*math.sin(a)+z*math.cos(a)])


def ring(inner_d=None, depth=None):
    inner_d = P["echo_diameter"]+P["diametral_clearance"] if inner_d is None else inner_d
    depth = P["ring_depth"] if depth is None else depth
    ri = inner_d/2
    ro = ri+P["ring_wall"]
    tube = subtract(cylinder(depth+0.3, ro), cylinder(depth+2, ri, at=(0, 0, -1)))
    # Three narrow stops bear on the upper rim. Keep the centre open.
    # Their underside is at `depth`, so the collar hangs down around the device.
    stops = []
    rstop = P["echo_diameter"]/2-P["stop_overlap"]
    for angle in (30, 150, 270):
        stop = intersect(box((ro-rstop+1, 8, 2), (rstop, -4, depth)),
                         cylinder(2, ro, at=(0, 0, depth))).rotate((0, 0, angle))
        stops.append(stop)
    return union(tube, *stops)


def frame():
    """U-shaped cradle with a flat, ventilated floor; no pins or raised pads.

    Recess is exactly 5 mm from floor to wall rim. Two bottom retaining lips
    overlap the PCB side edges by 0.8 mm. Long side windows clear connectors.
    """
    t = P["frame_thickness"]
    bw, bl, gap, wall = (P[k] for k in ("board_width", "board_length", "board_clearance", "tray_wall"))
    iw = bw+gap
    ow = iw+2*wall
    ybot, ytop = -gap/2-wall, bl+gap/2
    seat = t
    rim = seat+P["tray_depth"]
    outer = rounded_rect(ow, ytop-ybot, t, 2.5, (-ow/2, ybot, 0))
    openings = [rounded_rect(bw-15, 13, t+2, 3, (-(bw-15)/2, y, -1))
                for y in (12, 34, 56)]
    sd_notch = box((21, 10, rim+2), (-10.5, ybot-1, -1))
    base = subtract(outer, *openings, sd_notch)
    sides = []
    lips = []
    for sign in (-1, 1):
        x = iw/2 if sign > 0 else -ow/2
        side = box((wall, ytop-ybot, rim-t+0.2), (x, ybot, t-0.2))
        # Leave 7 mm at the lower end; free the long edges for HDMI/power/GPIO.
        window = box((wall+2, 61, rim+2), (x-1, 7, t-0.3))
        sides.append(subtract(side, window))
        # Lips stop forward escape at the lower PCB corners. Underside is 3.2
        # mm above the floor, allowing a 1.6 mm PCB plus insertion clearance.
        lip_w = wall+gap/2+P["retaining_lip_overlap"]
        lx = bw/2-P["retaining_lip_overlap"] if sign > 0 else -ow/2
        lips.append(box((lip_w, 4.5, P["tray_depth"]-3.2), (lx, 0.5, seat+3.2)))
    bottom = subtract(box((ow, wall, rim-t+0.2), (-ow/2, ybot, t-0.2)), sd_notch)
    return world(union(base, bottom, *sides, *lips))


def body():
    ro = (P["echo_diameter"]+P["diametral_clearance"])/2+P["ring_wall"]
    foot_x = ro-2
    rail_x = P["hole_pitch_x"]/2+5
    arms = []
    for sign in (-1, 1):
        # Tapered ribs stay behind the PCB, meeting the frame at its outer rails.
        foot = rounded_rect(7, 12, 9, 2, (sign*foot_x-3.5, -6, 0))
        low = world(box((5, 9, 4), (sign*rail_x-2.5, -1, -1)))
        high = world(box((5, 9, 4), (sign*rail_x-2.5, 40, -1)))
        arms.extend([hull(foot, low), hull(foot, high)])
    raw = union(ring(), frame(), *arms)
    # No support foot is allowed to intrude into the Echo's cylindrical volume.
    # Extend clearance above the rim except for the three intended stop pads.
    clearance = cylinder(P["ring_depth"]+1.001,
                         (P["echo_diameter"]+P["diametral_clearance"])/2,
                         at=(0, 0, -1))
    return subtract(raw, clearance)


def mesh(s):
    m = s.solid.to_mesh()
    result = trimesh.Trimesh(np.asarray(m.vert_properties[:, :3]),
                            np.asarray(m.tri_verts), process=True)
    result.remove_unreferenced_vertices()
    return result


def export_3mf(name, m):
    ns = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    ET.register_namespace("", ns)
    root = ET.Element(f"{{{ns}}}model", {"unit": "millimeter", "{http://www.w3.org/XML/1998/namespace}lang": "de-DE"})
    meta = ET.SubElement(root, f"{{{ns}}}metadata", {"name": "Title"})
    meta.text = "EchoPi Schale v3 — ohne Stifte und Noppen, 5 mm Vertiefung"
    res = ET.SubElement(root, f"{{{ns}}}resources")
    ob = ET.SubElement(res, f"{{{ns}}}object", {"id": "1", "type": "model", "name": name})
    me = ET.SubElement(ob, f"{{{ns}}}mesh")
    vs = ET.SubElement(me, f"{{{ns}}}vertices")
    for v in m.vertices:
        ET.SubElement(vs, f"{{{ns}}}vertex", dict(zip(("x", "y", "z"), (f"{c:.6f}" for c in v))))
    ts = ET.SubElement(me, f"{{{ns}}}triangles")
    for f in m.faces:
        ET.SubElement(ts, f"{{{ns}}}triangle", dict(zip(("v1", "v2", "v3"), map(str, f))))
    build = ET.SubElement(root, f"{{{ns}}}build")
    ET.SubElement(build, f"{{{ns}}}item", {"objectid": "1"})
    with zipfile.ZipFile(OUT / (name+".3mf"), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", ET.tostring(root, encoding="utf-8", xml_declaration=True))


def save(name, shape):
    m = mesh(shape)
    m.export(OUT / (name+".stl"))
    (OUT / (name+".scad")).write_text(
        "// EchoPi Schale v3 ohne Noppen — mm; generated from design/build.py and parameters.json\n"
        "// Export of the exact CSG geometry. Change parameters.json and rebuild for parametric editing.\n"
        "// Prototyp: Passform am Gerät noch nicht geprüft.\n" + shape.code + "\n")
    reloaded = trimesh.load(OUT / (name+".stl"), force="mesh", process=True)
    info = {"watertight": bool(reloaded.is_watertight),
            "consistent_winding": bool(reloaded.is_winding_consistent),
            "positive_volume": bool(reloaded.volume > 0),
            "connected_bodies": len(reloaded.split()),
            "bounds_mm": reloaded.bounds.round(3).tolist(),
            "size_mm": reloaded.extents.round(3).tolist(),
            "solid_volume_cm3": round(reloaded.volume/1000, 3),
            "triangles": len(reloaded.faces),
            "manifold_status": str(shape.solid.status())}
    assert info["watertight"] and info["consistent_winding"] and info["positive_volume"]
    assert info["connected_bodies"] == 1, (name, info)
    return m, info


def references():
    # Simplified envelopes for illustration, NOT verified device models.
    echo = cylinder(P["echo_height"], P["echo_diameter"]/2,
                    at=(0, 0, P["ring_depth"]-P["echo_height"]))
    pcb_z = P["frame_thickness"]
    pcb = box((P["board_width"], P["board_length"], 1.6), (-P["board_width"]/2, 0, pcb_z))
    bores = [cylinder(3, 1.375, at=(x, y, pcb_z-0.5), segments=32)
             for x in (-P["hole_pitch_x"]/2, P["hole_pitch_x"]/2)
             for y in (P["first_hole_y"], P["first_hole_y"]+P["hole_pitch_y"])]
    pcb = world(subtract(pcb, *bores))
    display = world(box((P["display_preview_width"], P["display_preview_length"], 3),
                        (-P["display_preview_width"]/2, -2, P["display_preview_front_z"])))
    glass = world(box((P["display_preview_width"]-6, P["display_preview_length"]-9, 0.6),
                      (-P["display_preview_width"]/2+3, 2.5, P["display_preview_front_z"]+3)))
    # Approximate connector envelopes: USB/LAN at the board's upper end.
    ports = world(union(*(box((13, 19, 15), (x, 67, pcb_z+1.6)) for x in (-26, -9, 8))))
    return [("Echo Dot · Referenz", echo, "#343a42"),
            ("Raspberry Pi · Referenz", pcb, "#33835b"),
            ("USB/LAN · schematisch", ports, "#a4a9ae"),
            ("Display · Platzhalter", display, "#20262d"),
            ("Glas · Platzhalter", glass, "#587887")]


def render(main, refs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    from matplotlib.colors import LightSource
    fig = plt.figure(figsize=(16, 10), dpi=150, facecolor="#f1f3f5")
    fig.text(0.055, 0.945, "ECHO / PI", fontsize=28, weight="bold", color="#172b36")
    fig.text(0.055, 0.907, "5 mm SCHALE  /  OHNE STIFTE UND NOPPEN", fontsize=12, color="#267f91")
    fig.text(0.945, 0.938, "V3  /  PROTOTYP", ha="right", fontsize=11, color="#60707c")
    fig.text(0.945, 0.908, "Passform noch unbestätigt", ha="right", fontsize=11, color="#9e5e2d")
    positions = [(0.01, 0.15, 0.5, 0.72), (0.50, 0.15, 0.25, 0.72), (0.75, 0.15, 0.24, 0.72)]
    configs = [(23, -65, True), (28, -65, False), (0, 0, True)]
    for i, (pos, conf) in enumerate(zip(positions, configs)):
        ax = fig.add_axes(pos, projection="3d", facecolor="#f1f3f5", computed_zorder=True)
        ax.set_proj_type("ortho")
        items = [(main, "#24a3b4")]
        if conf[2]:
            items += [(mesh(s), color) for _, s, color in refs]
        for m, color in items:
            poly = Poly3DCollection(m.triangles, facecolors=color, linewidths=0,
                                    shade=True, lightsource=LightSource(azdeg=225, altdeg=45))
            ax.add_collection3d(poly)
        ax.set(xlim=(-55, 55), ylim=(-55, 55), zlim=(-27, 128))
        ax.set_box_aspect((110, 110, 155))
        ax.view_init(elev=conf[0], azim=conf[1])
        ax.set_axis_off()
    for x, label, sub in [(0.22, "AUF DEM ECHO DOT", "Pi und Display nur schematisch"),
                          (0.625, "OFFENE SCHALE", "Ebene Bodenstege · 5 mm Vertiefung"),
                          (0.875, "SEITENANSICHT", "25° nach hinten geneigt")]:
        fig.text(x, 0.15, label, ha="center", fontsize=11, weight="bold", color="#172b36")
        fig.text(x, 0.124, sub, ha="center", fontsize=9, color="#60707c")
    fig.text(0.055, 0.06, "Innen 61 × 90 mm     /     2,5 mm Platz je Seite     /     5 mm Vertiefung     /     Ohne Schrauben", fontsize=11, color="#172b36")
    fig.text(0.055, 0.032, "Vor dem Hauptdruck: Testring und separate Probeschale. Elektronik nur schematisch. Tiefe ab den ebenen Bodenstegen.", fontsize=9, color="#60707c")
    fig.savefig(REVIEW / "EchoPi_Vorschau.png", facecolor=fig.get_facecolor())
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    REVIEW.mkdir(exist_ok=True)
    assert 55 <= P["tilt_degrees"] <= 80, "Winkel außerhalb des Entwurfsbereichs"
    assert P["tray_depth"] > 3.2
    assert P["diametral_clearance"] > 0
    solid = body()
    main_mesh, info = save("EchoPi_Schale_5mm_v3_ohne_Noppen", solid)
    export_3mf("EchoPi_Schale_5mm_v3_ohne_Noppen", main_mesh)
    report = {"status": P["status"], "parts": {"EchoPi_Schale_5mm_v3_ohne_Noppen": info}}
    flat = frame().move((0, -P["frame_base_y"], -P["frame_base_z"])).rotate((-P["tilt_degrees"], 0, 0))
    _, info = save("Probeschale_5mm_flach", flat)
    report["parts"]["Probeschale_5mm_flach"] = info
    for delta in (-0.4, 0, 0.4):
        d = P["echo_diameter"]+P["diametral_clearance"]+delta
        _, info = save(f"Testring_ID{d:.1f}mm", ring(d, 3))
        report["parts"][f"Testring_ID{d:.1f}mm"] = info
    refs = references()
    echo = refs[0][1].solid
    report["echo_envelope_intersection_mm3"] = round((solid.solid ^ echo).volume(), 6)
    # Nominal bare PCB only; underside components are not part of this envelope.
    pcb_clear = refs[1][1]
    report["pcb_envelope_intersection_mm3"] = round((solid.solid ^ pcb_clear.solid).volume(), 6)
    display_envelope = refs[3][1]
    report["display_placeholder_intersection_mm3"] = round((solid.solid ^ display_envelope.solid).volume(), 6)
    assert report["echo_envelope_intersection_mm3"] < 0.01
    assert report["pcb_envelope_intersection_mm3"] < 0.01
    assert report["display_placeholder_intersection_mm3"] < 0.01
    report["tray_inner_width_mm"] = P["board_width"]+P["board_clearance"]
    report["tray_inner_length_mm"] = P["board_length"]+P["board_clearance"]
    report["clearance_per_side_mm"] = P["board_clearance"]/2
    report["tray_recess_above_pcb_seat_mm"] = P["tray_depth"]
    report["raised_pads"] = 0
    report["locating_pins"] = 0
    report["not_verified"] = ["physical fit", "underside components and solder joints", "actual display and connector geometry", "printer-specific slicing", "load/heat/acoustic test"]
    (REVIEW / "mesh_check.json").write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n")
    render(main_mesh, refs)
    scene = trimesh.Scene()
    for name, sh, col in [("Druckteil", solid, "#24a3b4"), *refs]:
        m = mesh(sh)
        m.visual.face_colors = [int(col[i:i+2], 16) for i in (1, 3, 5)]+[255]
        scene.add_geometry(m, node_name=name)
    scene.export(REVIEW / "EchoPi_Ansicht.glb")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
