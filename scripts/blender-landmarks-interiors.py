#!/usr/bin/env python3
"""
Blender 4.5 LTS Hero Lagos Landmarks & Rich 3D Interiors Pipeline for Rise: Hustle or Die Trying.

Generates:
  1. 4 Seamless Interior PBR Floor Albedo + Normal Maps (Iroko Parquet & Veined Marble Tile)
     -> unity/Assets/Rise/Resources/Textures/
  2. 12 Sculpted Hero 3D Lagos Landmark .glb Models
     -> unity/Assets/Rise/Resources/Models/Landmarks/
  3. 10 Detailed 3D Enterable Interior Setpiece .glb Models
     -> unity/Assets/Rise/Resources/Models/Interiors/
  4. Optional Cycles Studio Showcase Renders (--showcase-landmarks <png> --showcase-interiors <png>)
"""

import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TEX_DIR = os.path.join(ROOT_DIR, "unity", "Assets", "Rise", "Resources", "Textures")
MODELS_DIR = os.path.join(ROOT_DIR, "unity", "Assets", "Rise", "Resources", "Models")

os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.join(MODELS_DIR, "Landmarks"), exist_ok=True)
os.makedirs(os.path.join(MODELS_DIR, "Interiors"), exist_ok=True)


# ==============================================================================
# 1. SEAMLESS INTERIOR PBR FLOOR TEXTURES (Parquet Hardwood & Veined Marble)
# ==============================================================================

