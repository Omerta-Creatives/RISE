#!/usr/bin/env python3
"""
Procedural Blender 4.5 LTS Nigerian Hero Vehicle Fleet Pipeline for Rise: Hustle or Die Trying.
Generates 10 multi-material, beveled 3D .glb vehicles with real spinning wheel child nodes
(wheel-fl, wheel-fr, wheel-rl, wheel-rr / wheel-f, wheel-r), CarPaint livery compatibility,
Lightbar emergency siren nodes for Law.cs pursuits, interior cabins, and Nigerian street details:

  1. Models/Vehicles/lagos_danfo_t3.glb         (VW T3 Lagos Yellow Danfo w/ black stripes, bullbar & roof rack)
  2. Models/Vehicles/lagos_keke_napep.glb       (Bajaj RE / TVS King Yellow Keke Napep tricycle w/ black canopy)
  3. Models/Vehicles/lagos_okada_boxer.glb      (Bajaj Boxer BM100 commercial Okada motorcycle w/ spoked wheels)
  4. Models/Vehicles/lamata_brt_bus.glb         (12m LAMATA Royal-Blue MarcoPolo/Yutong BRT high-capacity coach)
  5. Models/Vehicles/lagos_korope_minibus.glb   (Suzuki Every / Carry Lagos Yellow "Korope" micro-minibus)
  6. Models/Vehicles/lagos_molue_bus.glb        (Classic Mercedes-911 bull-nose Lagos "Molue" mass-transit bus)
  7. Models/Vehicles/npf_hilux_patrol.glb       (Nigeria Police Force / RRS Tactical Double-Cab Hilux w/ Lightbar)
  8. Models/Vehicles/lawma_compactor_truck.glb  (LAWMA Vivid-Orange hydraulic rear-loader waste compactor truck)
  9. Models/Vehicles/nnpc_fuel_tanker.glb       (NNPC Green-White-Green 33,000L articulated petroleum tanker)
 10. Models/Vehicles/lasambus_ambulance.glb     (LASAMBUS High-Roof Emergency Sprinter Ambulance w/ Lightbar)

Coordinate Mapping (Blender -> glTF export_yup=True -> Unity glTFast):
  - Z = 0.0 at tyre road contact patch (+Z -> Unity +Y up)
  - -Y is Front Bumper / Headlights (-Y -> Unity +Z forward)
  - +X is Left / Driver side (+X -> Unity -X left)
  - -X is Right / Kerb / Passenger Door side (-X -> Unity +X right)
"""

import math
import os
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VEH_DIR = os.path.join(ROOT_DIR, "unity", "Assets", "Rise", "Resources", "Models", "Vehicles")
os.makedirs(VEH_DIR, exist_ok=True)


# ==============================================================================
# 1. PBR MATERIAL & GEOMETRY SCULPTING PRIMITIVES
# ==============================================================================

def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block_list in (bpy.data.meshes, bpy.data.materials, bpy.data.curves):
        for block in list(block_list):
            if block.users == 0:
                block_list.remove(block)


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgba(hex_str: str, alpha: float = 1.0):
    h = hex_str.lstrip("#")
    return (
        srgb_to_linear(int(h[0:2], 16) / 255.0),
        srgb_to_linear(int(h[2:4], 16) / 255.0),
        srgb_to_linear(int(h[4:6], 16) / 255.0),
        alpha,
    )


def make_mat(name: str, hex_col: str, roughness: float = 0.35, metallic: float = 0.15, emission_hex: str = None, emission_strength: float = 0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = hex_rgba(hex_col)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission_hex and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = hex_rgba(emission_hex)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def common_vehicle_palette(paint_hex: str, paint_rough: float = 0.22, paint_metal: float = 0.28):
    return {
        "paint": make_mat("CarPaint", paint_hex, roughness=paint_rough, metallic=paint_metal),
        "black": make_mat("TrimBlack", "#15171c", roughness=0.58, metallic=0.12),
        "dark_metal": make_mat("ChassisGunmetal", "#252a32", roughness=0.45, metallic=0.72),
        "chrome": make_mat("ChromeSteel", "#dce2ea", roughness=0.14, metallic=0.92),
        "glass": make_mat("CabinGlass", "#14202e", roughness=0.06, metallic=0.42),
        "rubber": make_mat("TyreRubber", "#141518", roughness=0.80, metallic=0.02),
        "rim": make_mat("AlloyRim", "#cfd6df", roughness=0.24, metallic=0.86),
        "headlamp": make_mat("HeadlampGlow", "#fffbeb", roughness=0.10, emission_hex="#fff4cc", emission_strength=2.4),
        "taillamp": make_mat("TaillampRuby", "#dc2626", roughness=0.15, emission_hex="#ef4444", emission_strength=2.0),
        "amber": make_mat("SignalAmber", "#f59e0b", roughness=0.18, emission_hex="#fbbf24", emission_strength=1.8),
        "plate": make_mat("NaijaPlateYellow", "#facc15", roughness=0.42, metallic=0.10),
        "seat": make_mat("CabinUpholstery", "#3b281e", roughness=0.68, metallic=0.0),
    }


def add_box(name: str, center, size, mat, bevel: float = 0.025, segments: int = 2, rot=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0.0005:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segments, profile=0.5, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = bevel > 0.004
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def add_cyl(name: str, center, r1: float, r2: float, depth: float, mat, verts: int = 18, rot=(0.0, 0.0, 0.0), smooth: bool = True):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts, radius1=r1, radius2=r2, depth=depth)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = smooth and abs(p.normal.z) < 0.85
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def add_loft_shell(name: str, sections, mat, bevel: float = 0.03, smooth: bool = True):
    """
    Lofts an automotive body shell along Y from cross-section slices:
    each slice is (y, half_width_bottom, half_width_top, z_bottom, z_top, crown=0.04).
    Produces sleek raked windscreens, tapered noses, and crowned roofs!
    """
    bm = bmesh.new()
    rings = []
    for (y, hwb, hwt, zb, zt, crown) in sections:
        # 6-point octagonal-ish cross section (bottom-left, mid-left, top-left, crown-top, top-right, mid-right, bottom-right, under-center)
        zm = zb + (zt - zb) * 0.48
        hwm = max(hwb, hwt) * 1.03
        pts = [
            (-hwb * 0.92, y, zb),
            (-hwm, y, zm),
            (-hwt, y, zt),
            (0.0, y, zt + crown),
            (hwt, y, zt),
            (hwm, y, zm),
            (hwb * 0.92, y, zb),
            (0.0, y, zb),
        ]
        rings.append([bm.verts.new(p) for p in pts])

    n_pts = len(rings[0])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(n_pts):
            jn = (j + 1) % n_pts
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.smooth = smooth

    # Cap front (rings[0]) and rear (rings[-1])
    f_front = bm.faces.new(list(reversed(rings[0])))
    f_front.smooth = False
    f_rear = bm.faces.new(rings[-1])
    f_rear.smooth = False

    if bevel > 0.001:
        boundary_edges = [e for e in bm.edges if not e.is_manifold]
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, profile=0.5, affect="EDGES")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = smooth
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def add_wheel(name: str, center, radius: float, width: float, mat_rubber, mat_rim, spoked: bool = False):
    """
    Creates a multi-material wheel (TyreRubber + AlloyRim spokes/hubcap) whose mesh
    is centered at (0,0,0) with axle along X and Object rotation_euler == (0,0,0).
    Unity's VehicleBodies.Spin(w, deg) rotates around local +X, spinning it cleanly!
    """
    bm = bmesh.new()
    rot_x_axle = Matrix.Rotation(math.pi * 0.5, 3, "Y")

    # 1. Outer rubber tyre cylinder (material 0)
    res_t = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=22, radius1=radius, radius2=radius, depth=width)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(0.035, width * 0.16), segments=2, profile=0.5, affect="EDGES")
    for v in bm.verts:
        v.co = rot_x_axle @ v.co
    for f in bm.faces:
        f.material_index = 0
        f.smooth = abs(f.normal.x) < 0.75

    # 2. Rim dish + center hub + 5 spokes (material 1) so rotation is visually unmistakable!
    rim_r = radius * (0.72 if spoked else 0.60)
    bm_rim = bmesh.new()
    bmesh.ops.create_cone(
        bm_rim,
        cap_ends=True,
        cap_tris=False,
        segments=18,
        radius1=rim_r,
        radius2=rim_r,
        depth=width * (0.55 if spoked else 1.03),
    )
    for v in bm_rim.verts:
        v.co = rot_x_axle @ v.co

    # Add 5 radial spokes on both outer faces so spinning wheels flash clearly
    n_spokes = 8 if spoked else 5
    spoke_thick = radius * (0.06 if spoked else 0.13)
    for s in range(n_spokes):
        ang = (s / n_spokes) * math.tau
        bm_sp = bmesh.new()
        bmesh.ops.create_cube(bm_sp, size=1.0)
        bmesh.ops.scale(bm_sp, vec=(width * 1.08, spoke_thick, rim_r * 1.82), verts=bm_sp.verts)
        rot_sp = Matrix.Rotation(ang, 3, "X")
        for v in bm_sp.verts:
            v.co = rot_sp @ v.co
        for f in bm_sp.faces:
            f.material_index = 1
        me_tmp = bpy.data.meshes.new("_tmp_sp")
        bm_sp.to_mesh(me_tmp)
        bm_sp.free()
        bm_rim.from_mesh(me_tmp)
        bpy.data.meshes.remove(me_tmp)

    for f in bm_rim.faces:
        f.material_index = 1
        f.smooth = False

    me_rim = bpy.data.meshes.new("_tmp_rim")
    bm_rim.to_mesh(me_rim)
    bm_rim.free()
    bm.from_mesh(me_rim)
    bpy.data.meshes.remove(me_rim)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.data.materials.append(mat_rubber)
    obj.data.materials.append(mat_rim)
    bpy.context.collection.objects.link(obj)
    return obj