def tileable_hash_noise(res: int, freq: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    grid = rng.random((freq, freq), dtype=np.float32)
    coords = np.linspace(0.0, freq, res, endpoint=False, dtype=np.float32)
    iy = np.floor(coords).astype(np.int32) % freq
    fy = coords - np.floor(coords)
    uy = fy * fy * (3.0 - 2.0 * fy)
    ix = iy.copy()
    ux = uy.copy()
    iy1 = (iy + 1) % freq
    ix1 = (ix + 1) % freq
    c00 = grid[iy[:, None], ix[None, :]]
    c10 = grid[iy[:, None], ix1[None, :]]
    c01 = grid[iy1[:, None], ix[None, :]]
    c11 = grid[iy1[:, None], ix1[None, :]]
    nx0 = c00 * (1.0 - ux[None, :]) + c10 * ux[None, :]
    nx1 = c01 * (1.0 - ux[None, :]) + c11 * ux[None, :]
    return nx0 * (1.0 - uy[:, None]) + nx1 * uy[:, None]


def tileable_fbm(res: int, base_freq: int, octaves: int, seed: int, persistence: float = 0.5) -> np.ndarray:
    total = np.zeros((res, res), dtype=np.float32)
    amp, norm, freq = 1.0, 0.0, base_freq
    for o in range(octaves):
        total += tileable_hash_noise(res, freq, seed + o * 89) * amp
        norm += amp
        amp *= persistence
        freq *= 2
    return total / max(norm, 1e-6)


def height_to_normal_rgba(height: np.ndarray, strength: float = 2.5) -> np.ndarray:
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * strength
    nx, ny = -dx, -dy
    nz = np.ones_like(height, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    return np.stack([(nx * inv) * 0.5 + 0.5, (ny * inv) * 0.5 + 0.5, (nz * inv) * 0.5 + 0.5, np.ones_like(height)], axis=-1)


def save_rgba_png(filepath: str, rgba: np.ndarray, is_data: bool = False):
    h, w, _ = rgba.shape
    img = bpy.data.images.new(name=os.path.basename(filepath), width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = "Non-Color" if is_data else "sRGB"
    img.pixels.foreach_set(np.clip(rgba, 0.0, 1.0).astype(np.float32).ravel())
    img.filepath_raw = filepath
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    print(f"[landmarks-interiors] Saved texture: {os.path.relpath(filepath, ROOT_DIR)} ({w}x{h})")


def generate_interior_textures():
    res = 512
    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)[:, None]

    # 1. Warm Nigerian Iroko / Mahogany Staggered Plank Parquet Floor
    strips = 10.0
    planks = 3.0
    sy = v * strips
    s_idx = np.floor(sy).astype(np.int32)
    sfy = sy - np.floor(sy)
    px = (u * planks + (s_idx % 3) * 0.3333) % planks
    p_idx = np.floor(px).astype(np.int32)
    pfx = px - np.floor(px)

    edge_x = np.minimum(pfx, 1.0 - pfx) * (res / planks)
    edge_y = np.minimum(sfy, 1.0 - sfy) * (res / strips)
    bevel = np.clip(np.minimum(edge_x, edge_y) / 2.2, 0.0, 1.0)
    bevel = bevel * bevel * (3.0 - 2.0 * bevel)

    rng = np.random.default_rng(1401)
    plank_lut = rng.uniform(-0.08, 0.08, size=(int(strips), int(planks))).astype(np.float32)
    p_tone = plank_lut[s_idx % int(strips), p_idx % int(planks)]
    grain = np.sin((u * 18.0 + tileable_fbm(res, 8, 3, 1402) * 2.4) * np.pi * 2.0) * 0.035
    fine_fiber = (tileable_hash_noise(res, 128, 1403) - 0.5) * 0.04

    wood_h = np.clip(bevel * (0.82 + grain * 1.4 + fine_fiber) + (1.0 - bevel) * 0.12, 0.0, 1.0)
    lum = np.clip((0.52 + 0.38 * bevel) + p_tone * bevel + grain + fine_fiber, 0.32, 0.98)
    wood_alb = np.stack([
        lum * 1.02,
        lum * 0.84,
        lum * 0.66,
        np.ones((res, res), dtype=np.float32),
    ], axis=-1)
    save_rgba_png(os.path.join(TEX_DIR, "interior_parquet_albedo.png"), wood_alb, is_data=False)
    save_rgba_png(os.path.join(TEX_DIR, "interior_parquet_normal.png"), height_to_normal_rgba(wood_h, 3.0), is_data=True)

    # 2. Polished Veined Architectural Marble / Terrazzo Tile Floor
    tiles = 4.0
    tx = u * tiles
    ty = v * tiles
    tix = np.floor(tx).astype(np.int32)
    tiy = np.floor(ty).astype(np.int32)
    tfx = tx - np.floor(tx)
    tfy = ty - np.floor(ty)

    grout_x = np.minimum(tfx, 1.0 - tfx) * (res / tiles)
    grout_y = np.minimum(tfy, 1.0 - tfy) * (res / tiles)
    tile_bevel = np.clip(np.minimum(grout_x, grout_y) / 2.4, 0.0, 1.0)

    warp = tileable_fbm(res, 4, 4, 1501, 0.58)
    vein1 = np.exp(-((np.sin((u * 2.0 + v * 1.0 + warp * 1.8) * np.pi * 2.0)) ** 2) / 0.025)
    vein2 = np.exp(-((np.sin((u * -3.0 + v * 2.0 + warp * 2.3) * np.pi * 2.0)) ** 2) / 0.012) * 0.65
    rng_m = np.random.default_rng(1502)
    mlut = rng_m.uniform(-0.03, 0.03, size=(int(tiles), int(tiles))).astype(np.float32)
    m_var = mlut[tiy % int(tiles), tix % int(tiles)]

    marble_h = np.clip(tile_bevel * (0.90 + 0.10 * warp) + (1.0 - tile_bevel) * 0.25, 0.0, 1.0)
    base_v = np.clip((0.72 + 0.23 * tile_bevel) + m_var - vein1 * 0.14 - vein2 * 0.08 + (warp - 0.5) * 0.06, 0.55, 0.99)
    # Subtle warm gold vein highlight on vein2
    marble_alb = np.stack([
        np.clip(base_v + vein2 * 0.08, 0.0, 1.0),
        np.clip(base_v * 0.99 + vein2 * 0.04, 0.0, 1.0),
        np.clip(base_v * 0.97 - vein2 * 0.04, 0.0, 1.0),
        np.ones((res, res), dtype=np.float32),
    ], axis=-1)
    save_rgba_png(os.path.join(TEX_DIR, "interior_marble_albedo.png"), marble_alb, is_data=False)
    save_rgba_png(os.path.join(TEX_DIR, "interior_marble_normal.png"), height_to_normal_rgba(marble_h, 2.4), is_data=True)


# ==============================================================================
# 2. BLENDER 4.5 GEOMETRY & PBR MATERIAL HELPERS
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


def make_pbr_mat(name: str, hex_col: str, roughness: float = 0.55, metallic: float = 0.0, emission_hex: str = None, emission_strength: float = 0.0):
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


def add_box(name: str, center, size, mat, bevel: float = 0.02, segments: int = 2, rot=(0.0, 0.0, 0.0)):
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
        p.use_smooth = bevel > 0.003
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def add_cyl(name: str, center, r1: float, r2: float, depth: float, mat, verts: int = 16, rot=(0.0, 0.0, 0.0), smooth: bool = True):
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


def add_sphere(name: str, center, radius: float, mat, subdiv: int = 2, scale=(1.0, 1.0, 1.0), upper_hemi_only: bool = False):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=radius)
    if upper_hemi_only:
        for v in list(bm.verts):
            if v.co.z < -0.02 * radius:
                bm.verts.remove(v)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def add_strut(name: str, p0: Vector, p1: Vector, radius: float, mat, verts: int = 8):
    d = p1 - p0
    if d.length < 1e-4:
        return None
    mid = (p0 + p1) * 0.5
    rot = d.to_track_quat("Z", "Y").to_euler()
    return add_cyl(name, mid, radius, radius, d.length, mat, verts=verts, rot=rot)


def export_glb(rel_path: str) -> str:
    out_path = os.path.join(MODELS_DIR, rel_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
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
    print(f"[landmarks-interiors] Exported GLB: Models/{rel_path} ({kb:.1f} KB)")
    return out_path


# ==============================================================================
# 3. HERO 3D LAGOS LANDMARKS (12 ICONIC MONUMENTS)
# ==============================================================================

def build_national_theatre_iganmu():
    """1. National Arts Theatre, Iganmu — Saddle-peaked military-cap crown & fluted radial concrete colonnade."""
    clear_scene()
    mat_white = make_pbr_mat("TheatreConcrete", "#ebe7de", roughness=0.48)
    mat_stone = make_pbr_mat("TheatrePodium", "#b9b3a6", roughness=0.68)
    mat_glass = make_pbr_mat("TheatreBronzeGlass", "#3b3024", roughness=0.12, metallic=0.48)
    mat_green = make_pbr_mat("NaijaGreen", "#008751", roughness=0.40)
    mat_gold = make_pbr_mat("CoatOfArmsGold", "#e0ab26", roughness=0.28, metallic=0.82)
    mat_glow = make_pbr_mat("ArchitecturalUplight", "#ffe2a8", roughness=0.2, emission_hex="#ffc966", emission_strength=2.2)

    # Tiered ceremonial podium + grand entrance stairs facing -Y (Unity +Z)
    add_cyl("PodiumLower", (0, 0, 0.55), 11.8, 11.4, 1.10, mat_stone, verts=36)
    add_cyl("PodiumUpper", (0, 0, 1.45), 10.6, 10.4, 0.70, mat_white, verts=36)
    for st in range(4):
        add_box(f"GrandStep_{st}", (0, -10.8 - st * 0.55, 0.20 + (3 - st) * 0.25), (8.2, 0.75, 0.35), mat_stone, bevel=0.02)

    # Recessed dark bronze glass drum (sits cleanly beneath the 7.90m center saddle dip)
    add_cyl("AuditoriumGlassCore", (0, 0, 4.45), 8.5, 8.8, 5.5, mat_glass, verts=32)

    # 28 Vertical fluted concrete radial fins around the perimeter (matched to exact roof soffit curve)
    for i in range(28):
        ang = (i / 28.0) * math.tau
        rx, ry = math.cos(ang) * 9.25, math.sin(ang) * 9.25
        u_rib = min(1.0, math.hypot(rx / (10.8 * 1.12), ry / 9.6))
        roof_soffit = 8.55 + (u_rib ** 1.65) * (3.8 * (math.cos(ang) ** 2) - 0.55 * (math.sin(ang) ** 2)) - 0.65 * (1.0 - u_rib ** 2)
        fin_top = roof_soffit + 0.12
        fin_h = fin_top - 1.7
        add_box(f"FlutedRib_{i}", (rx, ry, 1.7 + fin_h * 0.5), (0.34, 0.82, fin_h), mat_white, bevel=0.03, rot=(0, 0, ang + math.pi * 0.5))

    # Sculpted Saddle-Curved Hyperboloid "Military Peaked Cap" Roof (bmesh polar grid)
    bm = bmesh.new()
    n_ang = 40
    n_rad = 8
    rings = []
    for r_i in range(n_rad + 1):
        u = r_i / n_rad  # 0 center .. 1 outer rim
        ring = []
        for a_i in range(n_ang):
            ang = (a_i / n_ang) * math.tau
            rx = math.cos(ang) * (u * 10.8) * 1.12
            ry = math.sin(ang) * (u * 9.6)
            # Saddle curve: rises strongly along X (East/West wings) and dips gracefully over North/South portals
            saddle = (u ** 1.65) * (3.8 * (math.cos(ang) ** 2) - 0.55 * (math.sin(ang) ** 2))
            crown_dip = -0.65 * (1.0 - u ** 2)
            z = 8.55 + saddle + crown_dip
            ring.append(bm.verts.new((rx, ry, z)))
        rings.append(ring)

    # Extrude roof thickness (0.48m) for clean solid silhouette
    rings_top = []
    for r_i in range(n_rad + 1):
        ring_t = []
        for a_i in range(n_ang):
            co = rings[r_i][a_i].co
            ring_t.append(bm.verts.new((co.x * 1.008, co.y * 1.008, co.z + 0.48)))
        rings_top.append(ring_t)

    for r_i in range(n_rad):
        for a_i in range(n_ang):
            a_next = (a_i + 1) % n_ang
            f_top = bm.faces.new((rings_top[r_i][a_i], rings_top[r_i + 1][a_i], rings_top[r_i + 1][a_next], rings_top[r_i][a_next]))
            f_top.smooth = True
            f_bot = bm.faces.new((rings[r_i][a_next], rings[r_i + 1][a_next], rings[r_i + 1][a_i], rings[r_i][a_i]))
            f_bot.smooth = True

    # Rim fascia around outer edge
    for a_i in range(n_ang):
        a_next = (a_i + 1) % n_ang
        f_rim = bm.faces.new((rings[-1][a_i], rings[-1][a_next], rings_top[-1][a_next], rings_top[-1][a_i]))
        f_rim.material_index = 0
        f_rim.smooth = True

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    roof_mesh = bpy.data.meshes.new("TheatreSaddleRoof")
    bm.to_mesh(roof_mesh)
    bm.free()
    roof_obj = bpy.data.objects.new("TheatreSaddleRoof", roof_mesh)
    roof_obj.data.materials.append(mat_white)
    bpy.context.collection.objects.link(roof_obj)

    # Grand Portico Canopy + Green-White-Green Nigerian Ceremonial Frieze + Coat of Arms Gold Shield
    add_box("EntryPortico", (0, -9.85, 5.25), (7.6, 2.2, 0.65), mat_white, bevel=0.04)
    add_box("FlagBandL", (-2.2, -10.98, 5.25), (2.2, 0.08, 0.52), mat_green, bevel=0.01)
    add_box("FlagBandC", (0.0, -10.98, 5.25), (2.2, 0.08, 0.52), mat_white, bevel=0.01)
    add_box("FlagBandR", (2.2, -10.98, 5.25), (2.2, 0.08, 0.52), mat_green, bevel=0.01)
    add_cyl("CoatOfArmsEmblem", (0.0, -11.04, 5.25), 0.52, 0.52, 0.10, mat_gold, verts=16, rot=(math.pi * 0.5, 0, 0))
    add_box("PorticoGlowStrip", (0, -9.85, 4.88), (6.8, 0.35, 0.08), mat_glow, bevel=0.01)

    return export_glb("Landmarks/national_theatre_iganmu.glb")


def build_cathedral_marina():
    """2. Cathedral Church of Christ, Marina — Gothic-Revival buttressed cathedral, stained glass & soaring bell spire."""
    clear_scene()
    mat_stone = make_pbr_mat("CathedralLimestone", "#dfd8c8", roughness=0.62)
    mat_trim = make_pbr_mat("CathedralTrim", "#bfb6a2", roughness=0.58)
    mat_roof = make_pbr_mat("CathedralSlateRoof", "#303640", roughness=0.48, metallic=0.22)
    mat_stained = make_pbr_mat("StainedGlassGlow", "#f59e0b", roughness=0.18, emission_hex="#ff9d2e", emission_strength=1.6)
    mat_door = make_pbr_mat("CathedralOakDoor", "#4a2e1b", roughness=0.65)
    mat_gold = make_pbr_mat("SpireCrossGold", "#e5b822", roughness=0.25, metallic=0.88)

    # Raised stone plinth
    add_box("NavePlinth", (0, 0.8, 0.35), (14.4, 20.5, 0.70), mat_trim, bevel=0.04)
    # Main Nave & Transept
    nave_h = 9.6
    add_box("NaveBody", (0, 1.5, 0.70 + nave_h * 0.5), (10.6, 16.8, nave_h), mat_stone, bevel=0.05)
    add_box("Transept", (0, 4.2, 0.70 + nave_h * 0.48), (15.2, 5.2, nave_h * 0.96), mat_stone, bevel=0.05)

    # Steeply pitched Gothic gable roof over Nave & Transept (45-deg rotated prism / wedge)
    bm_r = bmesh.new()
    rw, rl, rz0, rz1 = 5.65, 8.7, 0.70 + nave_h, 0.70 + nave_h + 4.4
    v_fl = bm_r.verts.new((-rw, 1.5 - rl, rz0))
    v_fr = bm_r.verts.new((rw, 1.5 - rl, rz0))
    v_bl = bm_r.verts.new((-rw, 1.5 + rl, rz0))
    v_br = bm_r.verts.new((rw, 1.5 + rl, rz0))
    v_ft = bm_r.verts.new((0.0, 1.5 - rl, rz1))
    v_bt = bm_r.verts.new((0.0, 1.5 + rl, rz1))
    bm_r.faces.new((v_fl, v_ft, v_bt, v_bl))
    bm_r.faces.new((v_fr, v_br, v_bt, v_ft))
    bm_r.faces.new((v_fl, v_fr, v_ft))
    bm_r.faces.new((v_br, v_bl, v_bt))
    bm_r.faces.new((v_fl, v_bl, v_br, v_fr))
    bmesh.ops.recalc_face_normals(bm_r, faces=bm_r.faces)
    rm = bpy.data.meshes.new("NaveGableRoof")
    bm_r.to_mesh(rm)
    bm_r.free()
    ro = bpy.data.objects.new("NaveGableRoof", rm)
    ro.data.materials.append(mat_roof)
    bpy.context.collection.objects.link(ro)

    # Stepped Gothic side buttresses + glowing stained-glass lancet windows along East/West nave walls
    for by in np.linspace(-5.4, 7.8, 6):
        for sx in (-1.0, 1.0):
            add_box(f"ButtressLo_{sx}_{by:.1f}", (sx * 5.65, float(by), 3.4), (0.85, 0.62, 5.4), mat_trim, bevel=0.02)
            add_box(f"ButtressHi_{sx}_{by:.1f}", (sx * 5.45, float(by), 7.6), (0.50, 0.52, 3.6), mat_trim, bevel=0.02)
    for wy in (-3.2, -1.0, 1.2, 6.6):
        for sx in (-1.0, 1.0):
            add_box(f"StainedWindow_{sx}_{wy:.1f}", (sx * 5.32, float(wy), 5.6), (0.08, 0.95, 4.2), mat_stained, bevel=0.01)

    # Soaring Front Bell & Clock Tower (-Y front)
    ty = -7.6
    tower_h = 18.2
    add_box("BellTowerShaft", (0, ty, 0.70 + tower_h * 0.5), (5.2, 5.2, tower_h), mat_stone, bevel=0.05)
    # Corner tower buttresses & 4 gothic rooftop pinnacles
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_box(f"TowerPier_{sx}_{sy}", (sx * 2.62, ty + sy * 2.62, 0.70 + tower_h * 0.52), (0.62, 0.62, tower_h * 1.04), mat_trim, bevel=0.02)
            add_cyl(f"Pinnacle_{sx}_{sy}", (sx * 2.55, ty + sy * 2.55, 0.70 + tower_h + 1.3), 0.34, 0.03, 2.2, mat_trim, verts=4, smooth=False)
    # Central octagonal spire + golden cross + circular Rose Window + clock faces + arched oak portal
    spire_base = 0.70 + tower_h
    add_cyl("MainSpire", (0, ty, spire_base + 2.6), 1.95, 0.08, 5.2, mat_roof, verts=8, smooth=False)
    add_box("CrossV", (0, ty, spire_base + 5.75), (0.14, 0.14, 1.35), mat_gold, bevel=0.01)
    add_box("CrossH", (0, ty, spire_base + 5.95), (0.78, 0.14, 0.14), mat_gold, bevel=0.01)
    add_cyl("RoseWindow", (0, ty - 2.64, 9.2), 1.35, 1.35, 0.10, mat_stained, verts=20, rot=(math.pi * 0.5, 0, 0))
    add_cyl("TowerClock", (0, ty - 2.64, 15.2), 0.85, 0.85, 0.10, mat_gold, verts=20, rot=(math.pi * 0.5, 0, 0))
    add_box("GrandOakPortal", (0, ty - 2.62, 2.5), (2.4, 0.14, 3.6), mat_door, bevel=0.02)

    return export_glb("Landmarks/cathedral_marina.glb")


def build_lagos_central_mosque():
    """3. Lagos / Surulere Central Mosque — Golden central dome, 4 cupolas, arched emerald/white hall & 4 minarets."""
    clear_scene()
    mat_white = make_pbr_mat("MosqueMarbleWhite", "#f4f2ec", roughness=0.38)
    mat_emerald = make_pbr_mat("MosqueEmeraldTile", "#0f6b4a", roughness=0.34, metallic=0.15)
    mat_gold = make_pbr_mat("DomeGoldLeaf", "#eab308", roughness=0.20, metallic=0.88)
    mat_window = make_pbr_mat("MashrabiyaGlow", "#fde68a", roughness=0.25, emission_hex="#ffd166", emission_strength=1.4)

    # Marble terrace & prayer hall
    add_box("Terrace", (0, 0, 0.35), (20.5, 20.5, 0.70), mat_white, bevel=0.04)
    hall_h = 7.4
    add_box("PrayerHall", (0, 0, 0.70 + hall_h * 0.5), (15.4, 15.4, hall_h), mat_white, bevel=0.05)
    add_box("EmeraldFrieze", (0, 0, 0.70 + hall_h - 0.65), (15.7, 15.7, 0.95), mat_emerald, bevel=0.02)
    add_box("RoofParapet", (0, 0, 0.70 + hall_h + 0.35), (16.0, 16.0, 0.70), mat_white, bevel=0.03)

    # Front arched colonnade portico (-Y) + mashrabiya glowing windows
    add_box("FrontPorticoRoof", (0, -8.8, 5.4), (11.6, 2.4, 0.55), mat_emerald, bevel=0.03)
    for px in np.linspace(-5.2, 5.2, 6):
        add_cyl(f"PorticoCol_{px:.1f}", (float(px), -9.75, 2.9), 0.26, 0.22, 4.4, mat_white, verts=12)
    for w_off in (-4.8, -1.8, 1.8, 4.8):
        add_box(f"WindowNS_{w_off}", (w_off, -7.74, 4.2), (1.25, 0.08, 3.2), mat_window, bevel=0.01)
        add_box(f"WindowEW_{w_off}", (-7.74, w_off, 4.2), (0.08, 1.25, 3.2), mat_window, bevel=0.01)
        add_box(f"WindowEE_{w_off}", (7.74, w_off, 4.2), (0.08, 1.25, 3.2), mat_window, bevel=0.01)

    # Drum + Gleaming Golden Central Dome + Finial + 4 Corner Cupolas
    roof_z = 0.70 + hall_h + 0.65
    add_cyl("CentralDrum", (0, 0, roof_z + 0.9), 4.6, 4.6, 1.8, mat_emerald, verts=24)
    add_sphere("CentralGoldDome", (0, 0, roof_z + 1.6), 4.55, mat_gold, scale=(1.0, 1.0, 1.08), upper_hemi_only=True)
    add_cyl("CentralFinial", (0, 0, roof_z + 7.1), 0.12, 0.03, 1.6, mat_gold, verts=10)

    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            # Corner cupola
            add_cyl(f"CupolaDrum_{sx}_{sy}", (sx * 5.2, sy * 5.2, roof_z + 0.45), 1.45, 1.45, 0.9, mat_white, verts=16)
            add_sphere(f"CupolaDome_{sx}_{sy}", (sx * 5.2, sy * 5.2, roof_z + 0.85), 1.42, mat_gold, upper_hemi_only=True)

            # Soaring 19m Corner Minaret
            mx, my = sx * 9.0, sy * 9.0
            add_box(f"MinaretBase_{sx}_{sy}", (mx, my, 2.4), (1.85, 1.85, 3.6), mat_white, bevel=0.03)
            add_cyl(f"MinaretShaft1_{sx}_{sy}", (mx, my, 8.8), 0.72, 0.64, 9.4, mat_white, verts=14)
            add_cyl(f"MinaretBalcony1_{sx}_{sy}", (mx, my, 13.5), 1.08, 0.85, 0.48, mat_emerald, verts=16)
            add_cyl(f"MinaretShaft2_{sx}_{sy}", (mx, my, 15.6), 0.56, 0.48, 3.8, mat_white, verts=14)
            add_cyl(f"MinaretBalcony2_{sx}_{sy}", (mx, my, 17.5), 0.88, 0.70, 0.40, mat_emerald, verts=16)
            add_cyl(f"MinaretSpire_{sx}_{sy}", (mx, my, 19.0), 0.48, 0.04, 2.6, mat_gold, verts=14)

    return export_glb("Landmarks/lagos_central_mosque.glb")


def build_civic_centre_vi():
    """4. Civic Centre Towers, Victoria Island — Futuristic sculpted prow banquet podium & twin stepped glass sail wings."""
    clear_scene()
    mat_alabaster = make_pbr_mat("CivicAlabaster", "#eef2f6", roughness=0.35, metallic=0.08)
    mat_glass = make_pbr_mat("CivicOceanGlass", "#1e6fa8", roughness=0.06, metallic=0.65)
    mat_slate = make_pbr_mat("CivicSlate", "#1e293b", roughness=0.30, metallic=0.55)
    mat_cyan = make_pbr_mat("CivicCoveCyan", "#38bdf8", roughness=0.2, emission_hex="#0ea5e9", emission_strength=2.0)

    # Sculpted Nautical Boat-Prow Banquet Podium jutting forward (-Y)
    bm = bmesh.new()
    pts_2d = [(-9.5, 7.5), (9.5, 7.5), (8.2, -2.5), (0.0, -8.8), (-8.2, -2.5)]
    bot_v = [bm.verts.new((x, y, 0.0)) for x, y in pts_2d]
    top_v = [bm.verts.new((x * 1.06, y * 1.06, 4.2)) for x, y in pts_2d]
    bm.faces.new(list(reversed(bot_v)))
    bm.faces.new(top_v)
    for i in range(len(pts_2d)):
        inext = (i + 1) % len(pts_2d)
        f = bm.faces.new((bot_v[i], bot_v[inext], top_v[inext], top_v[i]))
        f.material_index = 1 if (i in (2, 3)) else 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    pm = bpy.data.meshes.new("CivicProwPodium")
    bm.to_mesh(pm)
    bm.free()
    po = bpy.data.objects.new("CivicProwPodium", pm)
    po.data.materials.append(mat_alabaster)
    po.data.materials.append(mat_glass)
    bpy.context.collection.objects.link(po)

    add_box("ProwDeckRim", (0, -0.4, 4.35), (16.5, 13.8, 0.32), mat_cyan, bevel=0.02)

    # Twin Stepped Asymmetrical Sail Wings rising from podium
    for side, x_off, h_wing in (("West", -4.0, 14.2), ("East", 4.2, 11.4)):
        add_box(f"{side}TowerGlass", (x_off, 1.2, 4.2 + h_wing * 0.5), (5.8, 8.6, h_wing), mat_glass, bevel=0.04)
        # Sculpted angled concrete fin spine along outer edge
        add_box(f"{side}Fin", (x_off + (-3.0 if x_off < 0 else 3.0), 1.5, 4.2 + h_wing * 0.52), (0.65, 9.2, h_wing * 1.04), mat_alabaster, bevel=0.03)
        for fl in range(1, 5):
            fz = 4.2 + fl * (h_wing / 5.0)
            add_box(f"{side}TerraceSlab_{fl}", (x_off, 0.9, fz), (6.2, 9.1, 0.28), mat_alabaster, bevel=0.015)
        # Cantilevered Sky-Deck Crown
        add_box(f"{side}SkyCrown", (x_off, 0.6, 4.2 + h_wing + 0.45), (6.6, 10.2, 0.65), mat_alabaster, bevel=0.03)

    # Skybridge linking twin towers
    add_box("SkyBridge", (0.1, 1.2, 12.8), (3.6, 4.2, 1.8), mat_slate, bevel=0.03)

    return export_glb("Landmarks/civic_centre_vi.glb")


def build_eko_hotel_vi():
    """5. Eko Hotel & Suites + Convention Wing, Victoria Island — White waffle-balcony resort tower & rooftop lounge."""
    clear_scene()
    mat_white = make_pbr_mat("EkoWhiteConcrete", "#f5f3ee", roughness=0.42)
    mat_shadow = make_pbr_mat("LoggiaRecessGlass", "#1f2e3d", roughness=0.14, metallic=0.45)
    mat_gold = make_pbr_mat("EkoLuxuryBronze", "#c89628", roughness=0.26, metallic=0.80)
    mat_warm = make_pbr_mat("SuiteWarmGlow", "#ffdfa0", roughness=0.25, emission_hex="#ffc266", emission_strength=1.5)

    # Grand Resort Podium + Convention Wing (+X) + Main Honeycomb Tower (-X)
    add_box("ResortPodium", (0, 0, 1.8), (25.0, 16.5, 3.6), mat_white, bevel=0.04)
    add_box("LobbyGlassFront", (-3.5, -8.28, 1.7), (13.5, 0.12, 2.8), mat_shadow, bevel=0.01)
    # Curved Porte-Cochere Drop-off Canopy (-Y)
    add_box("PorteCochere", (-3.5, -10.4, 3.35), (9.6, 4.2, 0.42), mat_gold, bevel=0.03)
    for cx in (-7.6, 0.6):
        add_cyl(f"CanopyCol_{cx}", (cx, -12.0, 1.68), 0.26, 0.22, 3.35, mat_white, verts=12)

    # Eko Convention Centre Hall (+X side)
    add_box("ConventionHall", (7.6, 1.2, 5.4), (9.2, 13.0, 5.2), mat_white, bevel=0.04)
    add_box("ConventionFascia", (7.6, -5.35, 6.8), (8.6, 0.22, 1.1), mat_gold, bevel=0.02)

    # Main 24m Iconic White Waffle-Loggia Tower (-X side)
    tx, ty = -3.8, 0.8
    th = 20.5
    z0 = 3.6
    add_box("TowerGlassCore", (tx, ty, z0 + th * 0.5), (12.8, 9.6, th), mat_shadow, bevel=0.03)
    # Waffle grid: horizontal balcony slabs + vertical brise-soleil fins + warm lit suite windows
    for fl in range(9):
        fz = z0 + fl * (th / 8.5)
        add_box(f"BalconySlab_{fl}", (tx, ty, fz), (13.6, 10.4, 0.30), mat_white, bevel=0.015)
        if fl % 2 == 1 and fl < 8:
            add_box(f"WarmSuiteGlow_{fl}", (tx + (1.8 if fl % 4 == 1 else -2.0), ty - 4.84, fz + 1.05), (2.4, 0.08, 1.35), mat_warm, bevel=0.01)
    for vx in np.linspace(tx - 6.4, tx + 6.4, 7):
        add_box(f"WaffleFinNS_{vx:.1f}", (float(vx), ty, z0 + th * 0.5), (0.30, 10.42, th), mat_white, bevel=0.01)

    # Circular Panoramic Rooftop Sky-Restaurant Crown
    rz = z0 + th
    add_cyl("SkyLoungeGlass", (tx, ty, rz + 1.2), 4.8, 5.1, 2.2, mat_shadow, verts=24)
    add_cyl("SkyLoungeRoof", (tx, ty, rz + 2.45), 5.6, 5.4, 0.42, mat_white, verts=24)
    add_cyl("SkyGoldRing", (tx, ty, rz + 2.72), 4.2, 4.2, 0.25, mat_gold, verts=24)

    return export_glb("Landmarks/eko_hotel_vi.glb")


def build_tbs_independence_arch():
    """6. Tafawa Balewa Square (TBS) — Ceremonial Independence Portal Arch, Rearing White Horses, Eagles & Parade Stands."""
    clear_scene()
    mat_stone = make_pbr_mat("TbsTravertine", "#d9ceba", roughness=0.58)
    mat_conc = make_pbr_mat("TbsStandConcrete", "#b8b0a0", roughness=0.68)
    mat_green = make_pbr_mat("TbsNaijaGreen", "#008751", roughness=0.38)
    mat_white = make_pbr_mat("StallionWhite", "#f8fafc", roughness=0.32)
    mat_red_eagle = make_pbr_mat("CeremonialEagleRed", "#c62828", roughness=0.36, metallic=0.25)
    mat_flame = make_pbr_mat("EternalFlame", "#ff7b00", roughness=0.2, emission_hex="#ff6a00", emission_strength=2.6)

    # Ceremonial Parade Ground Base
    add_box("ParadePlaza", (0, 0, 0.20), (26.0, 20.0, 0.40), make_pbr_mat("ParadeTarmac", "#3d4147", 0.65), bevel=0.03)

    # Left & Right Tiered Concrete Spectator Terraces + Cantilevered Sun Canopies
    for sx in (-1.0, 1.0):
        for step in range(4):
            sw = 2.8 - step * 0.55
            sh = 1.1 + step * 1.05
            sx_pos = sx * (9.6 + step * 0.72)
            add_box(f"StandTier_{sx}_{step}", (sx_pos, 1.2, sh * 0.5 + 0.35), (0.85, 14.5, sh), mat_conc, bevel=0.02)
        add_box(f"StandCanopy_{sx}", (sx * 10.6, 1.2, 6.8), (4.2, 15.2, 0.32), mat_stone, bevel=0.02, rot=(0, -sx * 0.14, 0))
        for py in (-5.2, 1.2, 7.4):
            add_box(f"CanopyMast_{sx}_{py}", (sx * 12.1, py, 3.6), (0.45, 0.45, 6.6), mat_conc, bevel=0.02)

    # Soaring TBS Independence Portal Archway (-Y entrance)
    ay = -7.6
    for sx in (-1.0, 1.0):
        add_box(f"ArchPillar_{sx}", (sx * 3.8, ay, 5.2), (1.7, 1.8, 9.6), mat_stone, bevel=0.04)
        add_box(f"ArchGreenStripe_{sx}", (sx * 3.8, ay - 0.92, 5.2), (0.55, 0.08, 8.8), mat_green, bevel=0.01)
        # Sculpted White Rearing Stallion Pedestal + Stylized Rearing Horse Silhouette on top of each outer pier
        hx = sx * 6.4
        add_box(f"HorsePedestal_{sx}", (hx, ay, 2.6), (1.8, 2.2, 4.6), mat_stone, bevel=0.03)
        add_box(f"HorseTorso_{sx}", (hx, ay - 0.1, 5.65), (0.68, 1.45, 0.85), mat_white, bevel=0.12, rot=(-0.62, 0, 0))
        add_box(f"HorseNeck_{sx}", (hx, ay - 0.55, 6.45), (0.48, 0.55, 1.05), mat_white, bevel=0.10, rot=(-0.35, 0, 0))
        add_box(f"HorseHead_{sx}", (hx, ay - 0.85, 6.95), (0.38, 0.68, 0.38), mat_white, bevel=0.08, rot=(0.28, 0, 0))
        add_cyl(f"HorseHindL_{sx}", (hx - 0.22, ay + 0.35, 5.0), 0.13, 0.10, 1.1, mat_white, verts=8)
        add_cyl(f"HorseHindR_{sx}", (hx + 0.22, ay + 0.35, 5.0), 0.13, 0.10, 1.1, mat_white, verts=8)

    # Crossbeam & Nigerian Red Eagle Crest
    add_box("ArchEntablature", (0, ay, 10.4), (9.8, 2.1, 1.35), mat_stone, bevel=0.04)
    add_box("ArchCrownGreen", (0, ay, 11.25), (10.2, 2.25, 0.42), mat_green, bevel=0.02)
    add_box("EagleBody", (0, ay - 0.2, 12.1), (0.75, 0.65, 1.25), mat_red_eagle, bevel=0.08)
    add_box("EagleWings", (0, ay - 0.2, 12.35), (2.85, 0.28, 0.65), mat_red_eagle, bevel=0.05)

    # Independence Memorial Obelisk & Eternal Flame Bowl in courtyard
    add_cyl("MemorialObelisk", (0, 4.8, 5.2), 0.78, 0.24, 9.6, mat_stone, verts=4, smooth=False)
    add_sphere("IndependenceFlame", (0, 4.8, 10.3), 0.42, mat_flame, scale=(0.8, 0.8, 1.4))

    return export_glb("Landmarks/tbs_independence_arch.glb")


def build_dangote_refinery_complex():
    """7. Lekki / Warri Petrochemical Refinery — Fractional distillation towers, spherical LPG tanks, pipe rack & live gas flare."""
    clear_scene()
    mat_conc = make_pbr_mat("RefineryPad", "#8b8d8e", roughness=0.78)
    mat_steel = make_pbr_mat("StainlessColumn", "#c8d0d8", roughness=0.28, metallic=0.86)
    mat_white = make_pbr_mat("HortonSphereWhite", "#f1f5f9", roughness=0.35, metallic=0.25)
    mat_green = make_pbr_mat("SafetyPipeGreen", "#15803d", roughness=0.42, metallic=0.45)
    mat_orange = make_pbr_mat("HazardOrange", "#ea580c", roughness=0.40)
    mat_flare = make_pbr_mat("RefineryGasFlare", "#ff8800", roughness=0.15, emission_hex="#ff7b00", emission_strength=3.8)

    add_box("IndustrialPad", (0, 0, 0.25), (26.5, 20.5, 0.50), mat_conc, bevel=0.03)

    # 2 Tall Fractional Distillation Columns with inspection platform rings
    for idx, (cx, cy, r, h) in enumerate(((-6.8, 2.2, 1.65, 18.5), (-2.2, 3.0, 1.32, 15.2))):
        add_cyl(f"DistillColumn_{idx}", (cx, cy, 0.5 + h * 0.5), r, r * 0.92, h, mat_steel, verts=20)
        add_sphere(f"ColumnCap_{idx}", (cx, cy, 0.5 + h), r * 0.92, mat_steel, upper_hemi_only=True)
        for p_z in np.linspace(4.2, h - 1.5, 4):
            add_cyl(f"CatwalkRing_{idx}_{p_z:.1f}", (cx, cy, float(p_z)), r + 0.48, r + 0.48, 0.14, mat_orange, verts=20)

    # 2 Spherical Horton Pressurized LPG Storage Tanks on legs (+X)
    for idx, (sx, sy) in enumerate(((5.8, -2.6), (6.4, 4.4))):
        rad = 3.1
        cz = 4.6
        add_sphere(f"HortonSphere_{idx}", (sx, sy, cz), rad, mat_white)
        add_cyl(f"EquatorBand_{idx}", (sx, sy, cz), rad + 0.06, rad + 0.06, 0.22, mat_green, verts=24)
        for a in range(6):
            ang = a * (math.tau / 6.0)
            lx, ly = sx + math.cos(ang) * (rad * 0.78), sy + math.sin(ang) * (rad * 0.78)
            add_cyl(f"SphereLeg_{idx}_{a}", (lx, ly, cz * 0.48), 0.16, 0.16, cz * 0.96, mat_steel, verts=8)

    # Overhead Pipe Rack Corridor
    add_box("PipeRackFrame", (-1.5, -3.5, 4.2), (16.5, 1.8, 0.32), mat_steel, bevel=0.02)
    for py_off, p_mat in ((-0.55, mat_steel), (0.0, mat_green), (0.55, mat_orange)):
        add_cyl(f"ProcessPipe_{py_off}", (-1.5, -3.5 + py_off, 4.65), 0.22, 0.22, 16.8, p_mat, verts=12, rot=(0, math.pi * 0.5, 0))

    # 23m Flare Stack + Glowing Petrochemical Flame
    fx, fy = -9.8, -5.8
    add_cyl("FlareTower", (fx, fy, 11.8), 0.55, 0.22, 22.6, mat_steel, verts=10)
    add_cyl("FlareTip", (fx, fy, 23.3), 0.28, 0.34, 0.8, mat_orange, verts=12)
    add_sphere("FlareFlame", (fx, fy, 24.4), 0.75, mat_flare, scale=(0.75, 0.75, 1.65))

    return export_glb("Landmarks/dangote_refinery_complex.glb")


def build_apapa_port_terminal():
    """8. Apapa / Lekki Deep Sea Port — Ship-to-Shore Container Gantry Crane & Stacked 40ft Shipping Containers."""
    clear_scene()
    mat_quay = make_pbr_mat("QuayConcrete", "#7e8286", roughness=0.80)
    mat_crane_red = make_pbr_mat("GantryRed", "#c81e1e", roughness=0.40, metallic=0.45)
    mat_crane_white = make_pbr_mat("GantryWhite", "#f1f5f9", roughness=0.42, metallic=0.35)
    mat_cable = make_pbr_mat("SteelStay", "#475569", roughness=0.35, metallic=0.85)
    cont_mats = [
        make_pbr_mat("ContMaerskBlue", "#0284c7", roughness=0.52, metallic=0.35),
        make_pbr_mat("ContCmaNavy", "#1e3a8a", roughness=0.52, metallic=0.35),
        make_pbr_mat("ContHapagOrange", "#ea580c", roughness=0.52, metallic=0.35),
        make_pbr_mat("ContEvergreen", "#15803d", roughness=0.52, metallic=0.35),
        make_pbr_mat("ContMscGold", "#d97706", roughness=0.52, metallic=0.35),
    ]

    add_box("QuayApron", (0, 0, 0.22), (25.0, 19.0, 0.44), mat_quay, bevel=0.03)

    # Stacked 40ft shipping containers (8.6m x 2.45m x 2.6m)
    stacks = [
        (-5.8, -3.6, 3), (-5.8, -0.8, 2), (-5.8, 2.0, 3),
        (5.8, -3.6, 2), (5.8, -0.8, 3), (5.8, 2.0, 1),
    ]
    c_idx = 0
    for cx, cy, tiers in stacks:
        for t in range(tiers):
            cm = cont_mats[c_idx % len(cont_mats)]
            c_idx += 1
            add_box(f"Container_{cx}_{cy}_{t}", (cx, cy, 0.44 + 1.30 + t * 2.62), (7.6, 2.42, 2.58), cm, bevel=0.03)

    # Towering Ship-to-Shore (STS) Container Gantry Crane straddling center yard
    portal_w = 7.8
    boom_z = 14.2
    apex_z = 20.2
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            p0 = Vector((sx * 3.2, sy * 4.2, 0.44))
            p1 = Vector((sx * 2.6, sy * 2.8, boom_z))
            add_strut(f"CraneLeg_{sx}_{sy}", p0, p1, 0.34, mat_crane_red, verts=8)
        # Cross portal beam & upper A-frame pylon
        add_box(f"PortalTie_{sx}", (sx * 2.8, 0.0, 7.6), (0.55, 7.2, 0.65), mat_crane_white, bevel=0.02)
        add_strut(f"ApexFront_{sx}", Vector((sx * 2.6, -2.8, boom_z)), Vector((sx * 2.2, 0.0, apex_z)), 0.26, mat_crane_red)
        add_strut(f"ApexBack_{sx}", Vector((sx * 2.6, 2.8, boom_z)), Vector((sx * 2.2, 0.0, apex_z)), 0.26, mat_crane_red)

    # Horizontal outstretched seaside boom (-Y) & landside backreach (+Y)
    add_box("CraneGirderL", (-2.4, -1.8, boom_z), (0.65, 21.5, 0.95), mat_crane_red, bevel=0.02)
    add_box("CraneGirderR", (2.4, -1.8, boom_z), (0.65, 21.5, 0.95), mat_crane_red, bevel=0.02)
    add_box("MachineryHouse", (0.0, 3.6, boom_z + 1.25), (4.6, 5.2, 2.1), mat_crane_white, bevel=0.03)
    add_box("OperatorCab", (0.0, -3.5, boom_z - 1.15), (2.2, 2.4, 1.6), mat_crane_white, bevel=0.03)
    # Forestay & backstay tension cables
    for sx in (-2.2, 2.2):
        add_strut(f"ForeStay_{sx}", Vector((sx, 0.0, apex_z)), Vector((sx, -11.5, boom_z + 0.3)), 0.07, mat_cable)
        add_strut(f"BackStay_{sx}", Vector((sx, 0.0, apex_z)), Vector((sx, 8.2, boom_z + 0.3)), 0.07, mat_cable)

    return export_glb("Landmarks/apapa_port_terminal.glb")


def build_lagos_fuel_station():
    """9. Nigerian Petrol Filling Station — Illuminated canopy, twin PMS/AGO pump islands, price totem & lubes mart."""
    clear_scene()
    mat_apron = make_pbr_mat("StationApron", "#64686e", roughness=0.72)
    mat_white = make_pbr_mat("CanopyWhite", "#f8fafc", roughness=0.32)
    mat_red = make_pbr_mat("MobilRedFascia", "#dc2626", roughness=0.30, metallic=0.20)
    mat_blue = make_pbr_mat("AccentBlue", "#1d4ed8", roughness=0.35, metallic=0.25)
    mat_glass = make_pbr_mat("MartGlass", "#334155", roughness=0.10, metallic=0.55)
    mat_yellow = make_pbr_mat("BollardYellow", "#facc15", roughness=0.38)
    mat_glow = make_pbr_mat("CanopyDownlight", "#ffffff", roughness=0.15, emission_hex="#f8fafc", emission_strength=2.2)

    add_box("ForecourtSlab", (0, 0, 0.10), (19.5, 15.0, 0.20), mat_apron, bevel=0.02)

    # Overhanging Forecourt Canopy (-Y front)
    cz = 5.4
    add_box("CanopyDeck", (-1.2, -1.8, cz), (14.6, 9.2, 0.55), mat_white, bevel=0.03)
    add_box("CanopyRedBand", (-1.2, -1.8, cz + 0.12), (14.8, 9.4, 0.36), mat_red, bevel=0.02)
    add_box("CanopyBlueTrim", (-1.2, -1.8, cz - 0.22), (14.7, 9.3, 0.10), mat_blue, bevel=0.01)

    # Twin Pump Islands + 4 Multi-Nozzle Digital Dispensers + Recessed LED Downlights + Crash Bollards
    for ix in (-4.2, 1.8):
        add_box(f"PumpIsland_{ix}", (ix, -1.8, 0.30), (1.5, 6.8, 0.24), mat_white, bevel=0.03)
        add_cyl(f"CanopyColumn_{ix}", (ix, -1.8, cz * 0.5), 0.28, 0.28, cz - 0.2, mat_white, verts=14)
        add_box(f"Downlight_{ix}", (ix, -1.8, cz - 0.30), (1.2, 5.8, 0.05), mat_glow, bevel=0.01)
        for py in (-3.6, 0.0):
            add_box(f"FuelPump_{ix}_{py}", (ix, py, 1.25), (0.85, 0.58, 1.72), mat_white, bevel=0.03)
            add_box(f"PumpHeader_{ix}_{py}", (ix, py, 1.98), (0.90, 0.62, 0.32), mat_red, bevel=0.02)
            add_box(f"PumpScreen_{ix}_{py}", (ix, py, 1.52), (0.92, 0.36, 0.28), mat_glow, bevel=0.01)
        for by in (-4.8, 1.2):
            add_cyl(f"Bollard_{ix}_{by}", (ix, by, 0.65), 0.09, 0.09, 0.95, mat_yellow, verts=10)

    # Rear Lubes & Convenience Mart Building (+Y)
    add_box("MartBuilding", (-1.0, 5.2, 2.0), (13.6, 3.8, 3.8), mat_white, bevel=0.04)
    add_box("MartParapet", (-1.0, 5.2, 4.05), (14.0, 4.1, 0.42), mat_blue, bevel=0.02)
    add_box("MartStorefront", (-1.0, 3.26, 1.65), (9.8, 0.10, 2.5), mat_glass, bevel=0.01)

    # Roadside Illuminated Price Totem (+X, -Y corner)
    add_box("PriceTotem", (7.8, -5.6, 3.2), (1.55, 0.42, 6.2), mat_red, bevel=0.04)
    add_box("TotemLedBoard", (7.8, -5.6, 4.2), (1.25, 0.48, 2.4), mat_glow, bevel=0.01)

    return export_glb("Landmarks/lagos_fuel_station.glb")


def build_lagos_shopping_mall():
    """10. Contemporary Lagos Shopping Mall — Curved glass rotunda atrium, terracotta fins & skylight dome."""
    clear_scene()
    mat_stone = make_pbr_mat("MallLimestone", "#e5dfd5", roughness=0.52)
    mat_terra = make_pbr_mat("MallTerracotta", "#b84a27", roughness=0.46)
    mat_glass = make_pbr_mat("AtriumGlass", "#285e82", roughness=0.08, metallic=0.58)
    mat_steel = make_pbr_mat("SpaceFrameSteel", "#cbd5e1", roughness=0.30, metallic=0.84)
    mat_glow = make_pbr_mat("RetailLightbox", "#fef3c7", roughness=0.20, emission_hex="#fde68a", emission_strength=1.8)

    # Wide 2-wing retail hall + terracotta architectural fins
    add_box("MallMainHall", (0, 1.2, 5.6), (24.5, 15.8, 11.2), mat_stone, bevel=0.05)
    add_box("UpperCrownBand", (0, 1.2, 11.4), (25.2, 16.4, 0.75), mat_terra, bevel=0.03)
    for fx in (-9.8, -7.2, 7.2, 9.8):
        add_box(f"FacadeFin_{fx}", (fx, -6.75, 5.8), (0.45, 0.65, 9.8), mat_terra, bevel=0.02)
    for lx in (-8.5, 8.5):
        add_box(f"CinemaLightbox_{lx}", (lx, -6.74, 6.8), (2.2, 0.12, 3.8), mat_glow, bevel=0.01)

    # Projecting Curved Double-Height Glazed Entrance Rotunda (-Y) + Skylight Dome
    add_cyl("EntranceRotunda", (0, -5.8, 5.2), 5.6, 5.6, 10.4, mat_glass, verts=24)
    for ring_z in (3.6, 7.2, 10.4):
        add_cyl(f"RotundaMullionRing_{ring_z}", (0, -5.8, ring_z), 5.72, 5.72, 0.24, mat_steel, verts=24)
    add_sphere("AtriumSkylightDome", (0, -5.8, 10.4), 5.2, mat_glass, scale=(1.0, 1.0, 0.45), upper_hemi_only=True)
    add_box("EntryCanopy", (0, -10.8, 3.6), (8.8, 2.8, 0.36), mat_steel, bevel=0.02)

    return export_glb("Landmarks/lagos_shopping_mall.glb")


def build_cable_stayed_pylon():
    """11. Lekki–Ikoyi / Five Cowrie Creek Monumental Diamond Cable-Stayed Bridge Pylon (clear 24m road span along Y)."""
    clear_scene()
    mat_white = make_pbr_mat("PylonWhiteConcrete", "#f4f6f8", roughness=0.38)
    mat_cable = make_pbr_mat("BridgeStayCable", "#cbd5e1", roughness=0.28, metallic=0.88)
    mat_beacon = make_pbr_mat("PylonBeacon", "#ef4444", roughness=0.2, emission_hex="#ff2a2a", emission_strength=3.0)

    # Clear span across X (-12.5m .. +12.5m clear for bridge carriageway running along Y / Unity Z!)
    leg_x = 12.6
    shoulder_x = 4.2
    shoulder_z = 21.0
    apex_z = 35.5

    for sx in (-1.0, 1.0):
        # Lower inclined pier leg (z = 0..21) -> converges inward above clearance envelope (21..35.5)
        add_strut(f"LowerPylonLeg_{sx}", Vector((sx * leg_x, 0, 0)), Vector((sx * shoulder_x, 0, shoulder_z)), 1.05, mat_white, verts=8)
        add_strut(f"UpperPylonArm_{sx}", Vector((sx * shoulder_x, 0, shoulder_z)), Vector((0.0, 0, apex_z)), 0.92, mat_white, verts=8)

    # High cross-strut Portal Beam at z = 20.5m (12.5m above an 8m deck = plenty of headroom for tallest trucks!)
    add_box("HighPortalStrut", (0, 0, shoulder_z - 0.4), (shoulder_x * 2.3, 1.8, 1.5), mat_white, bevel=0.05)
    add_cyl("PylonSpireTip", (0, 0, apex_z + 1.8), 0.75, 0.18, 3.6, mat_white, verts=8)
    add_sphere("AviationLight", (0, 0, apex_z + 3.7), 0.28, mat_beacon)

    # 16 Symmetrical Fanning Steel Stay-Cables anchoring to outer barrier lines (x = +-11.2, z = 8.4m deck level)
    for side_y in (-1.0, 1.0):
        for i, dist_y in enumerate((9.0, 16.5, 24.0, 31.5)):
            anch_z = apex_z - 1.2 - i * 2.1
            for sx in (-1.0, 1.0):
                top_pt = Vector((sx * (0.4 + i * 0.35), 0.0, anch_z))
                deck_pt = Vector((sx * 11.4, side_y * dist_y, 8.4))
                add_strut(f"StayCable_{side_y}_{i}_{sx}", top_pt, deck_pt, 0.065, mat_cable, verts=6)

    return export_glb("Landmarks/cable_stayed_pylon.glb")


def build_lekki_toll_canopy():
    """12. Lekki Admiralty Gull-Wing Overhead Space-Frame Toll Canopy (road runs along X or Z; built spanning X)."""
    clear_scene()
    mat_white = make_pbr_mat("TollWingWhite", "#f1f5f9", roughness=0.34, metallic=0.22)
    mat_blue = make_pbr_mat("LasgTollBlue", "#0284c7", roughness=0.32, metallic=0.35)
    mat_steel = make_pbr_mat("TrussSteel", "#64748b", roughness=0.35, metallic=0.82)
    mat_green = make_pbr_mat("LaneOpenLed", "#22c55e", roughness=0.2, emission_hex="#22c55e", emission_strength=2.8)

    # Curved gull-wing canopy roof centered at z = 0..2.2 (placed overhead at y=5.8m with addCollider=false)
    segs = 12
    span = 34.0
    for i in range(segs):
        u0 = (i / segs) - 0.5
        u1 = ((i + 1) / segs) - 0.5
        x_mid = ((u0 + u1) * 0.5) * span
        arch_z = 0.85 * math.cos(((u0 + u1) * 0.5) * math.pi)
        tilt = -0.18 * math.sin(((u0 + u1) * 0.5) * math.pi)
        add_box(f"WingSeg_{i}", (x_mid, 0, 0.9 + arch_z), (span / segs + 0.12, 8.6, 0.32), mat_white, bevel=0.02, rot=(0, tilt, 0))

    add_box("BlueFasciaFront", (0, -4.35, 1.35), (span + 0.4, 0.22, 0.68), mat_blue, bevel=0.02)
    add_box("BlueFasciaBack", (0, 4.35, 1.35), (span + 0.4, 0.22, 0.68), mat_blue, bevel=0.02)
    add_cyl("SpaceTrussSpine", (0, 0, 0.45), 0.18, 0.18, span, mat_steel, verts=10, rot=(0, math.pi * 0.5, 0))

    for lx in (-11.0, -3.8, 3.8, 11.0):
        add_box(f"LaneSign_{lx}", (lx, -4.48, 1.35), (1.35, 0.12, 0.46), mat_green, bevel=0.01)
        add_box(f"LaneSignB_{lx}", (lx, 4.48, 1.35), (1.35, 0.12, 0.46), mat_green, bevel=0.01)

    return export_glb("Landmarks/lekki_toll_canopy.glb")


# ==============================================================================
# 4. RICH 3D ENTERABLE INTERIOR SETPIECES (10 DETAILED MODELS)
# ==============================================================================

def build_home_bed_wardrobe():
    """1. Lagos Bedroom Suite — Carved headboard, quilted mattress, pillows, Ankara throw, lamps & wardrobe."""
    clear_scene()
    mat_wood = make_pbr_mat("MahoganyWood", "#54321d", roughness=0.45)
    mat_sheet = make_pbr_mat("CrispLinenWhite", "#f4f4f0", roughness=0.72)
    mat_ankara = make_pbr_mat("AnkaraGoldThrow", "#d97706", roughness=0.62)
    mat_emerald = make_pbr_mat("AnkaraEmeraldTrim", "#0f766e", roughness=0.60)
    mat_brass = make_pbr_mat("LampBrass", "#d4af37", roughness=0.25, metallic=0.85)
    mat_shade = make_pbr_mat("WarmLampshade", "#ffedd5", roughness=0.4, emission_hex="#ffbe55", emission_strength=1.9)

    # Bed frame & carved headboard (+Y back)
    add_box("BedPlatform", (-0.55, 0.0, 0.26), (2.15, 2.25, 0.32), mat_wood, bevel=0.02)
    add_box("Headboard", (-0.55, 1.08, 0.78), (2.25, 0.12, 1.15), mat_wood, bevel=0.03)
    add_box("Mattress", (-0.55, -0.02, 0.54), (1.98, 2.08, 0.28), mat_sheet, bevel=0.06)
    add_box("AnkaraDuvet", (-0.55, -0.36, 0.57), (2.02, 1.28, 0.27), mat_ankara, bevel=0.05)
    add_box("EmeraldRunner", (-0.55, -0.62, 0.59), (2.04, 0.44, 0.26), mat_emerald, bevel=0.03)
    for px in (-1.02, -0.08):
        add_box(f"Pillow_{px}", (px, 0.72, 0.74), (0.76, 0.44, 0.16), mat_sheet, bevel=0.05, rot=(0.15, 0, 0))

    # Twin nightstands + warm glowing brass bedside lamps
    for nx in (-1.92, 0.82):
        add_box(f"Nightstand_{nx}", (nx, 0.82, 0.30), (0.48, 0.46, 0.58), mat_wood, bevel=0.02)
        add_cyl(f"LampBase_{nx}", (nx, 0.82, 0.68), 0.08, 0.03, 0.20, mat_brass, verts=12)
        add_cyl(f"LampShade_{nx}", (nx, 0.82, 0.86), 0.16, 0.10, 0.22, mat_shade, verts=14)

    # Standing 2-Door Mahogany Wardrobe (+X side)
    add_box("WardrobeBody", (1.68, 0.52, 1.02), (0.98, 0.62, 2.02), mat_wood, bevel=0.025)
    add_box("WardrobeDoorL", (1.44, 0.20, 1.04), (0.44, 0.03, 1.82), mat_wood, bevel=0.01)
    add_box("WardrobeDoorR", (1.92, 0.20, 1.04), (0.44, 0.03, 1.82), mat_wood, bevel=0.01)
    add_cyl("HandleL", (1.61, 0.17, 1.02), 0.012, 0.012, 0.22, mat_brass, verts=8)
    add_cyl("HandleR", (1.75, 0.17, 1.02), 0.012, 0.012, 0.22, mat_brass, verts=8)

    return export_glb("Interiors/home_bed_wardrobe.glb")


def build_lagos_kitchen_unit():
    """2. Nigerian Kitchen Unit — Counter, sink, 4-burner gas stove, steaming Party Jollof pot, fridge & LPG cylinder."""
    clear_scene()
    mat_cab = make_pbr_mat("KitchenTeak", "#7c4a27", roughness=0.48)
    mat_granite = make_pbr_mat("BlackGraniteTop", "#1e2229", roughness=0.18, metallic=0.20)
    mat_steel = make_pbr_mat("BrushedStainless", "#cbd5e1", roughness=0.25, metallic=0.88)
    mat_jollof = make_pbr_mat("SmokyJollofRed", "#c2410c", roughness=0.55)
    mat_flame = make_pbr_mat("BlueGasBurner", "#38bdf8", roughness=0.2, emission_hex="#0ea5e9", emission_strength=2.5)
    mat_lpg = make_pbr_mat("CampGasBlue", "#1d4ed8", roughness=0.36, metallic=0.45)

    # Base cabinets + black granite countertop + upper wall cupboards
    add_box("BaseCabinet", (-0.35, 0.0, 0.44), (2.25, 0.68, 0.86), mat_cab, bevel=0.02)
    add_box("GraniteCounter", (-0.35, -0.02, 0.90), (2.32, 0.74, 0.06), mat_granite, bevel=0.015)
    add_box("UpperCabinet", (-0.35, 0.16, 1.82), (2.20, 0.38, 0.62), mat_cab, bevel=0.02)

    # Stainless sink basin & gooseneck chrome faucet (-X)
    add_box("SinkBasin", (-0.98, -0.02, 0.92), (0.68, 0.48, 0.05), mat_steel, bevel=0.015)
    add_cyl("FaucetNeck", (-0.98, 0.22, 1.08), 0.018, 0.016, 0.30, mat_steel, verts=10)

    # 4-Burner Gas Hob + Glowing Blue Burner Rings + Aluminum Party Jollof Pot (+X)
    add_box("GasHob", (0.22, -0.02, 0.94), (0.68, 0.54, 0.04), mat_steel, bevel=0.01)
    for bx in (0.06, 0.38):
        for by in (-0.15, 0.11):
            add_cyl(f"Burner_{bx}_{by}", (bx, by, 0.97), 0.075, 0.075, 0.02, mat_flame, verts=14)
    add_cyl("JollofPot", (0.06, -0.15, 1.12), 0.17, 0.19, 0.26, mat_steel, verts=18)
    add_cyl("JollofRiceTop", (0.06, -0.15, 1.23), 0.17, 0.17, 0.04, mat_jollof, verts=16)

    # Double-Door Silver Fridge-Freezer (+1.18X) + Blue LPG Gas Cylinder (-1.68X)
    add_box("FridgeFreezer", (1.18, 0.02, 0.92), (0.72, 0.70, 1.82), mat_steel, bevel=0.03)
    add_cyl("GasCylinder", (-1.68, 0.05, 0.36), 0.17, 0.17, 0.68, mat_lpg, verts=16)

    return export_glb("Interiors/lagos_kitchen_unit.glb")


def build_lounge_tv_sectional():
    """3. Lagos Living Room & VIP Lounge — L-shaped sectional sofa, glass coffee table, 65-inch glowing TV & speakers."""
    clear_scene()
    mat_leather = make_pbr_mat("CognacLeather", "#6e3b23", roughness=0.42)
    mat_gold = make_pbr_mat("AccentGoldPillow", "#eab308", roughness=0.58)
    mat_wood = make_pbr_mat("WalnutConsole", "#3e2618", roughness=0.40)
    mat_glass = make_pbr_mat("TableGlass", "#648ca8", roughness=0.06, metallic=0.45)
    mat_black = make_pbr_mat("SpeakerMatte", "#14161a", roughness=0.45, metallic=0.35)
    mat_screen = make_pbr_mat("TvBroadcastGlow", "#38bdf8", roughness=0.12, emission_hex="#38bdf8", emission_strength=1.5)
    mat_plant = make_pbr_mat("IndoorPalmGreen", "#2e7d32", roughness=0.50)

    # L-Shaped Sectional Sofa (facing +Y toward TV wall, or -Y — let's put TV on +Y back wall and sofa facing +Y!)
    add_box("SofaMainSeat", (-0.15, -0.85, 0.24), (2.45, 0.88, 0.38), mat_leather, bevel=0.05)
    add_box("SofaMainBack", (-0.15, -1.22, 0.56), (2.45, 0.22, 0.62), mat_leather, bevel=0.05)
    add_box("SofaChaise", (-1.05, -0.15, 0.24), (0.78, 1.45, 0.38), mat_leather, bevel=0.05)
    for px in (-0.95, -0.15, 0.68):
        add_box(f"ThrowPillow_{px}", (px, -1.04, 0.56), (0.38, 0.16, 0.36), mat_gold, bevel=0.04, rot=(-0.22, 0, 0.12))

    # Walnut & Glass Coffee Table in center
    add_box("CoffeeTableFrame", (0.15, 0.05, 0.18), (1.28, 0.68, 0.32), mat_wood, bevel=0.02)
    add_box("CoffeeTableGlass", (0.15, 0.05, 0.36), (1.36, 0.74, 0.04), mat_glass, bevel=0.01)

    # Media Console + 65" Widescreen TV + Twin Floor-Standing Hi-Fi Speakers + Potted Plant (+Y)
    add_box("MediaConsole", (0.0, 1.15, 0.26), (2.20, 0.46, 0.48), mat_wood, bevel=0.02)
    add_box("TvBezel", (0.0, 1.18, 1.06), (1.68, 0.07, 0.96), mat_black, bevel=0.015)
    add_box("TvScreen", (0.0, 1.14, 1.06), (1.58, 0.02, 0.88), mat_screen, bevel=0.005)
    for sx in (-1.32, 1.32):
        add_box(f"TowerSpeaker_{sx}", (sx, 1.15, 0.58), (0.28, 0.32, 1.14), mat_black, bevel=0.02)
    add_cyl("PlantPot", (1.68, 0.95, 0.24), 0.18, 0.22, 0.46, mat_gold, verts=14)
    add_sphere("IndoorFoliage", (1.68, 0.95, 0.78), 0.38, mat_plant, scale=(0.9, 0.9, 1.35))

    return export_glb("Interiors/lounge_tv_sectional.glb")


def build_gym_boxing_ring():
    """4. Championship Boxing Ring & Weight Rack — Canvas apron, 4 padded corners, 3-tier tensioned ropes & dumbbells."""
    clear_scene()
    mat_apron = make_pbr_mat("RingApronNavy", "#1e3a8a", roughness=0.62)
    mat_canvas = make_pbr_mat("RingCanvas", "#e2e8f0", roughness=0.75)
    mat_red = make_pbr_mat("RedCornerPad", "#dc2626", roughness=0.45)
    mat_blue = make_pbr_mat("BlueCornerPad", "#2563eb", roughness=0.45)
    mat_rope = make_pbr_mat("RingRopeWhite", "#f8fafc", roughness=0.55)
    mat_iron = make_pbr_mat("CastIronWeights", "#1f2328", roughness=0.42, metallic=0.78)

    # Raised Boxing Ring Platform (-0.45X)
    rx, ry = -0.45, 0.0
    rw = 2.85
    add_box("RingApron", (rx, ry, 0.22), (rw, rw, 0.44), mat_apron, bevel=0.02)
    add_box("RingCanvasTop", (rx, ry, 0.45), (rw - 0.08, rw - 0.08, 0.04), mat_canvas, bevel=0.01)

    hw = rw * 0.46
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            c_mat = mat_red if (sx * sy > 0) else mat_blue
            add_cyl(f"CornerPost_{sx}_{sy}", (rx + sx * hw, ry + sy * hw, 0.98), 0.055, 0.055, 1.15, mat_iron, verts=10)
            add_box(f"CornerPad_{sx}_{sy}", (rx + sx * (hw - 0.07), ry + sy * (hw - 0.07), 1.02), (0.14, 0.14, 0.92), c_mat, bevel=0.03)

    # 3-Tier Tensioned Ropes (Red, White, Blue)
    for rz, rmat in ((0.74, mat_blue), (1.02, mat_rope), (1.30, mat_red)):
        for sy in (-1.0, 1.0):
            add_cyl(f"RopeX_{rz}_{sy}", (rx, ry + sy * hw, rz), 0.018, 0.018, hw * 2.0, rmat, verts=8, rot=(0, math.pi * 0.5, 0))
        for sx in (-1.0, 1.0):
            add_cyl(f"RopeY_{rz}_{sx}", (rx + sx * hw, ry, rz), 0.018, 0.018, hw * 2.0, rmat, verts=8, rot=(math.pi * 0.5, 0, 0))

    # Adjacent Barbell Bench-Press & Dumbbell Rack (+1.55X)
    bx = 1.52
    add_box("BenchPad", (bx, -0.25, 0.42), (0.36, 1.25, 0.08), mat_red, bevel=0.02)
    add_box("BenchLegF", (bx, -0.72, 0.20), (0.34, 0.08, 0.40), mat_iron, bevel=0.01)
    add_box("BenchLegB", (bx, 0.25, 0.52), (0.58, 0.08, 1.02), mat_iron, bevel=0.01)
    add_cyl("BarbellShaft", (bx, 0.25, 0.96), 0.018, 0.018, 1.65, mat_rope, verts=10, rot=(0, math.pi * 0.5, 0))
    for wx in (-0.68, -0.60, 0.60, 0.68):
        add_cyl(f"WeightPlate_{wx}", (bx + wx, 0.25, 0.96), 0.20, 0.20, 0.04, mat_iron, verts=16, rot=(0, math.pi * 0.5, 0))

    return export_glb("Interiors/gym_boxing_ring.glb")


def build_club_dj_stage():
    """5. Afrobeats Nightclub DJ Booth & Stage — Neon equalizer booth, CDJ decks, club subwoofers & RGBW lighting truss."""
    clear_scene()
    mat_dark = make_pbr_mat("ClubMatteBlack", "#12131a", roughness=0.42, metallic=0.45)
    mat_truss = make_pbr_mat("TrussAluminum", "#94a3b8", roughness=0.28, metallic=0.88)
    mat_magenta = make_pbr_mat("NeonMagenta", "#ec4899", roughness=0.2, emission_hex="#f43f5e", emission_strength=3.0)
    mat_cyan = make_pbr_mat("NeonCyan", "#06b6d4", roughness=0.2, emission_hex="#06b6d4", emission_strength=3.0)
    mat_gold = make_pbr_mat("NeonGold", "#f59e0b", roughness=0.2, emission_hex="#f59e0b", emission_strength=2.6)

    # Raised DJ Stage Riser + Booth Console
    add_box("StageRiser", (0, 0, 0.14), (3.6, 1.85, 0.28), mat_dark, bevel=0.02)
    add_box("DjBoothConsole", (0, -0.15, 0.76), (2.15, 0.78, 0.96), mat_dark, bevel=0.03)

    # Glowing LED Equalizer Bars across front of DJ Booth (-Y)
    eq_heights = (0.42, 0.72, 0.58, 0.82, 0.48, 0.76, 0.38)
    for idx, eh in enumerate(eq_heights):
        ex = -0.78 + idx * 0.26
        em = mat_magenta if idx % 2 == 0 else mat_cyan
        add_box(f"EqBar_{idx}", (ex, -0.55, 0.42 + eh * 0.5), (0.14, 0.04, eh), em, bevel=0.01)

    # Twin CDJ Turntable Platters + Mixer + Laptop on Stand
    for dx in (-0.48, 0.48):
        add_cyl(f"CdjPlatter_{dx}", (dx, -0.15, 1.27), 0.19, 0.19, 0.04, mat_cyan, verts=18)
    add_box("ClubMixer", (0.0, -0.15, 1.26), (0.36, 0.38, 0.05), mat_dark, bevel=0.01)
    add_box("DjLaptop", (0.0, 0.12, 1.46), (0.38, 0.03, 0.26), mat_magenta, bevel=0.01, rot=(-0.35, 0, 0))

    # Left & Right Towering Club Line-Array Subwoofer Stacks
    for sx in (-1.45, 1.45):
        add_box(f"SubStack_{sx}", (sx, -0.05, 1.05), (0.68, 0.72, 1.55), mat_dark, bevel=0.03)
        for cz in (0.68, 1.32):
            add_cyl(f"WooferRing_{sx}_{cz}", (sx, -0.42, cz), 0.22, 0.20, 0.04, mat_gold, verts=18, rot=(math.pi * 0.5, 0, 0))

    # Overhead Concert Lighting Truss + 4 Glowing Stage Spotlights
    for sx in (-1.68, 1.68):
        add_cyl(f"TrussPost_{sx}", (sx, 0.45, 1.48), 0.05, 0.05, 2.68, mat_truss, verts=10)
    add_cyl("OverheadTruss", (0, 0.45, 2.78), 0.06, 0.06, 3.55, mat_truss, verts=10, rot=(0, math.pi * 0.5, 0))
    for lx, lm in ((-1.1, mat_magenta), (-0.38, mat_cyan), (0.38, mat_gold), (1.1, mat_magenta)):
        add_cyl(f"StageSpot_{lx}", (lx, 0.42, 2.62), 0.10, 0.08, 0.24, lm, verts=12, rot=(0.45, 0, 0))

    return export_glb("Interiors/club_dj_stage.glb")


def build_snooker_ludo_set():
    """6. Championship Snooker & Nigerian Ludo Table Set — Emerald baize, brass pockets, balls, cues & Ludo board."""
    clear_scene()
    mat_mahogany = make_pbr_mat("SnookerMahogany", "#5a2d18", roughness=0.36)
    mat_baize = make_pbr_mat("EmeraldBaize", "#0d7a3e", roughness=0.78)
    mat_brass = make_pbr_mat("PocketBrass", "#d4af37", roughness=0.25, metallic=0.88)
    mat_cue = make_pbr_mat("MapleCue", "#e6c79c", roughness=0.40)
    mat_red = make_pbr_mat("BallRed", "#dc2626", roughness=0.12)
    mat_yellow = make_pbr_mat("LudoYellow", "#eab308", roughness=0.35)
    mat_blue = make_pbr_mat("LudoBlue", "#2563eb", roughness=0.35)
    mat_white = make_pbr_mat("CueBallWhite", "#f8fafc", roughness=0.10)

    # 6-Legged Mahogany Snooker Table (-0.35X)
    tx = -0.35
    add_box("SnookerApron", (tx, 0.0, 0.74), (1.48, 2.68, 0.18), mat_mahogany, bevel=0.03)
    add_box("BaizeBed", (tx, 0.0, 0.84), (1.28, 2.48, 0.04), mat_baize, bevel=0.01)
    # Cushioned rails
    for sx in (-0.69, 0.69):
        add_box(f"RailLong_{sx}", (tx + sx, 0.0, 0.88), (0.11, 2.52, 0.07), mat_mahogany, bevel=0.02)
    for sy in (-1.29, 1.29):
        add_box(f"RailShort_{sy}", (tx, sy, 0.88), (1.48, 0.11, 0.07), mat_mahogany, bevel=0.02)
    # 6 Turned legs & brass corner pocket plates
    for lx in (-0.62, 0.62):
        for ly in (-1.18, 0.0, 1.18):
            add_cyl(f"TableLeg_{lx}_{ly}", (tx + lx, ly, 0.36), 0.07, 0.045, 0.72, mat_mahogany, verts=12)
            add_cyl(f"BrassPocket_{lx}_{ly}", (tx + lx * 1.06, ly * 1.05, 0.90), 0.08, 0.08, 0.05, mat_brass, verts=12)

    # Billiard balls + resting maple cue sticks
    add_sphere("CueBall", (tx, -0.68, 0.895), 0.034, mat_white)
    for r in range(3):
        for c in range(r + 1):
            bx = tx + (c - r * 0.5) * 0.072
            by = 0.55 + r * 0.064
            add_sphere(f"RedBall_{r}_{c}", (bx, by, 0.895), 0.034, mat_red)
    add_cyl("CueStick1", (tx - 0.32, -0.15, 0.90), 0.010, 0.006, 1.45, mat_cue, verts=8, rot=(math.pi * 0.5, 0, 0.14))

    # Side Nigerian Ludo Game Table (+0.95X) with 4-quadrant Red/Blue/Yellow/Green Ludo Board
    lx_t = 0.95
    add_box("LudoTable", (lx_t, 0.0, 0.68), (0.68, 0.68, 0.05), mat_mahogany, bevel=0.015)
    add_cyl("LudoPedestal", (lx_t, 0.0, 0.34), 0.08, 0.22, 0.68, mat_mahogany, verts=12)
    for qx, qy, qm in ((-0.13, -0.13, mat_red), (0.13, -0.13, mat_blue), (-0.13, 0.13, mat_yellow), (0.13, 0.13, mat_baize)):
        add_box(f"LudoQuad_{qx}_{qy}", (lx_t + qx, qy, 0.715), (0.24, 0.24, 0.02), qm, bevel=0.005)

    return export_glb("Interiors/snooker_ludo_set.glb")


def build_cyber_server_desk():
    """7. Cyber Café 42U Server Rack & Dual-Monitor Coding Workstation."""
    clear_scene()
    mat_rack = make_pbr_mat("ServerChassisBlack", "#14171c", roughness=0.40, metallic=0.68)
    mat_desk = make_pbr_mat("DeskOak", "#8a5a36", roughness=0.46)
    mat_screen = make_pbr_mat("CodeMonitorGlow", "#0ea5e9", roughness=0.14, emission_hex="#38bdf8", emission_strength=1.8)
    mat_led_g = make_pbr_mat("ServerLedGreen", "#22c55e", roughness=0.2, emission_hex="#22c55e", emission_strength=2.8)
    mat_led_a = make_pbr_mat("ServerLedAmber", "#f59e0b", roughness=0.2, emission_hex="#f59e0b", emission_strength=2.4)

    # 42U Server Rack (-0.82X) with glowing blade status strips
    add_box("ServerRack42U", (-0.82, 0.12, 0.98), (0.68, 0.85, 1.94), mat_rack, bevel=0.025)
    for b_idx, bz in enumerate(np.linspace(0.32, 1.72, 7)):
        lm = mat_led_g if b_idx % 3 != 0 else mat_led_a
        add_box(f"ServerBladeLed_{b_idx}", (-0.82, -0.31, float(bz)), (0.48, 0.02, 0.04), lm, bevel=0.005)

    # Developer Workstation Desk (+0.38X) + Dual Monitors + Keyboard + UPS + Ergonomic Chair
    dx = 0.38
    add_box("TechDeskTop", (dx, 0.12, 0.74), (1.48, 0.74, 0.05), mat_desk, bevel=0.015)
    for lx in (dx - 0.66, dx + 0.66):
        add_box(f"DeskFrame_{lx:.2f}", (lx, 0.12, 0.36), (0.06, 0.68, 0.72), mat_rack, bevel=0.01)
    for mx, yaw in ((dx - 0.34, 0.16), (dx + 0.34, -0.16)):
        add_box(f"Monitor_{mx:.2f}", (mx, 0.32, 1.06), (0.62, 0.04, 0.38), mat_rack, bevel=0.01, rot=(0, 0, yaw))
        add_box(f"Screen_{mx:.2f}", (mx, 0.295, 1.06), (0.58, 0.01, 0.34), mat_screen, bevel=0.004, rot=(0, 0, yaw))
    add_box("MechKeyboard", (dx, -0.05, 0.78), (0.42, 0.15, 0.025), mat_rack, bevel=0.006)
    add_box("UpsStabilizer", (dx + 0.48, 0.22, 0.16), (0.22, 0.36, 0.30), mat_rack, bevel=0.015)
    # Swivel chair (-Y side)
    add_cyl("ChairBase", (dx, -0.48, 0.22), 0.24, 0.05, 0.42, mat_rack, verts=10)
    add_box("ChairSeat", (dx, -0.48, 0.46), (0.48, 0.46, 0.07), mat_rack, bevel=0.02)
    add_box("ChairBack", (dx, -0.68, 0.78), (0.46, 0.06, 0.56), mat_rack, bevel=0.02)

    return export_glb("Interiors/cyber_server_desk.glb")


def build_bank_teller_vault():
    """8. CBN / RiseBank Armored Circular Vault Door & Bulletproof Marble Teller Counter."""
    clear_scene()
    mat_steel = make_pbr_mat("VaultBrushedSteel", "#b8c2cc", roughness=0.22, metallic=0.92)
    mat_dark_steel = make_pbr_mat("VaultFrameGunmetal", "#334155", roughness=0.32, metallic=0.84)
    mat_brass = make_pbr_mat("BankBrass", "#d4af37", roughness=0.24, metallic=0.88)
    mat_marble = make_pbr_mat("CounterCarrara", "#ebe7df", roughness=0.22)
    mat_glass = make_pbr_mat("BulletproofGlass", "#6796b8", roughness=0.06, metallic=0.42)
    mat_led = make_pbr_mat("BiometricGreen", "#10b981", roughness=0.2, emission_hex="#10b981", emission_strength=2.5)

    # Massive Circular Armored Bank Vault Door (+Y rear, -0.85X)
    vx, vy = -0.85, 0.55
    add_box("VaultWallFrame", (vx, vy, 1.25), (2.65, 0.38, 2.50), mat_dark_steel, bevel=0.03)
    add_cyl("VaultDoorDisc", (vx, vy - 0.22, 1.25), 1.05, 1.05, 0.26, mat_steel, verts=28, rot=(math.pi * 0.5, 0, 0))
    add_cyl("VaultHingeBar", (vx + 1.08, vy - 0.28, 1.25), 0.11, 0.11, 1.95, mat_steel, verts=14)
    add_cyl("SpokeHub", (vx, vy - 0.38, 1.25), 0.22, 0.22, 0.12, mat_brass, verts=16, rot=(math.pi * 0.5, 0, 0))
    for s in range(6):
        ang = s * (math.pi / 3.0)
        add_cyl(f"LockSpoke_{s}", (vx, vy - 0.40, 1.25), 0.025, 0.025, 0.92, mat_brass, verts=8, rot=(0, ang, 0))
    add_box("BiometricScanner", (vx - 1.15, vy - 0.21, 1.32), (0.18, 0.06, 0.28), mat_led, bevel=0.01)

    # Polished Marble & Brass Bulletproof Teller Counter (+1.05X)
    cx = 1.05
    add_box("TellerCounterBase", (cx, -0.25, 0.54), (2.15, 0.72, 1.08), mat_marble, bevel=0.025)
    add_box("BrassPlinth", (cx, -0.25, 0.06), (2.19, 0.76, 0.12), mat_brass, bevel=0.01)
    add_box("BulletproofScreen", (cx, -0.25, 1.56), (2.05, 0.04, 0.95), mat_glass, bevel=0.005)
    for px in (cx - 0.98, cx, cx + 0.98):
        add_cyl(f"TellerMullion_{px:.2f}", (px, -0.25, 1.56), 0.03, 0.03, 0.98, mat_brass, verts=10)

    return export_glb("Interiors/bank_teller_vault.glb")


def build_restaurant_buka_set():
    """9. Chicken Republic / Lagos Buka — Heated glass Jollof/Dodo display counter, menu lightbox & diner booth."""
    clear_scene()
    mat_red = make_pbr_mat("DinerCrimson", "#c62828", roughness=0.38)
    mat_oak = make_pbr_mat("WarmOak", "#9a6338", roughness=0.48)
    mat_steel = make_pbr_mat("BainMarieSteel", "#cbd5e1", roughness=0.26, metallic=0.85)
    mat_glass = make_pbr_mat("DisplayGlass", "#93c5fd", roughness=0.08, metallic=0.35)
    mat_jollof = make_pbr_mat("TrayJollof", "#d9480f", roughness=0.58)
    mat_gold = make_pbr_mat("TrayDodoGold", "#f59e0b", roughness=0.45)
    mat_menu = make_pbr_mat("MenuLightboxGlow", "#fef08a", roughness=0.2, emission_hex="#fde047", emission_strength=1.9)

    # Heated Glass Food Counter (-0.75X) + Food Trays + Overhead Illuminated Menu Board
    fx = -0.75
    add_box("ServiceCounter", (fx, 0.15, 0.48), (2.05, 0.78, 0.96), mat_red, bevel=0.025)
    add_box("CounterSteelTop", (fx, 0.15, 0.98), (2.10, 0.82, 0.05), mat_steel, bevel=0.01)
    add_box("SneezeGuardGlass", (fx - 0.25, -0.18, 1.26), (1.42, 0.04, 0.52), mat_glass, bevel=0.005, rot=(0.18, 0, 0))
    for tx, fm in ((fx - 0.68, mat_jollof), (fx - 0.25, mat_gold), (fx + 0.18, mat_red)):
        add_box(f"FoodTray_{tx:.2f}", (tx, 0.15, 1.03), (0.36, 0.46, 0.06), fm, bevel=0.01)
    add_box("PosRegister", (fx + 0.72, 0.12, 1.16), (0.34, 0.28, 0.30), mat_steel, bevel=0.015)
    add_box("OverheadMenuBoard", (fx, 0.45, 2.08), (2.05, 0.12, 0.58), mat_menu, bevel=0.015, rot=(0.15, 0, 0))

    # Diner Booth Seating (+1.05X)
    bx = 1.05
    add_box("DinerTable", (bx, 0.0, 0.74), (0.95, 0.72, 0.05), mat_oak, bevel=0.015)
    add_cyl("DinerTablePost", (bx, 0.0, 0.36), 0.07, 0.20, 0.72, mat_steel, verts=12)
    for sy in (-0.68, 0.68):
        add_box(f"BoothSeat_{sy}", (bx, sy, 0.26), (0.98, 0.46, 0.42), mat_red, bevel=0.04)
        add_box(f"BoothBack_{sy}", (bx, sy + (0.20 if sy > 0 else -0.20), 0.64), (0.98, 0.14, 0.58), mat_red, bevel=0.04)

    return export_glb("Interiors/restaurant_buka_set.glb")


def build_worship_sanctuary_set():
    """10. Cathedral / Mosque Sanctuary Set — Dais, mahogany lectern/pulpit, polished pews, stained backdrop & chandelier."""
    clear_scene()
    mat_wood = make_pbr_mat("SanctuaryMahogany", "#4e2a18", roughness=0.40)
    mat_carpet = make_pbr_mat("SanctuaryCrimson", "#991b1b", roughness=0.78)
    mat_gold = make_pbr_mat("ChandelierGold", "#eab308", roughness=0.22, metallic=0.88)
    mat_glow = make_pbr_mat("ChandelierCandleGlow", "#fff7ed", roughness=0.2, emission_hex="#ffd166", emission_strength=2.6)
    mat_stained = make_pbr_mat("AltarStainedTriptych", "#f59e0b", roughness=0.18, emission_hex="#f59e0b", emission_strength=1.6)

    # Raised Sanctuary Dais + Pulpit/Lectern + Arched Stained Triptych (+Y)
    add_box("AltarDais", (0, 0.85, 0.14), (3.4, 1.65, 0.28), mat_carpet, bevel=0.02)
    add_box("PulpitPillar", (0, 0.52, 0.78), (0.62, 0.46, 1.02), mat_wood, bevel=0.025)
    add_box("PulpitDesk", (0, 0.50, 1.32), (0.76, 0.54, 0.08), mat_wood, bevel=0.015, rot=(0.24, 0, 0))
    for tx, th in ((-0.85, 2.1), (0.0, 2.55), (0.85, 2.1)):
        add_box(f"TriptychPanel_{tx}", (tx, 1.58, 0.35 + th * 0.5), (0.62, 0.08, th), mat_stained, bevel=0.01)

    # 2 Polished Wooden Congregation Pews (-Y)
    for py in (-0.55, -1.45):
        add_box(f"PewSeat_{py}", (0, py, 0.44), (2.65, 0.44, 0.06), mat_wood, bevel=0.015)
        add_box(f"PewBack_{py}", (0, py - 0.19, 0.74), (2.65, 0.07, 0.56), mat_wood, bevel=0.015)
        for lx in (-1.18, 0.0, 1.18):
            add_box(f"PewLeg_{py}_{lx}", (lx, py, 0.22), (0.08, 0.42, 0.44), mat_wood, bevel=0.01)

    # Overhead Golden Ring Chandelier (z = 2.85m)
    add_cyl("ChandelierChain", (0, 0.0, 3.15), 0.02, 0.02, 0.65, mat_gold, verts=8)
    add_cyl("ChandelierRing", (0, 0.0, 2.82), 0.78, 0.78, 0.07, mat_gold, verts=24)
    for c in range(8):
        ang = c * (math.tau / 8.0)
        add_sphere(f"ChandelierGlobe_{c}", (math.cos(ang) * 0.76, math.sin(ang) * 0.76, 2.90), 0.085, mat_glow)

    return export_glb("Interiors/worship_sanctuary_set.glb")


# ==============================================================================
# 5. CYCLES STUDIO SHOWCASE RENDERS (Landmarks + Interiors)
# ==============================================================================

def setup_cycles_studio(res_x=1600, res_y=900, samples=44, sky_col=(0.30, 0.42, 0.62, 1.0)):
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
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX" if "AgX" in [v.identifier for v in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"

    world = bpy.data.worlds.new("ShowcaseWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = sky_col
    bg.inputs["Strength"].default_value = 0.88
    return scene


def import_placed_glb(rel_path: str, pos, scale: float, yaw: float):
    full = os.path.join(MODELS_DIR, rel_path)
    if not os.path.exists(full):
        return
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=full)
    added = [o for o in bpy.data.objects if o not in before]
    parent = bpy.data.objects.new(f"Item_{os.path.basename(rel_path)}", None)
    bpy.context.collection.objects.link(parent)
    for o in added:
        if o.parent is None:
            o.parent = parent
    parent.location = pos
    parent.scale = (scale, scale, scale)
    parent.rotation_euler = (0.0, 0.0, yaw)


def render_landmarks_showcase(out_png: str):
    scene = setup_cycles_studio(1600, 900, 44, (0.34, 0.46, 0.66, 1.0))
    add_box("StageFloor", (0, 0, -0.15), (72.0, 56.0, 0.30), make_pbr_mat("SlateFloor", "#23272e", 0.42, 0.12), bevel=0.02)

    items = [
        ("Landmarks/cable_stayed_pylon.glb", (0.0, 12.5, 0.0), 0.42, 0.0),
        ("Landmarks/eko_hotel_vi.glb", (-13.5, 9.0, 0.0), 0.38, 0.25),
        ("Landmarks/dangote_refinery_complex.glb", (13.5, 9.5, 0.0), 0.38, -0.25),
        ("Landmarks/cathedral_marina.glb", (-15.0, 0.0, 0.0), 0.42, 0.35),
        ("Landmarks/national_theatre_iganmu.glb", (-5.2, -0.5, 0.0), 0.38, 0.15),
        ("Landmarks/lagos_central_mosque.glb", (5.4, 0.0, 0.0), 0.40, -0.18),
        ("Landmarks/apapa_port_terminal.glb", (15.2, 0.2, 0.0), 0.36, -0.32),
        ("Landmarks/civic_centre_vi.glb", (-11.2, -9.2, 0.0), 0.35, 0.28),
        ("Landmarks/tbs_independence_arch.glb", (-2.6, -9.5, 0.0), 0.32, 0.08),
        ("Landmarks/lagos_shopping_mall.glb", (5.8, -9.4, 0.0), 0.30, -0.15),
        ("Landmarks/lagos_fuel_station.glb", (13.4, -9.2, 0.0), 0.36, -0.28),
    ]
    for rel, pos, sc, yaw in items:
        import_placed_glb(rel, pos, sc, yaw)

    sun_d = bpy.data.lights.new("SunKey", type="SUN")
    sun_d.energy = 4.4
    sun_d.color = (1.0, 0.88, 0.70)
    sun_d.angle = 0.06
    sun_o = bpy.data.objects.new("SunKey", sun_d)
    sun_o.rotation_euler = (math.radians(50), math.radians(10), math.radians(-34))
    bpy.context.collection.objects.link(sun_o)

    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = 35.0
    cam_o = bpy.data.objects.new("Cam", cam_d)
    cam_o.location = (0.0, -29.5, 13.8)
    cam_o.rotation_euler = (Vector((0.0, 1.0, 3.2)) - cam_o.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    scene.render.filepath = os.path.abspath(out_png)
    bpy.ops.render.render(write_still=True)
    print(f"[landmarks-interiors] Rendered hero landmarks showcase: {out_png}")


def render_interiors_showcase(out_png: str):
    scene = setup_cycles_studio(1600, 900, 44, (0.16, 0.18, 0.24, 1.0))
    add_box("ParquetWing", (-9.5, 0, -0.08), (19.0, 24.0, 0.16), make_pbr_mat("WarmWoodStage", "#5c3b24", 0.36), bevel=0.02)
    add_box("MarbleWing", (9.5, 0, -0.08), (19.0, 24.0, 0.16), make_pbr_mat("MarbleStage", "#d8d4cb", 0.22), bevel=0.02)

    items = [
        ("Interiors/home_bed_wardrobe.glb", (-9.0, 4.2, 0.0), 0.95, 3.0),
        ("Interiors/worship_sanctuary_set.glb", (-3.2, 4.4, 0.0), 0.92, -0.15),
        ("Interiors/club_dj_stage.glb", (3.2, 4.4, 0.0), 0.95, 0.0),
        ("Interiors/bank_teller_vault.glb", (9.2, 4.2, 0.0), 0.90, -0.2),
        ("Interiors/lagos_kitchen_unit.glb", (-9.4, -1.6, 0.0), 1.02, 0.32),
        ("Interiors/lounge_tv_sectional.glb", (-4.8, -1.8, 0.0), 0.95, 2.85),
        ("Interiors/gym_boxing_ring.glb", (-0.3, -1.8, 0.0), 0.85, 0.15),
        ("Interiors/snooker_ludo_set.glb", (3.9, -1.8, 0.0), 0.98, -0.2),
        ("Interiors/cyber_server_desk.glb", (7.4, -1.8, 0.0), 1.00, -0.28),
        ("Interiors/restaurant_buka_set.glb", (10.7, -1.5, 0.0), 0.95, -0.38),
    ]
    for rel, pos, sc, yaw in items:
        import_placed_glb(rel, pos, sc, yaw)

    sun_d = bpy.data.lights.new("WarmKey", type="SUN")
    sun_d.energy = 3.2
    sun_d.color = (1.0, 0.91, 0.78)
    sun_d.angle = 0.08
    sun_o = bpy.data.objects.new("WarmKey", sun_d)
    sun_o.rotation_euler = (math.radians(46), math.radians(8), math.radians(-28))
    bpy.context.collection.objects.link(sun_o)

    fill_d = bpy.data.lights.new("StudioFill", type="AREA")
    fill_d.energy = 900.0
    fill_d.size = 14.0
    fill_d.color = (0.80, 0.88, 1.0)
    fill_o = bpy.data.objects.new("StudioFill", fill_d)
    fill_o.location = (0.0, -14.0, 9.5)
    fill_o.rotation_euler = (math.radians(55), 0.0, 0.0)
    bpy.context.collection.objects.link(fill_o)

    cam_d = bpy.data.cameras.new("CamInt")
    cam_d.lens = 29.0
    cam_o = bpy.data.objects.new("CamInt", cam_d)
    cam_o.location = (0.6, -19.2, 8.2)
    cam_o.rotation_euler = (Vector((0.6, 0.8, 1.15)) - cam_o.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    scene.render.filepath = os.path.abspath(out_png)
    bpy.ops.render.render(write_still=True)
    print(f"[landmarks-interiors] Rendered 3D interiors showcase: {out_png}")


def main():
    print("[landmarks-interiors] Starting Hero Lagos Landmarks & 3D Interiors Blender Pipeline...")
    generate_interior_textures()

    landmarks = [
        build_national_theatre_iganmu(),
        build_cathedral_marina(),
        build_lagos_central_mosque(),
        build_civic_centre_vi(),
        build_eko_hotel_vi(),
        build_tbs_independence_arch(),
        build_dangote_refinery_complex(),
        build_apapa_port_terminal(),
        build_lagos_fuel_station(),
        build_lagos_shopping_mall(),
        build_cable_stayed_pylon(),
        build_lekki_toll_canopy(),
    ]
    interiors = [
        build_home_bed_wardrobe(),
        build_lagos_kitchen_unit(),
        build_lounge_tv_sectional(),
        build_gym_boxing_ring(),
        build_club_dj_stage(),
        build_snooker_ludo_set(),
        build_cyber_server_desk(),
        build_bank_teller_vault(),
        build_restaurant_buka_set(),
        build_worship_sanctuary_set(),
    ]

    if "--showcase-landmarks" in sys.argv:
        i = sys.argv.index("--showcase-landmarks")
        if i + 1 < len(sys.argv):
            render_landmarks_showcase(sys.argv[i + 1])
    if "--showcase-interiors" in sys.argv:
        i = sys.argv.index("--showcase-interiors")
        if i + 1 < len(sys.argv):
            render_interiors_showcase(sys.argv[i + 1])

    print(f"[landmarks-interiors] Done! Generated 4 interior PBR textures, {len(landmarks)} hero landmarks, and {len(interiors)} interior setpieces.")


if __name__ == "__main__":
    main()