def add_four_wheels(half_track: float, front_y: float, rear_y: float, radius: float, width: float, pal):
    # +X is Left (fl/rl), -X is Right (fr/rr); -Y is Front, +Y is Rear
    add_wheel("wheel-fl", (half_track, front_y, radius), radius, width, pal["rubber"], pal["rim"])
    add_wheel("wheel-fr", (-half_track, front_y, radius), radius, width, pal["rubber"], pal["rim"])
    add_wheel("wheel-rl", (half_track, rear_y, radius), radius, width, pal["rubber"], pal["rim"])
    add_wheel("wheel-rr", (-half_track, rear_y, radius), radius, width, pal["rubber"], pal["rim"])


def add_plates_and_mirrors(half_w: float, half_l: float, bumper_z: float, mirror_y: float, mirror_z: float, pal):
    # Nigerian commercial/official yellow front & rear plates
    add_box("PlateFront", (0.0, -half_l - 0.02, bumper_z), (0.38, 0.03, 0.11), pal["plate"], bevel=0.005)
    add_box("PlateRear", (0.0, half_l + 0.02, bumper_z), (0.38, 0.03, 0.11), pal["plate"], bevel=0.005)
    # Wing mirrors
    for sx in (-1.0, 1.0):
        add_box(f"MirrorArm_{sx}", (sx * (half_w + 0.06), mirror_y, mirror_z), (0.14, 0.04, 0.04), pal["black"], bevel=0.006)
        add_box(f"MirrorHead_{sx}", (sx * (half_w + 0.12), mirror_y + 0.02, mirror_z + 0.02), (0.06, 0.10, 0.18), pal["black"], bevel=0.012)


def export_vehicle_glb(filename: str) -> str:
    out_path = os.path.join(VEH_DIR, filename)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    kb = os.path.getsize(out_path) / 1024.0
    print(f"[vehicles] Exported GLB: Models/Vehicles/{filename} ({kb:.1f} KB)")
    return out_path


# ==============================================================================
# 2. TEN BESPOKE NIGERIAN HERO VEHICLES
# ==============================================================================

def build_lagos_danfo_t3():
    """1. Iconic VW T3 Transporter 'Lagos Danfo' — Danfo Yellow, twin black stripes, bullbar & loaded roof rack."""
    clear_scene()
    pal = common_vehicle_palette("#f5c518", paint_rough=0.26, paint_metal=0.20)
    mat_stripe = make_mat("DanfoBlackStripe", "#111317", roughness=0.50, metallic=0.10)
    mat_sack = make_mat("MarketTarpBlue", "#1d4ed8", roughness=0.68)
    mat_carton = make_mat("MarketCarton", "#b47b44", roughness=0.78)
    mat_jerry = make_mat("FuelJerrycan", "#eab308", roughness=0.42)

    # Lofted VW T3 wedged body shell (L=5.10m, W=1.96m, H=2.04m)
    sections = [
        (-2.52, 0.88, 0.84, 0.34, 1.18, 0.02),  # Lower slanted nose chin
        (-2.36, 0.95, 0.90, 0.32, 1.30, 0.03),  # Beltline crease below windscreen
        (-1.92, 0.96, 0.88, 0.30, 1.98, 0.06),  # Raked windscreen header
        (0.00, 0.97, 0.90, 0.30, 2.00, 0.06),   # Mid passenger cabin
        (2.15, 0.96, 0.89, 0.32, 1.98, 0.05),   # Rear D-pillar
        (2.50, 0.92, 0.85, 0.36, 1.88, 0.03),   # Tailgate panel
    ]
    add_loft_shell("DanfoBodyShell", sections, pal["paint"], bevel=0.025)

    # Signature Lagos Danfo Twin Matte-Black Waist Stripes wrapping front, sides & rear
    add_box("BlackStripeUpper", (0.0, -0.01, 1.08), (2.03, 5.08, 0.15), mat_stripe, bevel=0.008)
    add_box("BlackStripeLower", (0.0, -0.01, 0.84), (2.03, 5.08, 0.08), mat_stripe, bevel=0.006)

    # Front raked windscreen (-rx slopes top toward +Y!), rear window & side passenger windows
    add_box("WindscreenFront", (0.0, -2.17, 1.65), (1.72, 0.06, 0.78), pal["glass"], bevel=0.01, rot=(-0.58, 0, 0))
    add_box("RearWindow", (0.0, 2.50, 1.58), (1.56, 0.06, 0.54), pal["glass"], bevel=0.01, rot=(0.18, 0, 0))
    for wy in (-1.35, -0.38, 0.58, 1.54):
        # Left (+X) continuous windows
        add_box(f"WindowL_{wy:.2f}", (0.99, wy, 1.56), (0.06, 0.82, 0.52), pal["glass"], bevel=0.008)
        # Right (-X) windows + recessed open conductor doorway at wy == -0.38
        if abs(wy + 0.38) < 0.1:
            add_box("SlidingDoorWell", (-0.90, wy, 1.12), (0.18, 0.92, 1.48), pal["black"], bevel=0.01)
            add_cyl("ConductorGrabPole", (-0.92, wy - 0.40, 1.15), 0.018, 0.018, 1.42, pal["chrome"], verts=10)
        else:
            add_box(f"WindowR_{wy:.2f}", (-0.99, wy, 1.56), (0.06, 0.82, 0.52), pal["glass"], bevel=0.008)

    # Interior dashboard, steering wheel (+X driver) & 3 passenger bench rows
    add_box("CabinDash", (0.0, -1.88, 1.08), (1.68, 0.36, 0.24), pal["black"], bevel=0.02)
    add_cyl("SteeringWheel", (0.44, -1.72, 1.24), 0.19, 0.19, 0.03, pal["black"], verts=16, rot=(-0.65, 0, 0))
    for by in (-0.95, 0.15, 1.15):
        add_box(f"BenchSeat_{by:.2f}", (0.08, by, 0.68), (1.52, 0.46, 0.14), pal["seat"], bevel=0.02)
        add_box(f"BenchBack_{by:.2f}", (0.08, by + 0.20, 0.96), (1.52, 0.10, 0.44), pal["seat"], bevel=0.02)

    # VW T3 Black Radiator Grille, Round Twin Headlamps, Heavy Front Bullbar & Bumpers (proud of -2.52 nose!)
    add_box("FrontGrille", (0.0, -2.53, 0.94), (1.74, 0.06, 0.28), pal["black"], bevel=0.01)
    add_box("LowerGrille", (0.0, -2.53, 0.58), (1.38, 0.06, 0.14), pal["black"], bevel=0.01)
    for sx in (-1.0, 1.0):
        add_cyl(f"Headlamp_{sx}", (sx * 0.64, -2.56, 0.94), 0.115, 0.115, 0.05, pal["headlamp"], verts=16, rot=(math.pi * 0.5, 0, 0))
        add_box(f"TurnFront_{sx}", (sx * 0.83, -2.55, 0.94), (0.11, 0.05, 0.13), pal["amber"], bevel=0.01)
        add_box(f"Taillamp_{sx}", (sx * 0.78, 2.52, 0.98), (0.16, 0.06, 0.32), pal["taillamp"], bevel=0.01)
        add_box(f"BullbarUpright_{sx}", (sx * 0.52, -2.64, 0.68), (0.06, 0.08, 0.68), pal["black"], bevel=0.015)

    add_box("BumperFront", (0.0, -2.58, 0.38), (1.96, 0.16, 0.16), pal["black"], bevel=0.025)
    add_box("BullbarCross", (0.0, -2.64, 0.88), (1.38, 0.06, 0.06), pal["black"], bevel=0.015)
    add_box("BumperRear", (0.0, 2.54, 0.38), (1.94, 0.16, 0.16), pal["black"], bevel=0.025)

    # Galvanized Rooftop Luggage Rack + Lagos Market Cargo
    for sx in (-0.82, 0.82):
        add_cyl(f"RackRail_{sx}", (sx, 0.25, 2.12), 0.022, 0.022, 3.35, pal["chrome"], verts=10, rot=(math.pi * 0.5, 0, 0))
    for ry in (-1.35, -0.25, 0.85, 1.85):
        add_cyl(f"RackCross_{ry}", (0.0, ry, 2.09), 0.018, 0.018, 1.68, pal["chrome"], verts=10, rot=(0, math.pi * 0.5, 0))
    add_box("RoofMarketSack", (-0.28, 0.15, 2.26), (0.76, 0.95, 0.34), mat_sack, bevel=0.08)
    add_box("RoofCarton", (0.38, 0.85, 2.24), (0.56, 0.62, 0.32), mat_carton, bevel=0.02, rot=(0, 0, 0.12))
    add_box("RoofJerrycan", (0.42, -0.55, 2.26), (0.26, 0.34, 0.38), mat_jerry, bevel=0.03)

    add_plates_and_mirrors(0.96, 2.58, 0.38, -1.85, 1.48, pal)
    add_four_wheels(0.86, -1.52, 1.48, 0.36, 0.22, pal)
    return export_vehicle_glb("lagos_danfo_t3.glb")


def build_lagos_keke_napep():
    """2. Bajaj RE / TVS King 'Keke Napep' — Curved yellow front cowl, black tarpaulin canopy & 3 spinning wheels."""
    clear_scene()
    pal = common_vehicle_palette("#f5c518", paint_rough=0.25, paint_metal=0.22)
    mat_canopy = make_mat("KekeCanopyBlack", "#16181d", roughness=0.72, metallic=0.05)
    mat_green = make_mat("NaijaAccentGreen", "#008751", roughness=0.40)

    # Curved Yellow Front Cowl & Lower Passenger Tub (L=2.76m, W=1.36m, H=1.74m)
    cowl_sec = [
        (-1.26, 0.34, 0.30, 0.32, 0.86, 0.04),
        (-0.92, 0.58, 0.52, 0.26, 1.02, 0.05),
        (-0.55, 0.64, 0.60, 0.24, 0.96, 0.02),
    ]
    add_loft_shell("KekeFrontCowl", cowl_sec, pal["paint"], bevel=0.025)

    # Rear Passenger Tub + Side Safety Half-Panels + Rear Engine Bay
    add_box("ChassisFloor", (0.0, 0.12, 0.25), (1.28, 2.05, 0.10), pal["dark_metal"], bevel=0.015)
    add_box("RearBodyTub", (0.0, 0.78, 0.56), (1.34, 1.18, 0.64), pal["paint"], bevel=0.03)
    add_box("GreenTrimBand", (0.0, 0.78, 0.56), (1.36, 1.19, 0.10), mat_green, bevel=0.008)
    for sx in (-1.0, 1.0):
        add_box(f"SideSkirt_{sx}", (sx * 0.64, 0.05, 0.44), (0.07, 1.45, 0.38), pal["paint"], bevel=0.015)
        add_box(f"RearFender_{sx}", (sx * 0.66, 0.78, 0.42), (0.14, 0.64, 0.32), pal["black"], bevel=0.025)

    # Raked Front Windscreen Frame + Glass + Wiper (-rx slopes top backward toward canopy!)
    add_box("WindscreenFrame", (0.0, -0.78, 1.32), (1.08, 0.07, 0.66), pal["paint"], bevel=0.015, rot=(-0.32, 0, 0))
    add_box("WindscreenGlass", (0.0, -0.81, 1.33), (0.94, 0.04, 0.54), pal["glass"], bevel=0.006, rot=(-0.32, 0, 0))
    add_box("WiperBlade", (0.06, -0.84, 1.30), (0.03, 0.03, 0.42), pal["black"], bevel=0.004, rot=(-0.32, 0, 0.28))

    # Waterproof Black Tarpaulin Roof Canopy + Tubular Frame
    canopy_sec = [
        (-0.68, 0.56, 0.52, 1.60, 1.70, 0.05),
        (0.15, 0.66, 0.62, 1.62, 1.73, 0.06),
        (1.18, 0.65, 0.60, 1.56, 1.68, 0.04),
        (1.32, 0.62, 0.56, 0.88, 1.58, 0.02),
    ]
    add_loft_shell("KekeTarpaulinCanopy", canopy_sec, mat_canopy, bevel=0.02)
    for sx in (-0.58, 0.58):
        add_cyl(f"CanopyPostMid_{sx}", (sx, 0.18, 1.12), 0.018, 0.018, 1.02, pal["black"], verts=8)

    # Handlebar, Rider Saddle & Rear 3-Passenger Quilted Bench
    add_cyl("SteeringColumn", (0.0, -0.68, 0.72), 0.026, 0.026, 0.68, pal["dark_metal"], verts=10, rot=(-0.28, 0, 0))
    add_cyl("Handlebar", (0.0, -0.58, 1.02), 0.018, 0.018, 0.66, pal["chrome"], verts=10, rot=(0, math.pi * 0.5, 0))
    add_box("RiderSeat", (0.0, -0.22, 0.56), (0.44, 0.38, 0.14), pal["seat"], bevel=0.03)
    add_box("PaxSeatBench", (0.0, 0.68, 0.58), (1.16, 0.48, 0.16), pal["seat"], bevel=0.03)
    add_box("PaxSeatBack", (0.0, 0.94, 0.88), (1.16, 0.12, 0.46), pal["seat"], bevel=0.03)

    # Front Mudguard, Twin Round Headlamps, Rear Taillamps & Spare Wheel
    add_box("FrontMudguard", (0.0, -1.16, 0.42), (0.28, 0.52, 0.16), pal["paint"], bevel=0.04)
    for sx in (-1.0, 1.0):
        add_cyl(f"Headlamp_{sx}", (sx * 0.32, -1.14, 0.74), 0.078, 0.078, 0.05, pal["headlamp"], verts=14, rot=(math.pi * 0.5, 0, 0))
        add_box(f"TurnLamp_{sx}", (sx * 0.46, -1.06, 0.74), (0.06, 0.05, 0.08), pal["amber"], bevel=0.01)
        add_box(f"Taillamp_{sx}", (sx * 0.52, 1.37, 0.68), (0.14, 0.05, 0.10), pal["taillamp"], bevel=0.01)
    add_cyl("RearSpareTyre", (0.0, 1.40, 0.68), 0.24, 0.24, 0.13, pal["rubber"], verts=18, rot=(math.pi * 0.5, 0, 0))

    # 3 Spinning Wheels (1 Front + 2 Rear)
    add_wheel("wheel-f", (0.0, -1.14, 0.25), 0.25, 0.14, pal["rubber"], pal["rim"])
    add_wheel("wheel-rl", (0.60, 0.82, 0.25), 0.25, 0.14, pal["rubber"], pal["rim"])
    add_wheel("wheel-rr", (-0.60, 0.82, 0.25), 0.25, 0.14, pal["rubber"], pal["rim"])
    return export_vehicle_glb("lagos_keke_napep.glb")


def build_lagos_okada_boxer():
    """3. Bajaj Boxer BM100 Commercial 'Okada' — Crimson fuel tank, chrome forks, long two-up seat & spoked wheels."""
    clear_scene()
    pal = common_vehicle_palette("#dc2626", paint_rough=0.18, paint_metal=0.45)

    # Tubular Cradle Frame + Finned Single-Cylinder 4-Stroke Engine + Chrome Exhaust
    add_cyl("BackboneTube", (0.0, -0.05, 0.72), 0.028, 0.028, 1.05, pal["black"], verts=10, rot=(math.pi * 0.44, 0, 0))
    add_box("EngineCrankcase", (0.0, -0.10, 0.38), (0.24, 0.30, 0.24), pal["dark_metal"], bevel=0.03)
    add_box("CylinderHeadFins", (0.0, -0.18, 0.54), (0.18, 0.20, 0.18), pal["chrome"], bevel=0.02, rot=(0.25, 0, 0))
    add_cyl("ExhaustHeader", (-0.13, -0.28, 0.34), 0.022, 0.022, 0.42, pal["chrome"], verts=10, rot=(0.55, 0, 0))
    add_cyl("ExhaustMuffler", (-0.15, 0.38, 0.32), 0.048, 0.036, 0.92, pal["chrome"], verts=14, rot=(math.pi * 0.47, 0, 0))

    # Sculpted Teardrop Fuel Tank (CarPaint) + Side Battery Covers
    add_box("FuelTank", (0.0, -0.26, 0.82), (0.34, 0.56, 0.24), pal["paint"], bevel=0.08, rot=(-0.10, 0, 0))
    add_cyl("FuelCap", (0.0, -0.32, 0.95), 0.04, 0.04, 0.03, pal["chrome"], verts=12)
    add_box("SideCover", (0.0, 0.12, 0.64), (0.28, 0.32, 0.18), pal["paint"], bevel=0.03)

    # Long Two-Up Commercial Okada Saddle + Rear Steel Carrier Rack
    add_box("TwoUpSaddle", (0.0, 0.36, 0.77), (0.29, 0.78, 0.13), pal["seat"], bevel=0.045)
    add_box("RearParcelRack", (0.0, 0.86, 0.80), (0.32, 0.28, 0.04), pal["chrome"], bevel=0.01)
    add_box("TaillampBoxer", (0.0, 0.96, 0.72), (0.14, 0.06, 0.09), pal["taillamp"], bevel=0.01)

    # Telescopic Chrome Front Forks + Round Chrome Headlamp + Speedometer Dials + Wide Handlebars
    for sx in (-0.10, 0.10):
        add_cyl(f"FrontFork_{sx}", (sx, -0.64, 0.62), 0.022, 0.018, 0.78, pal["chrome"], verts=12, rot=(-0.40, 0, 0))
        add_cyl(f"RearShock_{sx}", (sx * 1.15, 0.58, 0.52), 0.026, 0.026, 0.38, pal["chrome"], verts=10, rot=(0.30, 0, 0))
    add_cyl("RoundHeadlampBucket", (0.0, -0.68, 0.88), 0.095, 0.080, 0.12, pal["chrome"], verts=16, rot=(math.pi * 0.5, 0, 0))
    add_cyl("HeadlampLens", (0.0, -0.74, 0.88), 0.086, 0.086, 0.02, pal["headlamp"], verts=16, rot=(math.pi * 0.5, 0, 0))
    for sx in (-0.16, 0.16):
        add_cyl(f"TurnSignal_{sx}", (sx, -0.68, 0.86), 0.028, 0.028, 0.05, pal["amber"], verts=10, rot=(0, math.pi * 0.5, 0))
    add_cyl("HandlebarTube", (0.0, -0.50, 1.04), 0.014, 0.014, 0.72, pal["chrome"], verts=10, rot=(0, math.pi * 0.5, 0))
    for sx in (-0.32, 0.32):
        add_cyl(f"HandGrip_{sx}", (sx, -0.49, 1.04), 0.020, 0.020, 0.13, pal["black"], verts=10, rot=(0, math.pi * 0.5, 0))

    # Front & Rear Mudguards + Rear Plate
    add_box("FrontFender", (0.0, -0.76, 0.56), (0.16, 0.44, 0.08), pal["paint"], bevel=0.03, rot=(0.18, 0, 0))
    add_box("RearFender", (0.0, 0.84, 0.58), (0.17, 0.38, 0.10), pal["chrome"], bevel=0.03, rot=(-0.35, 0, 0))
    add_box("BikePlate", (0.0, 1.00, 0.60), (0.18, 0.02, 0.12), pal["plate"], bevel=0.005, rot=(-0.25, 0, 0))

    # 2 Large 17-Inch Spoked Spinning Wheels
    add_wheel("wheel-f", (0.0, -0.76, 0.31), 0.31, 0.095, pal["rubber"], pal["rim"], spoked=True)
    add_wheel("wheel-r", (0.0, 0.68, 0.31), 0.31, 0.110, pal["rubber"], pal["rim"], spoked=True)
    return export_vehicle_glb("lagos_okada_boxer.glb")


def build_lamata_brt_bus():
    """4. 12m LAMATA MarcoPolo / Yutong High-Capacity BRT Bus — Royal blue/white livery, LED header & roof AC pods."""
    clear_scene()
    pal = common_vehicle_palette("#1559b8", paint_rough=0.20, paint_metal=0.30)
    mat_white = make_mat("BrtLowerWhite", "#f1f5f9", roughness=0.26, metallic=0.15)
    mat_red = make_mat("LamataRedRibbon", "#dc2626", roughness=0.30)
    mat_led = make_mat("RouteMatrixAmber", "#f59e0b", roughness=0.15, emission_hex="#fbbf24", emission_strength=2.8)

    # Full 11.8m High-Capacity Coach Shell (W=2.56m, H=3.14m)
    sec = [
        (-5.88, 1.22, 1.16, 0.36, 1.35, 0.04),
        (-5.72, 1.26, 1.22, 0.34, 2.86, 0.08),
        (-5.25, 1.27, 1.24, 0.34, 3.04, 0.10),
        (0.00, 1.27, 1.24, 0.34, 3.06, 0.10),
        (5.45, 1.26, 1.22, 0.36, 3.02, 0.08),
        (5.85, 1.22, 1.18, 0.42, 2.92, 0.05),
    ]
    add_loft_shell("BrtCoachBody", sec, pal["paint"], bevel=0.03)

    # Crisp White Lower Skirt + Red LAMATA Waist Ribbon
    add_box("WhiteLowerSkirt", (0.0, 0.0, 0.76), (2.57, 11.55, 0.72), mat_white, bevel=0.02)
    add_box("LamataRedStripe", (0.0, 0.0, 1.16), (2.58, 11.58, 0.11), mat_red, bevel=0.008)

    # Panoramic Curved Front Windscreen + Glowing Amber Destination Header
    add_box("FrontWindscreen", (0.0, -5.80, 2.02), (2.30, 0.08, 1.26), pal["glass"], bevel=0.015, rot=(-0.10, 0, 0))
    add_box("DestinationHeaderBox", (0.0, -5.68, 2.80), (2.10, 0.12, 0.28), pal["black"], bevel=0.01)
    add_box("DestinationLedMatrix", (0.0, -5.75, 2.80), (1.88, 0.04, 0.19), mat_led, bevel=0.005)
    add_box("RearGlass", (0.0, 5.86, 2.22), (2.15, 0.08, 0.86), pal["glass"], bevel=0.01)

    # Continuous Dark-Tinted Bonded Transit Windows + Right-Side (-X) Twin Pneumatic Doors
    add_box("WindowBandLeft", (1.29, 0.10, 2.12), (0.06, 9.85, 1.12), pal["glass"], bevel=0.01)
    add_box("WindowBandRight", (-1.29, 0.10, 2.12), (0.06, 9.85, 1.12), pal["glass"], bevel=0.01)
    for dy in (-4.35, 0.85):
        add_box(f"PneumaticDoor_{dy}", (-1.22, dy, 1.48), (0.12, 1.28, 2.15), pal["black"], bevel=0.01)
        add_box(f"DoorGlass_{dy}", (-1.24, dy, 1.66), (0.08, 1.08, 1.55), pal["glass"], bevel=0.008)

    # Twin Rooftop White HVAC Air-Conditioning Pods + Rabbit-Ear Transit Mirrors + Lights
    for ay in (-1.95, 2.15):
        add_box(f"RoofHvacPod_{ay}", (0.0, ay, 3.22), (1.72, 2.35, 0.24), mat_white, bevel=0.05)
    for sx in (-1.0, 1.0):
        add_box(f"HeadlampPod_{sx}", (sx * 0.92, -5.88, 0.84), (0.42, 0.08, 0.22), pal["headlamp"], bevel=0.02)
        add_box(f"TaillampVert_{sx}", (sx * 1.04, 5.86, 1.22), (0.18, 0.08, 0.68), pal["taillamp"], bevel=0.015)
        add_box(f"RabbitMirrorArm_{sx}", (sx * 1.26, -5.85, 2.52), (0.28, 0.42, 0.06), pal["black"], bevel=0.01)
        add_box(f"RabbitMirrorHead_{sx}", (sx * 1.40, -6.02, 2.28), (0.10, 0.14, 0.42), pal["black"], bevel=0.02)

    add_box("PlateFront", (0.0, -5.91, 0.54), (0.42, 0.03, 0.12), pal["plate"], bevel=0.005)
    add_box("PlateRear", (0.0, 5.89, 0.62), (0.42, 0.03, 0.12), pal["plate"], bevel=0.005)
    add_four_wheels(1.08, -3.55, 3.35, 0.50, 0.30, pal)
    return export_vehicle_glb("lamata_brt_bus.glb")


def build_lagos_korope_minibus():
    """5. Suzuki Every / Carry 'Korope' Micro-Minibus — Nimble Lagos yellow kei-van w/ black waist stripe."""
    clear_scene()
    pal = common_vehicle_palette("#f5c518", paint_rough=0.24, paint_metal=0.22)
    mat_stripe = make_mat("KoropeBlackBand", "#14161b", roughness=0.52)

    sec = [
        (-1.86, 0.78, 0.74, 0.28, 0.98, 0.03),
        (-1.72, 0.83, 0.80, 0.26, 1.12, 0.03),
        (-1.28, 0.84, 0.78, 0.26, 1.84, 0.06),
        (0.10, 0.84, 0.79, 0.26, 1.86, 0.06),
        (1.68, 0.83, 0.78, 0.28, 1.82, 0.05),
        (1.84, 0.80, 0.75, 0.32, 1.72, 0.03),
    ]
    add_loft_shell("KoropeShell", sec, pal["paint"], bevel=0.025)
    add_box("KoropeBlackBelt", (0.0, 0.0, 0.88), (1.76, 3.68, 0.13), mat_stripe, bevel=0.006)
    add_box("FrontBumperSkirt", (0.0, -1.86, 0.38), (1.68, 0.18, 0.24), pal["black"], bevel=0.03)
    add_box("RearBumperSkirt", (0.0, 1.84, 0.36), (1.66, 0.16, 0.22), pal["black"], bevel=0.025)

    add_box("Windscreen", (0.0, -1.53, 1.50), (1.50, 0.06, 0.78), pal["glass"], bevel=0.01, rot=(-0.56, 0, 0))
    add_box("RearGlass", (0.0, 1.84, 1.46), (1.36, 0.06, 0.50), pal["glass"], bevel=0.01)
    for wy in (-0.78, 0.15, 1.08):
        add_box(f"SideWinL_{wy}", (0.86, wy, 1.46), (0.06, 0.74, 0.48), pal["glass"], bevel=0.008)
        add_box(f"SideWinR_{wy}", (-0.86, wy, 1.46), (0.06, 0.74, 0.48), pal["glass"], bevel=0.008)

    for sx in (-1.0, 1.0):
        add_box(f"Headlamp_{sx}", (sx * 0.56, -1.87, 0.96), (0.28, 0.08, 0.16), pal["headlamp"], bevel=0.015)
        add_box(f"Taillamp_{sx}", (sx * 0.72, 1.86, 1.02), (0.12, 0.06, 0.34), pal["taillamp"], bevel=0.01)
    add_box("HoodIntake", (0.0, -1.88, 0.72), (0.92, 0.06, 0.16), pal["black"], bevel=0.01)

    for ry in (-0.65, 0.75):
        add_cyl(f"RoofBar_{ry}", (0.0, ry, 1.94), 0.018, 0.018, 1.38, pal["black"], verts=10, rot=(0, math.pi * 0.5, 0))

    add_plates_and_mirrors(0.83, 1.88, 0.34, -1.28, 1.34, pal)
    add_four_wheels(0.74, -1.16, 1.12, 0.28, 0.17, pal)
    return export_vehicle_glb("lagos_korope_minibus.glb")


def build_lagos_molue_bus():
    """6. Classic Mercedes-911 Bull-Nose 'Lagos Molue' Coach — Yellow riveted coach, rounded bonnet & roof gallery."""
    clear_scene()
    pal = common_vehicle_palette("#eab308", paint_rough=0.34, paint_metal=0.18)
    mat_red = make_mat("MolueRedStripe", "#b91c1c", roughness=0.42)
    mat_stripe = make_mat("MolueBlackBand", "#14161a", roughness=0.55)

    # Rounded Mercedes-911 Bull-Nose Bonnet (-4.15 .. -2.65)
    bonnet_sec = [
        (-4.12, 0.72, 0.62, 0.48, 1.38, 0.08),
        (-3.65, 0.92, 0.82, 0.46, 1.52, 0.10),
        (-2.75, 1.12, 1.02, 0.46, 1.58, 0.08),
    ]
    add_loft_shell("MolueBullNoseBonnet", bonnet_sec, pal["paint"], bevel=0.04)
    add_box("RadiatorOvalGrille", (0.0, -4.13, 1.04), (1.12, 0.06, 0.46), pal["black"], bevel=0.04)
    add_cyl("StarEmblemRing", (0.0, -4.16, 1.04), 0.11, 0.11, 0.03, pal["chrome"], verts=18, rot=(math.pi * 0.5, 0, 0))
    for sx in (-1.0, 1.0):
        add_box(f"FrontArchFender_{sx}", (sx * 0.98, -3.45, 0.62), (0.38, 1.22, 0.28), mat_stripe, bevel=0.05)
        add_cyl(f"MolueHeadlamp_{sx}", (sx * 0.86, -4.08, 0.82), 0.11, 0.11, 0.06, pal["headlamp"], verts=16, rot=(math.pi * 0.5, 0, 0))

    # Tall Riveted Coach Cabin (-2.75 .. +4.15, W=2.44m, H=2.86m)
    coach_sec = [
        (-2.75, 1.20, 1.16, 0.44, 2.74, 0.10),
        (0.50, 1.22, 1.18, 0.44, 2.78, 0.10),
        (4.12, 1.18, 1.14, 0.48, 2.70, 0.08),
    ]
    add_loft_shell("MolueCoachBody", coach_sec, pal["paint"], bevel=0.03)
    add_box("MolueBlackWaist", (0.0, 0.68, 1.32), (2.46, 6.86, 0.18), mat_stripe, bevel=0.008)
    add_box("MolueRedWaist", (0.0, 0.68, 1.12), (2.46, 6.86, 0.12), mat_red, bevel=0.008)
    add_box("SunVisorHeader", (0.0, -2.84, 2.58), (2.28, 0.26, 0.22), mat_red, bevel=0.02, rot=(0.18, 0, 0))
    add_box("SplitWindscreenL", (0.56, -2.76, 2.08), (0.98, 0.08, 0.68), pal["glass"], bevel=0.01)
    add_box("SplitWindscreenR", (-0.56, -2.76, 2.08), (0.98, 0.08, 0.68), pal["glass"], bevel=0.01)

    for wy in (-1.95, -0.95, 0.05, 1.05, 2.05, 3.05):
        add_box(f"PaxWindowL_{wy}", (1.20, wy, 2.06), (0.08, 0.78, 0.66), pal["glass"], bevel=0.008)
        if abs(wy + 1.95) < 0.1:
            add_box("MolueStepDoor", (-1.12, wy, 1.38), (0.20, 0.88, 1.88), pal["black"], bevel=0.01)
        else:
            add_box(f"PaxWindowR_{wy}", (-1.20, wy, 2.06), (0.08, 0.78, 0.66), pal["glass"], bevel=0.008)

    # Rooftop Cargo Gallery Rail + Bumpers + Taillamps
    for sx in (-1.02, 1.02):
        add_cyl(f"GalleryRail_{sx}", (sx, 0.85, 2.94), 0.024, 0.024, 6.2, mat_stripe, verts=10, rot=(math.pi * 0.5, 0, 0))
    add_box("HeavyFrontBumper", (0.0, -4.20, 0.48), (2.36, 0.18, 0.20), mat_stripe, bevel=0.025)
    add_box("HeavyRearBumper", (0.0, 4.18, 0.50), (2.34, 0.16, 0.20), mat_stripe, bevel=0.025)
    for sx in (-0.92, 0.92):
        add_box(f"Taillamp_{sx}", (sx, 4.16, 1.08), (0.22, 0.06, 0.16), pal["taillamp"], bevel=0.01)

    add_four_wheels(1.04, -3.45, 2.55, 0.46, 0.26, pal)
    return export_vehicle_glb("lagos_molue_bus.glb")


def build_npf_hilux_patrol():
    """7. Nigeria Police Force (NPF / RRS) Tactical Double-Cab Hilux — Bullbar, bed bench rails & Lightbar node."""
    clear_scene()
    pal = common_vehicle_palette("#122240", paint_rough=0.22, paint_metal=0.36)
    mat_yellow = make_mat("NpfGoldStripe", "#facc15", roughness=0.30)
    mat_sky = make_mat("RrsSkyStripe", "#38bdf8", roughness=0.30)
    mat_siren = make_mat("PoliceSirenBlue", "#2563eb", roughness=0.12, emission_hex="#3b82f6", emission_strength=2.2)

    # Muscular Double-Cab Pickup Body (-2.55 .. +0.65 cab, +0.68 .. +2.55 open tactical bed)
    cab_sec = [
        (-2.52, 0.90, 0.84, 0.40, 1.08, 0.03),
        (-1.68, 0.96, 0.92, 0.38, 1.18, 0.04),
        (-1.12, 0.96, 0.86, 0.38, 1.84, 0.04),
        (0.58, 0.96, 0.86, 0.38, 1.84, 0.04),
        (0.64, 0.95, 0.85, 0.38, 1.18, 0.01),
    ]
    add_loft_shell("HiluxDoubleCab", cab_sec, pal["paint"], bevel=0.025)

    # Open Pickup Cargo Bed Walls + Floor + Rear Bench Rails & Rollbar
    add_box("BedFloor", (0.0, 1.60, 0.62), (1.78, 1.88, 0.14), pal["dark_metal"], bevel=0.015)
    for sx in (-1.0, 1.0):
        add_box(f"BedWall_{sx}", (sx * 0.90, 1.60, 0.92), (0.14, 1.88, 0.56), pal["paint"], bevel=0.025)
        add_box(f"NpfSideStripeY_{sx}", (sx * 0.98, -0.35, 0.92), (0.03, 3.85, 0.09), mat_yellow, bevel=0.004)
        add_box(f"NpfSideStripeB_{sx}", (sx * 0.98, -0.35, 0.82), (0.03, 3.85, 0.07), mat_sky, bevel=0.004)
        # Tactical troop bench & safety rail in rear bed
        add_box(f"TroopBench_{sx}", (sx * 0.68, 1.62, 0.82), (0.32, 1.48, 0.08), pal["seat"], bevel=0.015)
        add_cyl(f"BedHandrail_{sx}", (sx * 0.88, 1.60, 1.36), 0.022, 0.022, 1.72, pal["black"], verts=10, rot=(math.pi * 0.5, 0, 0))
    add_box("Tailgate", (0.0, 2.50, 0.90), (1.76, 0.10, 0.54), pal["paint"], bevel=0.02)

    # Tactical Steel Sports Rollbar behind Cab + Emergency Roof "Lightbar" (matched to Law.cs!)
    for sx in (-0.78, 0.78):
        add_cyl(f"RollbarLeg_{sx}", (sx, 0.82, 1.48), 0.035, 0.035, 0.72, pal["black"], verts=12)
    add_cyl("RollbarTop", (0.0, 0.82, 1.84), 0.035, 0.035, 1.60, pal["black"], verts=12, rot=(0, math.pi * 0.5, 0))
    # Named EXACTLY "Lightbar" so Law.cs finds r.name == "Lightbar" and flashes it during pursuits!
    add_box("LightbarBase", (0.0, -0.25, 1.90), (1.18, 0.24, 0.05), pal["black"], bevel=0.01)
    add_box("Lightbar", (0.0, -0.25, 1.96), (1.14, 0.22, 0.10), mat_siren, bevel=0.025)

    # Cab Windows, Aggressive Grille, Heavy Winch Bullbar & Lamps
    add_box("Windscreen", (0.0, -1.42, 1.53), (1.66, 0.06, 0.80), pal["glass"], bevel=0.01, rot=(-0.70, 0, 0))
    add_box("RearCabGlass", (0.0, 0.63, 1.52), (1.54, 0.06, 0.46), pal["glass"], bevel=0.01)
    for wy in (-0.75, 0.12):
        add_box(f"DoorWinL_{wy}", (0.96, wy, 1.50), (0.06, 0.74, 0.46), pal["glass"], bevel=0.008)
        add_box(f"DoorWinR_{wy}", (-0.96, wy, 1.50), (0.06, 0.74, 0.46), pal["glass"], bevel=0.008)

    add_box("HexGrille", (0.0, -2.53, 0.84), (1.18, 0.06, 0.34), pal["black"], bevel=0.015)
    add_box("SteelBullbarBumper", (0.0, -2.62, 0.52), (1.92, 0.22, 0.24), pal["black"], bevel=0.03)
    add_cyl("BullbarHoop", (0.0, -2.68, 0.92), 0.032, 0.032, 1.05, pal["black"], verts=12, rot=(0, math.pi * 0.5, 0))
    for sx in (-1.0, 1.0):
        add_box(f"Headlamp_{sx}", (sx * 0.74, -2.50, 0.90), (0.28, 0.10, 0.16), pal["headlamp"], bevel=0.015)
        add_box(f"Taillamp_{sx}", (sx * 0.88, 2.53, 0.94), (0.14, 0.06, 0.32), pal["taillamp"], bevel=0.01)

    add_plates_and_mirrors(0.95, 2.64, 0.48, -1.12, 1.32, pal)
    add_four_wheels(0.88, -1.62, 1.55, 0.40, 0.26, pal)
    return export_vehicle_glb("npf_hilux_patrol.glb")


def build_lawma_compactor_truck():
    """8. LAWMA Waste Management Compactor Truck — Vivid orange tilt-cab, ribbed compactor & rear hopper."""
    clear_scene()
    pal = common_vehicle_palette("#ff6a00", paint_rough=0.30, paint_metal=0.18)
    mat_white = make_mat("LawmaWhite", "#f8fafc", roughness=0.32)
    mat_green = make_mat("LawmaEcoGreen", "#15803d", roughness=0.38)

    # Chassis Frame Rails
    add_box("TruckChassis", (0.0, 0.35, 0.58), (1.12, 6.45, 0.22), pal["dark_metal"], bevel=0.02)

    # Tilt-Forward Cab-Over Truck Cabin (-3.45 .. -1.65)
    cab_sec = [
        (-3.45, 1.16, 1.12, 0.52, 1.48, 0.03),
        (-3.36, 1.18, 1.14, 0.52, 2.56, 0.06),
        (-1.72, 1.18, 1.14, 0.52, 2.62, 0.06),
    ]
    add_loft_shell("LawmaCab", cab_sec, pal["paint"], bevel=0.03)
    add_box("CabWhiteRoofCap", (0.0, -2.55, 2.66), (2.22, 1.56, 0.12), mat_white, bevel=0.03)
    add_box("CabWindscreen", (0.0, -3.40, 1.98), (2.06, 0.08, 0.82), pal["glass"], bevel=0.01, rot=(0.10, 0, 0))
    for sx in (-1.0, 1.0):
        add_box(f"CabSideWin_{sx}", (sx * 1.16, -2.58, 1.98), (0.06, 1.08, 0.72), pal["glass"], bevel=0.01)
        add_cyl(f"AmberStrobe_{sx}", (sx * 0.68, -2.95, 2.78), 0.09, 0.07, 0.14, pal["amber"], verts=14)
        add_box(f"Headlamp_{sx}", (sx * 0.88, -3.46, 0.86), (0.34, 0.08, 0.18), pal["headlamp"], bevel=0.015)
    add_box("FrontBumper", (0.0, -3.50, 0.54), (2.36, 0.18, 0.26), pal["black"], bevel=0.025)

    # Ribbed Hydraulic Waste Compactor Body (-1.52 .. +2.75) + Rear Loading Hopper (+2.75 .. +3.48)
    add_box("CompactorBody", (0.0, 0.62, 1.78), (2.38, 4.18, 2.02), pal["paint"], bevel=0.04)
    add_box("EcoGreenBand", (0.0, 0.62, 1.78), (2.41, 4.12, 0.24), mat_green, bevel=0.01)
    for ry in (-1.15, -0.25, 0.65, 1.55, 2.42):
        add_box(f"CompactorRib_{ry}", (0.0, ry, 1.78), (2.43, 0.10, 2.05), pal["paint"], bevel=0.015)

    # Rear Tailgate Hopper + Hydraulic Rams + Step-Board & Grab Bar
    add_box("RearHopperUpper", (0.0, 3.06, 1.92), (2.30, 0.68, 1.65), pal["paint"], bevel=0.04, rot=(0.22, 0, 0))
    add_box("HopperMouth", (0.0, 3.38, 1.18), (1.96, 0.22, 0.86), pal["dark_metal"], bevel=0.02)
    add_box("OperatorStepBoard", (0.0, 3.50, 0.58), (2.28, 0.24, 0.06), pal["dark_metal"], bevel=0.01)
    for sx in (-1.0, 1.0):
        add_cyl(f"HydraulicRam_{sx}", (sx * 1.21, 2.65, 2.25), 0.045, 0.045, 1.25, pal["chrome"], verts=12, rot=(0.85, 0, 0))
        add_box(f"Taillamp_{sx}", (sx * 0.95, 3.44, 0.78), (0.20, 0.06, 0.14), pal["taillamp"], bevel=0.01)

    # 6 Spinning Wheels (2 Front Steer + 4 Rear Tandem Axles)
    add_wheel("wheel-fl", (1.02, -2.42, 0.46), 0.46, 0.28, pal["rubber"], pal["rim"])
    add_wheel("wheel-fr", (-1.02, -2.42, 0.46), 0.46, 0.28, pal["rubber"], pal["rim"])
    add_wheel("wheel-ml", (1.02, 1.28, 0.46), 0.46, 0.28, pal["rubber"], pal["rim"])
    add_wheel("wheel-mr", (-1.02, 1.28, 0.46), 0.46, 0.28, pal["rubber"], pal["rim"])
    add_wheel("wheel-rl", (1.02, 2.38, 0.46), 0.46, 0.28, pal["rubber"], pal["rim"])
    add_wheel("wheel-rr", (-1.02, 2.38, 0.46), 0.46, 0.28, pal["rubber"], pal["rim"])
    return export_vehicle_glb("lawma_compactor_truck.glb")


def build_nnpc_fuel_tanker():
    """9. NNPC Green-White-Green 33,000L Petroleum Tanker — High cab-over tractor + elliptical steel/white tank."""
    clear_scene()
    pal = common_vehicle_palette("#f8fafc", paint_rough=0.22, paint_metal=0.25)
    mat_nnpc = make_mat("NnpcEmeraldGreen", "#008751", roughness=0.28, metallic=0.20)
    mat_tank = make_mat("PolishedTankSilver", "#e2e8f0", roughness=0.20, metallic=0.72)
    mat_haz = make_mat("InflammableRed", "#dc2626", roughness=0.32)

    # Spine Chassis & Fifth-Wheel Frame
    add_box("TankerSpine", (0.0, 0.45, 0.64), (1.16, 8.85, 0.24), pal["dark_metal"], bevel=0.02)

    # Heavy Cab-Over Tractor Head (-4.85 .. -2.85)
    cab_sec = [
        (-4.82, 1.18, 1.14, 0.56, 1.58, 0.03),
        (-4.72, 1.22, 1.18, 0.56, 2.86, 0.08),
        (-2.95, 1.22, 1.18, 0.56, 2.92, 0.08),
    ]
    add_loft_shell("TractorCab", cab_sec, pal["paint"], bevel=0.03)
    add_box("CabGreenBand", (0.0, -3.86, 1.28), (2.46, 1.84, 0.22), mat_nnpc, bevel=0.01)
    add_box("TractorGrille", (0.0, -4.83, 1.12), (1.68, 0.06, 0.68), pal["black"], bevel=0.015)
    add_box("TractorWindscreen", (0.0, -4.76, 2.18), (2.15, 0.08, 0.86), pal["glass"], bevel=0.01, rot=(0.08, 0, 0))
    add_cyl("ExhaustStack", (1.16, -2.82, 1.95), 0.055, 0.055, 2.25, pal["chrome"], verts=12)
    for sx in (-1.0, 1.0):
        add_box(f"CabDoorWin_{sx}", (sx * 1.20, -3.88, 2.15), (0.06, 1.05, 0.74), pal["glass"], bevel=0.01)
        add_box(f"Headlamp_{sx}", (sx * 0.92, -4.84, 0.82), (0.36, 0.08, 0.18), pal["headlamp"], bevel=0.015)
    add_box("HeavyBumper", (0.0, -4.88, 0.56), (2.46, 0.18, 0.28), pal["black"], bevel=0.025)

    # Elliptical 33,000-Litre Fuel Tank Barrel (-2.45 .. +4.78) + NNPC Green Stripes + Top Catwalk
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=28, radius1=1.08, radius2=1.08, depth=7.15)
    bmesh.ops.scale(bm, vec=(1.12, 0.82, 1.0), verts=bm.verts)
    rot_y = Matrix.Rotation(math.pi * 0.5, 3, "X")
    for v in bm.verts:
        v.co = rot_y @ v.co
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.06, segments=2, profile=0.5, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    tank_me = bpy.data.meshes.new("FuelTankBarrel")
    bm.to_mesh(tank_me)
    bm.free()
    for p in tank_me.polygons:
        p.use_smooth = True
    tank_obj = bpy.data.objects.new("FuelTankBarrel", tank_me)
    tank_obj.location = (0.0, 1.18, 1.92)
    tank_obj.data.materials.append(mat_tank)
    bpy.context.collection.objects.link(tank_obj)

    for sx in (-1.0, 1.0):
        add_box(f"NnpcTankStripe_{sx}", (sx * 1.19, 1.18, 1.92), (0.05, 6.85, 0.28), mat_nnpc, bevel=0.01)
        add_box(f"UnderrunGuard_{sx}", (sx * 1.08, 0.45, 0.72), (0.06, 3.40, 0.24), pal["chrome"], bevel=0.01)
        add_box(f"Taillamp_{sx}", (sx * 0.94, 4.82, 0.78), (0.24, 0.06, 0.16), pal["taillamp"], bevel=0.01)

    add_box("TopCatwalk", (0.0, 1.18, 2.84), (0.48, 6.65, 0.05), pal["dark_metal"], bevel=0.01)
    for dy in (-0.95, 1.18, 3.30):
        add_cyl(f"VaporDome_{dy}", (0.0, dy, 2.92), 0.24, 0.24, 0.14, pal["chrome"], verts=16)
    add_box("HazmatPlacardRear", (0.0, 4.79, 1.92), (0.42, 0.04, 0.42), mat_haz, bevel=0.01, rot=(0, math.pi * 0.25, 0))

    # 6 Spinning Wheels
    add_wheel("wheel-fl", (1.06, -3.78, 0.48), 0.48, 0.28, pal["rubber"], pal["rim"])
    add_wheel("wheel-fr", (-1.06, -3.78, 0.48), 0.48, 0.28, pal["rubber"], pal["rim"])
    add_wheel("wheel-ml", (1.06, 2.55, 0.48), 0.48, 0.28, pal["rubber"], pal["rim"])
    add_wheel("wheel-mr", (-1.06, 2.55, 0.48), 0.48, 0.28, pal["rubber"], pal["rim"])
    add_wheel("wheel-rl", (1.06, 3.72, 0.48), 0.48, 0.28, pal["rubber"], pal["rim"])
    add_wheel("wheel-rr", (-1.06, 3.72, 0.48), 0.48, 0.28, pal["rubber"], pal["rim"])
    return export_vehicle_glb("nnpc_fuel_tanker.glb")


def build_lasambus_ambulance():
    """10. LASAMBUS High-Roof Emergency Sprinter Van — Medical white, red/blue chevrons, Red Cross & Lightbar."""
    clear_scene()
    pal = common_vehicle_palette("#f8fafc", paint_rough=0.20, paint_metal=0.22)
    mat_red = make_mat("MedicalCrimson", "#dc2626", roughness=0.28)
    mat_blue = make_mat("MedicalBlue", "#1d4ed8", roughness=0.28)
    mat_frosted = make_mat("FrostedMedicalGlass", "#cbd5e1", roughness=0.22, metallic=0.20)
    mat_siren = make_mat("AmbulanceSirenRed", "#ef4444", roughness=0.12, emission_hex="#ef4444", emission_strength=2.4)

    # High-Roof Aerodynamic Sprinter Body (L=5.76m, W=2.10m, H=2.52m)
    sec = [
        (-2.86, 0.94, 0.88, 0.34, 1.08, 0.03),
        (-2.28, 1.02, 0.98, 0.32, 1.28, 0.04),
        (-1.58, 1.04, 0.98, 0.32, 2.38, 0.08),
        (0.45, 1.04, 0.98, 0.32, 2.42, 0.08),
        (2.82, 1.02, 0.96, 0.36, 2.36, 0.06),
    ]
    add_loft_shell("SprinterHighRoof", sec, pal["paint"], bevel=0.03)

    # Crimson & Blue Emergency Waist Stripes + Sculpted Red Cross Emblems
    add_box("EmergencyBandRed", (0.0, 0.28, 1.12), (2.11, 4.95, 0.16), mat_red, bevel=0.008)
    add_box("EmergencyBandBlue", (0.0, 0.28, 0.96), (2.11, 4.95, 0.10), mat_blue, bevel=0.006)
    for sx in (-1.0, 1.0):
        add_box(f"RedCrossH_{sx}", (sx * 1.04, 1.15, 1.78), (0.04, 0.56, 0.16), mat_red, bevel=0.005)
        add_box(f"RedCrossV_{sx}", (sx * 1.04, 1.15, 1.78), (0.04, 0.16, 0.56), mat_red, bevel=0.005)
        add_box(f"CabWin_{sx}", (sx * 1.05, -1.25, 1.62), (0.06, 0.92, 0.56), pal["glass"], bevel=0.008)
        add_box(f"FrostedBayWin_{sx}", (sx * 1.05, 0.05, 1.68), (0.05, 1.08, 0.52), mat_frosted, bevel=0.008)
        add_box(f"Headlamp_{sx}", (sx * 0.76, -2.87, 0.92), (0.30, 0.10, 0.18), pal["headlamp"], bevel=0.015)
        add_box(f"Taillamp_{sx}", (sx * 0.94, 2.85, 1.18), (0.14, 0.06, 0.48), pal["taillamp"], bevel=0.01)

    add_box("Windscreen", (0.0, -1.96, 1.84), (1.88, 0.06, 1.15), pal["glass"], bevel=0.01, rot=(-0.56, 0, 0))
    add_box("RearDoorWinL", (0.46, 2.83, 1.72), (0.68, 0.05, 0.54), mat_frosted, bevel=0.008)
    add_box("RearDoorWinR", (-0.46, 2.83, 1.72), (0.68, 0.05, 0.54), mat_frosted, bevel=0.008)
    add_box("FrontGrille", (0.0, -2.86, 0.86), (1.22, 0.06, 0.32), pal["black"], bevel=0.015)
    add_box("FrontBumper", (0.0, -2.88, 0.44), (2.06, 0.18, 0.24), pal["black"], bevel=0.025)
    add_box("RearStepBumper", (0.0, 2.86, 0.44), (2.04, 0.18, 0.20), pal["black"], bevel=0.02)

    # Rooftop Siren "Lightbar" + Rear Corner Strobes
    add_box("LightbarBase", (0.0, -1.35, 2.48), (1.36, 0.26, 0.05), pal["black"], bevel=0.01)
    add_box("Lightbar", (0.0, -1.35, 2.55), (1.32, 0.24, 0.11), mat_siren, bevel=0.025)

    add_plates_and_mirrors(1.02, 2.90, 0.42, -1.58, 1.52, pal)
    add_four_wheels(0.92, -1.86, 1.76, 0.38, 0.23, pal)
    return export_vehicle_glb("lasambus_ambulance.glb")


# ==============================================================================
# 3. CYCLES STUDIO MOTOR-PARK SHOWCASE RENDER
# ==============================================================================

def import_placed_vehicle(filename: str, pos, yaw: float):
    full = os.path.join(VEH_DIR, filename)
    if not os.path.exists(full):
        return
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=full)
    added = [o for o in bpy.data.objects if o not in before]
    parent = bpy.data.objects.new(f"Showcase_{filename}", None)
    bpy.context.collection.objects.link(parent)
    for o in added:
        if o.parent is None:
            o.parent = parent
    parent.location = pos
    parent.rotation_euler = (0.0, 0.0, yaw)


def render_vehicles_showcase(out_png: str):
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for dev in prefs.devices:
            dev.use = True
        scene.cycles.device = "GPU"
    except Exception:
        scene.cycles.device = "CPU"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 900
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX" if "AgX" in [v.identifier for v in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"

    world = bpy.data.worlds.new("MotorParkWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.24, 0.34, 0.50, 1.0)
    bg.inputs["Strength"].default_value = 0.90

    # Wet-sheen Lagos highway tarmac + yellow lane markings
    add_box("AsphaltTarmac", (0, 0, -0.10), (46.0, 34.0, 0.20), make_mat("Tarmac", "#1e2229", 0.32, 0.08), bevel=0.02)
    mat_mark = make_mat("RoadPaint", "#facc15", 0.45)
    for lx in (-12.0, -6.0, 0.0, 6.0, 12.0):
        add_box(f"Dash_{lx}", (lx, -4.8, 0.008), (1.8, 0.18, 0.015), mat_mark, bevel=0.002)

    # Back Row: Heavy Lagos Transit & Service Fleet (facing camera -Y with slight 3/4 turn)
    back_row = [
        ("nnpc_fuel_tanker.glb", (-10.8, 4.8, 0.0), 0.34),
        ("lamata_brt_bus.glb", (-3.5, 4.8, 0.0), 0.22),
        ("lagos_molue_bus.glb", (3.6, 4.5, 0.0), -0.22),
        ("lawma_compactor_truck.glb", (10.2, 4.6, 0.0), -0.34),
    ]
    # Front Row: Iconic Street Hustle, Patrol & Emergency Fleet
    front_row = [
        ("lasambus_ambulance.glb", (-9.4, -2.2, 0.0), 0.38),
        ("lagos_danfo_t3.glb", (-4.4, -2.4, 0.0), 0.26),
        ("lagos_keke_napep.glb", (-0.4, -3.0, 0.0), 0.18),
        ("lagos_okada_boxer.glb", (2.4, -3.2, 0.0), -0.28),
        ("lagos_korope_minibus.glb", (5.6, -2.5, 0.0), -0.25),
        ("npf_hilux_patrol.glb", (10.2, -2.2, 0.0), -0.36),
    ]
    for fn, pos, yaw in back_row + front_row:
        import_placed_vehicle(fn, pos, yaw)

    sun_d = bpy.data.lights.new("LagosSun", type="SUN")
    sun_d.energy = 4.2
    sun_d.color = (1.0, 0.89, 0.72)
    sun_d.angle = 0.06
    sun_o = bpy.data.objects.new("LagosSun", sun_d)
    sun_o.rotation_euler = (math.radians(48), math.radians(12), math.radians(-32))
    bpy.context.collection.objects.link(sun_o)

    rim_d = bpy.data.lights.new("SkyFill", type="AREA")
    rim_d.energy = 1200.0
    rim_d.size = 18.0
    rim_d.color = (0.78, 0.88, 1.0)
    rim_o = bpy.data.objects.new("SkyFill", rim_d)
    rim_o.location = (0.0, -14.0, 10.0)
    rim_o.rotation_euler = (math.radians(55), 0.0, 0.0)
    bpy.context.collection.objects.link(rim_o)

    cam_d = bpy.data.cameras.new("CamVeh")
    cam_d.lens = 26.5
    cam_o = bpy.data.objects.new("CamVeh", cam_d)
    cam_o.location = (0.3, -19.8, 7.4)
    cam_o.rotation_euler = (Vector((0.3, 0.8, 1.35)) - cam_o.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    scene.render.filepath = os.path.abspath(out_png)
    bpy.ops.render.render(write_still=True)
    print(f"[vehicles] Rendered Nigerian hero vehicles showcase: {out_png}")


def main():
    print("[vehicles] Sculpting 10 Bespoke Nigerian Hero 3D Vehicles in Blender 4.5...")
    built = [
        build_lagos_danfo_t3(),
        build_lagos_keke_napep(),
        build_lagos_okada_boxer(),
        build_lamata_brt_bus(),
        build_lagos_korope_minibus(),
        build_lagos_molue_bus(),
        build_npf_hilux_patrol(),
        build_lawma_compactor_truck(),
        build_nnpc_fuel_tanker(),
        build_lasambus_ambulance(),
    ]
    if "--showcase" in sys.argv:
        i = sys.argv.index("--showcase")
        if i + 1 < len(sys.argv):
            render_vehicles_showcase(sys.argv[i + 1])
    print(f"[vehicles] Done! Exported {len(built)} Nigerian hero vehicle GLBs.")


if __name__ == "__main__":
    main()
