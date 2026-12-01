#!/usr/bin/env python3
"""
Blender 4.5 LTS Procedural PBR Asset & Texture Pipeline for Rise: Hustle or Die Trying.

Generates:
  1. Seamless PBR Albedo + Tangent-Space Normal Maps + Equirectangular Sky Panorama
     -> unity/Assets/Rise/Resources/Textures/
  2. 10 Authentic Multi-Material Beveled 3D Lagos .glb Models (glTF 2.0 Y-up)
     -> unity/Assets/Rise/Resources/Models/{Vegetation,Props,Landmarks}/
  3. Optional Studio Showcase Render (--showcase <output.png>)

Usage:
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
      --python scripts/blender-generate.py -- [--showcase /path/to/render.png]
"""

import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TEX_DIR = os.path.join(ROOT_DIR, "unity", "Assets", "Rise", "Resources", "Textures")
MODELS_DIR = os.path.join(ROOT_DIR, "unity", "Assets", "Rise", "Resources", "Models")

os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.join(MODELS_DIR, "Vegetation"), exist_ok=True)
os.makedirs(os.path.join(MODELS_DIR, "Props"), exist_ok=True)
os.makedirs(os.path.join(MODELS_DIR, "Landmarks"), exist_ok=True)


# ==============================================================================
# 1. SEAMLESS PBR TEXTURE & NORMAL MAP SYNTHESIS (NumPy + Blender Image API)
# ==============================================================================

def tileable_hash_noise(res: int, freq: int, seed: int) -> np.ndarray:
    """Generates seamless tileable value noise at a given integer frequency."""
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
    amp = 1.0
    norm = 0.0
    freq = base_freq
    for o in range(octaves):
        total += tileable_hash_noise(res, freq, seed + o * 97) * amp
        norm += amp
        amp *= persistence
        freq *= 2
    return total / max(norm, 1e-6)


def height_to_normal_rgba(height: np.ndarray, strength: float = 2.5) -> np.ndarray:
    """Computes seamless tangent-space OpenGL normal map (R, G, B, 1) from a [0..1] heightfield."""
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    r = (nx * inv_len) * 0.5 + 0.5
    g = (ny * inv_len) * 0.5 + 0.5
    b = (nz * inv_len) * 0.5 + 0.5
    a = np.ones_like(height, dtype=np.float32)
    return np.stack([r, g, b, a], axis=-1)


def save_rgba_png(filepath: str, rgba: np.ndarray, is_data: bool = False):
    """Saves an (H, W, 4) float32 [0..1] array to PNG using Blender's image pipeline."""
    h, w, _ = rgba.shape
    img = bpy.data.images.new(name=os.path.basename(filepath), width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = "Non-Color" if is_data else "sRGB"
    clipped = np.clip(rgba, 0.0, 1.0).astype(np.float32)
    img.pixels.foreach_set(clipped.ravel())
    img.filepath_raw = filepath
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    print(f"[blender-gen] Saved texture: {os.path.relpath(filepath, ROOT_DIR)} ({w}x{h})")


def generate_pbr_textures():
    res = 512
    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)[:, None]

    # 1. ASPHALT (Aggregate grit + subtle bitumen patching + wheel track polish)
    grit_fine = tileable_hash_noise(res, 128, 101)
    grit_med = tileable_fbm(res, 16, 4, 202, 0.58)
    macro = tileable_fbm(res, 4, 3, 303, 0.5)
    # Subtle tyre wear tracks along V
    tracks = 0.045 * (np.exp(-((u - 0.28) / 0.11) ** 2) + np.exp(-((u - 0.72) / 0.11) ** 2))
    # Fine hairline asphalt cracks
    crack_field = np.abs(tileable_fbm(res, 6, 4, 404, 0.6) - 0.5)
    cracks = np.clip(1.0 - crack_field / 0.018, 0.0, 1.0) * 0.35

    asphalt_h = np.clip(0.55 * grit_fine + 0.35 * grit_med + 0.10 * macro - cracks * 0.6 - tracks * 0.3, 0.0, 1.0)
    # Keep albedo neutral-bright (~0.78..0.92) so WorldBuilder's #3a3a3d / #45454a tint multiplies cleanly!
    lum = np.clip(0.80 + (grit_fine - 0.5) * 0.20 + (grit_med - 0.5) * 0.14 + (macro - 0.5) * 0.10 + tracks - cracks * 0.24, 0.45, 0.98)
    speckle_warm = (tileable_hash_noise(res, 96, 505) - 0.5) * 0.03
    asphalt_alb = np.stack([
        lum * (0.98 + speckle_warm),
        lum * 0.99,
        lum * (1.02 - speckle_warm),
        np.ones((res, res), dtype=np.float32)
    ], axis=-1)
    save_rgba_png(os.path.join(TEX_DIR, "asphalt_albedo.png"), asphalt_alb, is_data=False)
    save_rgba_png(os.path.join(TEX_DIR, "asphalt_normal.png"), height_to_normal_rgba(asphalt_h, 3.2), is_data=True)

    # 2. PAVEMENT (Lagos interlocking concrete sidewalk pavers with bevelled seams)
    rows = 8.0
    cols = 4.0
    ry = v * rows
    row_idx = np.floor(ry).astype(np.int32)
    fy = ry - np.floor(ry)
    rx = (u * cols + (row_idx % 2) * 0.5) % cols
    col_idx = np.floor(rx).astype(np.int32)
    fx = rx - np.floor(rx)

    edge_x = np.minimum(fx, 1.0 - fx) * (res / cols)
    edge_y = np.minimum(fy, 1.0 - fy) * (res / rows)
    bevel = np.clip(np.minimum(edge_x, edge_y) / 3.2, 0.0, 1.0)
    bevel = bevel * bevel * (3.0 - 2.0 * bevel)

    rng = np.random.default_rng(606)
    tile_lut = rng.uniform(-0.07, 0.07, size=(int(rows), int(cols))).astype(np.float32)
    tile_var = tile_lut[row_idx % int(rows), col_idx % int(cols)]
    pave_grain = tileable_fbm(res, 32, 3, 707, 0.55)
    pave_macro = tileable_fbm(res, 6, 3, 708, 0.5)

    pave_h = np.clip(bevel * (0.78 + 0.22 * pave_grain) + (1.0 - bevel) * 0.15, 0.0, 1.0)
    pave_lum = np.clip((0.62 + 0.31 * bevel) + tile_var * bevel + (pave_grain - 0.5) * 0.11 + (pave_macro - 0.5) * 0.06, 0.45, 0.99)
    pave_alb = np.stack([
        pave_lum * 1.00,
        pave_lum * 0.98,
        pave_lum * 0.94,
        np.ones((res, res), dtype=np.float32)
    ], axis=-1)
    save_rgba_png(os.path.join(TEX_DIR, "pavement_albedo.png"), pave_alb, is_data=False)
    save_rgba_png(os.path.join(TEX_DIR, "pavement_normal.png"), height_to_normal_rgba(pave_h, 4.2), is_data=True)

    # 3. PLASTER / MASONRY WALL (Tropical stucco + subtle sandcrete courses + rain weathering)
    b_rows = 12.0
    b_cols = 6.0
    bry = v * b_rows
    brow = np.floor(bry).astype(np.int32)
    bfy = bry - np.floor(bry)
    brx = (u * b_cols + (brow % 2) * 0.5) % b_cols
    bcol = np.floor(brx).astype(np.int32)
    bfx = brx - np.floor(brx)

    mortar_x = np.minimum(bfx, 1.0 - bfx) * (res / b_cols)
    mortar_y = np.minimum(bfy, 1.0 - bfy) * (res / b_rows)
    course = np.clip(np.minimum(mortar_x, mortar_y) / 2.2, 0.0, 1.0)
    stucco = tileable_fbm(res, 24, 4, 808, 0.55)
    streak = tileable_fbm(res, 8, 3, 809, 0.5)
    rng_b = np.random.default_rng(810)
    blut = rng_b.uniform(-0.045, 0.045, size=(int(b_rows), int(b_cols))).astype(np.float32)
    bvar = blut[brow % int(b_rows), bcol % int(b_cols)]

    wall_h = np.clip(0.35 * course + 0.50 * stucco + 0.15 * streak, 0.0, 1.0)
    wall_lum = np.clip((0.83 + 0.11 * course) + bvar + (stucco - 0.5) * 0.10 + (streak - 0.5) * 0.08, 0.62, 1.0)
    wall_alb = np.stack([
        wall_lum * 1.00,
        wall_lum * 0.985,
        wall_lum * 0.96,
        np.ones((res, res), dtype=np.float32)
    ], axis=-1)
    save_rgba_png(os.path.join(TEX_DIR, "plaster_wall_albedo.png"), wall_alb, is_data=False)
    save_rgba_png(os.path.join(TEX_DIR, "plaster_wall_normal.png"), height_to_normal_rgba(wall_h, 2.8), is_data=True)

    # 4. TROPICAL LATERITE EARTH & GRASS PATCHES (For city terrain ground)
    patch = tileable_fbm(res, 6, 4, 901, 0.55)
    pebble = tileable_hash_noise(res, 96, 902)
    blades = tileable_fbm(res, 32, 3, 903, 0.6)
    grass_mask = np.clip((patch - 0.44) / 0.24, 0.0, 1.0)
    grass_mask = grass_mask * grass_mask * (3.0 - 2.0 * grass_mask)

    # Neutralized warm laterite + olive-green grass so WorldBuilder's Earth (#6f6a5c) or white tint looks natural
    soil_r = 0.96 + (pebble - 0.5) * 0.16
    soil_g = 0.84 + (pebble - 0.5) * 0.14
    soil_b = 0.72 + (pebble - 0.5) * 0.12

    grass_r = 0.72 + (blades - 0.5) * 0.18
    grass_g = 0.94 + (blades - 0.5) * 0.20
    grass_b = 0.66 + (blades - 0.5) * 0.14

    earth_h = np.clip((1.0 - grass_mask) * (0.45 * pebble + 0.55 * patch) + grass_mask * (0.65 * blades + 0.35 * patch), 0.0, 1.0)
    earth_alb = np.stack([
        soil_r * (1.0 - grass_mask) + grass_r * grass_mask,
        soil_g * (1.0 - grass_mask) + grass_g * grass_mask,
        soil_b * (1.0 - grass_mask) + grass_b * grass_mask,
        np.ones((res, res), dtype=np.float32)
    ], axis=-1)
    save_rgba_png(os.path.join(TEX_DIR, "earth_grass_albedo.png"), earth_alb, is_data=False)
    save_rgba_png(os.path.join(TEX_DIR, "earth_grass_normal.png"), height_to_normal_rgba(earth_h, 3.0), is_data=True)

    # 5. LAGOON / ATLANTIC WATER WAVE NORMAL MAP (Seamless multi-wave chop + capillary ripples)
    tau = 2.0 * np.pi
    waves = (
        0.30 * np.sin(tau * (3.0 * u + 2.0 * v) + 1.4 * tileable_fbm(res, 4, 2, 1001))
        + 0.22 * np.sin(tau * (-5.0 * u + 4.0 * v) + 1.2 * tileable_fbm(res, 6, 2, 1002))
        + 0.16 * np.sin(tau * (8.0 * u - 7.0 * v))
        + 0.32 * (tileable_fbm(res, 12, 4, 1003, 0.58) - 0.5) * 2.0
    )
    water_h = waves * 0.5 + 0.5
    save_rgba_png(os.path.join(TEX_DIR, "water_normal.png"), height_to_normal_rgba(water_h, 2.6), is_data=True)

    # 6. EQUIRECTANGULAR WEST AFRICAN SKY PANORAMA (1024 x 512)
    sw, sh = 1024, 512
    su = np.linspace(0.0, 1.0, sw, endpoint=False, dtype=np.float32)[None, :]
    sv = np.linspace(0.0, 1.0, sh, endpoint=True, dtype=np.float32)[:, None]

    # Elevation: 0.5 is horizon
    elev = np.clip((sv - 0.44) / 0.56, 0.0, 1.0)
    below = np.clip((0.44 - sv) / 0.44, 0.0, 1.0)

    # Base Rayleigh + tropical humid Mie horizon gradient
    horizon_col = np.array([1.00, 0.80, 0.58], dtype=np.float32)
    low_sky = np.array([0.66, 0.78, 0.92], dtype=np.float32)
    mid_sky = np.array([0.32, 0.56, 0.86], dtype=np.float32)
    zenith_col = np.array([0.14, 0.30, 0.62], dtype=np.float32)
    ground_bounce = np.array([0.24, 0.22, 0.21], dtype=np.float32)

    sky_rgb = np.zeros((sh, sw, 3), dtype=np.float32)
    t1 = np.clip(elev / 0.16, 0.0, 1.0) ** 0.75
    t2 = np.clip((elev - 0.16) / 0.36, 0.0, 1.0)
    t3 = np.clip((elev - 0.52) / 0.48, 0.0, 1.0)

    for c in range(3):
        col = horizon_col[c] * (1.0 - t1) + low_sky[c] * t1
        col = col * (1.0 - t2) + mid_sky[c] * t2
        col = col * (1.0 - t3) + zenith_col[c] * t3
        col = np.where(sv < 0.44, horizon_col[c] * (1.0 - below ** 0.55) + ground_bounce[c] * (below ** 0.55), col)
        sky_rgb[:, :, c] = col

    # Layered tropical cumulus clouds using tileable spherical-warped FBM
    c_noise_hi = tileable_fbm(sw, 8, 5, 1101, 0.56)[:sh, :]
    c_noise_lo = tileable_fbm(sw, 4, 3, 1102, 0.52)[:sh, :]
    cloud_field = 0.65 * c_noise_hi + 0.35 * c_noise_lo
    band = np.maximum(0.0, np.sin(np.clip((sv - 0.46) / 0.44, 0.0, 1.0) * np.pi))
    cloud_density = np.clip((cloud_field - 0.47) / 0.24, 0.0, 1.0) * (band ** 0.8)
    cloud_density = cloud_density * cloud_density * (3.0 - 2.0 * cloud_density)

    # Vertical cloud self-shadowing (warm sunlit tops, cool lavender-grey bases)
    cloud_grad = np.roll(cloud_field, -3, axis=0) - cloud_field
    lit_top = np.clip(0.55 + cloud_grad * 4.5 + elev * 0.35, 0.0, 1.0)
    cloud_top_col = np.array([1.00, 0.96, 0.90], dtype=np.float32)
    cloud_base_col = np.array([0.58, 0.60, 0.68], dtype=np.float32)

    # Directional golden glow around azimuth u=0.22
    az_dist = np.minimum(np.abs(su - 0.22), 1.0 - np.abs(su - 0.22))
    sun_glow = np.exp(-((az_dist / 0.16) ** 2 + ((sv - 0.52) / 0.14) ** 2)) * 0.32

    for c in range(3):
        cc = cloud_base_col[c] * (1.0 - lit_top) + cloud_top_col[c] * lit_top
        sky_rgb[:, :, c] = sky_rgb[:, :, c] * (1.0 - cloud_density * 0.85) + cc * (cloud_density * 0.85)
    sky_rgb[:, :, 0] += sun_glow * 1.0
    sky_rgb[:, :, 1] += sun_glow * 0.76
    sky_rgb[:, :, 2] += sun_glow * 0.42

    sky_rgba = np.concatenate([np.clip(sky_rgb, 0.0, 1.0), np.ones((sh, sw, 1), dtype=np.float32)], axis=-1)
    save_rgba_png(os.path.join(TEX_DIR, "sky_lagos_equirect.png"), sky_rgba, is_data=False)


# ==============================================================================
# 2. BLENDER 4.5 MESH & PBR MATERIAL HELPERS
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
    r = srgb_to_linear(int(h[0:2], 16) / 255.0)
    g = srgb_to_linear(int(h[2:4], 16) / 255.0)
    b = srgb_to_linear(int(h[4:6], 16) / 255.0)
    return (r, g, b, alpha)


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


def add_bevel_box(name: str, center, size, mat, bevel_width: float = 0.02, segments: int = 2, rot_euler=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel_width > 0.0005:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel_width, segments=segments, profile=0.5, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = bevel_width > 0.002
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot_euler
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def add_cylinder_part(name: str, center, radius1: float, radius2: float, depth: float, mat, vertices: int = 16, rot_euler=(0.0, 0.0, 0.0), smooth: bool = True):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=vertices, radius1=radius1, radius2=radius2, depth=depth)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        # Smooth side faces, flat end caps
        poly.use_smooth = smooth and abs(poly.normal.z) < 0.85
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot_euler
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def export_current_scene_glb(rel_path: str):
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
    size_kb = os.path.getsize(out_path) / 1024.0
    print(f"[blender-gen] Exported GLB: Models/{rel_path} ({size_kb:.1f} KB)")
    return out_path


# ==============================================================================
# 3. PROCEDURAL 3D LAGOS ASSET BUILDERS (10 AUTHENTIC PBR MODELS)
# ==============================================================================

def build_coconut_palm():
    """1. Curved Coconut Palm Tree (Eko Atlantic, Victoria Island, Ikoyi, Banana Island, Lekki)."""
    clear_scene()
    mat_bark = make_pbr_mat("PalmBark", "#6e5641", roughness=0.88)
    mat_bark_ring = make_pbr_mat("PalmBarkRing", "#4f3d2d", roughness=0.92)
    mat_crown = make_pbr_mat("PalmCrownshaft", "#4e7a34", roughness=0.62)
    mat_frond = make_pbr_mat("PalmFrond", "#2e6f28", roughness=0.48)
    mat_frond_light = make_pbr_mat("PalmFrondSun", "#478c34", roughness=0.45)
    mat_coconut = make_pbr_mat("CoconutShell", "#5c3c1e", roughness=0.58)

    # Curved segmented trunk (height ~7.2m)
    trunk_bm = bmesh.new()
    segs = 15
    sides = 10
    height = 6.6
    rings = []
    for i in range(segs + 1):
        t = i / segs
        z = t * height
        curve_x = math.sin(t * math.pi * 0.75) * 0.42
        curve_y = -0.18 * (t ** 1.6)
        rad = 0.24 * (1.0 - 0.52 * t) + (0.016 if i % 2 == 0 else -0.008)
        ring_verts = []
        for s in range(sides):
            ang = (s / sides) * math.tau
            v = trunk_bm.verts.new((curve_x + math.cos(ang) * rad, curve_y + math.sin(ang) * rad, z))
            ring_verts.append(v)
        rings.append(ring_verts)

    for i in range(segs):
        for s in range(sides):
            s_next = (s + 1) % sides
            f = trunk_bm.faces.new((rings[i][s], rings[i][s_next], rings[i + 1][s_next], rings[i + 1][s]))
            f.material_index = 1 if i % 2 == 0 else 0
            f.smooth = True
    # Cap base and top
    trunk_bm.faces.new(list(reversed(rings[0])))
    trunk_bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(trunk_bm, faces=trunk_bm.faces)

    trunk_mesh = bpy.data.meshes.new("PalmTrunkMesh")
    trunk_bm.to_mesh(trunk_mesh)
    trunk_bm.free()
    trunk_obj = bpy.data.objects.new("PalmTrunk", trunk_mesh)
    trunk_obj.data.materials.append(mat_bark)
    trunk_obj.data.materials.append(mat_bark_ring)
    bpy.context.collection.objects.link(trunk_obj)

    top_pos = Vector((math.sin(0.75 * math.pi) * 0.42, -0.18, height))
    add_cylinder_part("Crownshaft", top_pos + Vector((0, 0, 0.28)), 0.14, 0.18, 0.62, mat_crown, vertices=10)

    # Cluster of 6 coconuts under the fronds
    for c in range(6):
        ang = c * (math.tau / 6.0) + 0.3
        cpos = top_pos + Vector((math.cos(ang) * 0.19, math.sin(ang) * 0.19, 0.14 + (c % 2) * 0.08))
        bm_c = bmesh.new()
        bmesh.ops.create_icosphere(bm_c, subdivisions=2, radius=0.105)
        bmesh.ops.scale(bm_c, vec=(0.9, 0.9, 1.18), verts=bm_c.verts)
        cm = bpy.data.meshes.new(f"Coconut_{c}")
        bm_c.to_mesh(cm)
        bm_c.free()
        for p in cm.polygons:
            p.use_smooth = True
        co = bpy.data.objects.new(f"Coconut_{c}", cm)
        co.location = cpos
        co.data.materials.append(mat_coconut)
        bpy.context.collection.objects.link(co)

    # 12 arching pinnate fronds (2 tiers: upper vigorous + lower drooping)
    fronds_bm = bmesh.new()
    for f_idx in range(12):
        upper = f_idx < 6
        yaw = (f_idx % 6) * (math.tau / 6.0) + (0.0 if upper else math.pi / 6.0)
        length = 2.55 if upper else 2.85
        rise = 0.85 if upper else 0.35
        droop = 1.25 if upper else 1.85
        mat_i = 1 if upper else 0

        dir_xy = Vector((math.cos(yaw), math.sin(yaw), 0.0))
        side_xy = Vector((-math.sin(yaw), math.cos(yaw), 0.0))
        origin = top_pos + Vector((0.0, 0.0, 0.52 if upper else 0.36))

        steps = 9
        spine_pts = []
        for s in range(steps + 1):
            u = s / steps
            p = origin + dir_xy * (u * length) + Vector((0.0, 0.0, math.sin(u * math.pi * 0.62) * rise - (u ** 2.1) * droop))
            spine_pts.append(p)

        # Central rachis spine + V-folded leaflets along each segment
        for s in range(steps):
            u0 = s / steps
            u1 = (s + 1) / steps
            p0, p1 = spine_pts[s], spine_pts[s + 1]
            w_spine = 0.032 * (1.0 - 0.7 * u0)
            sv0 = fronds_bm.verts.new(p0 - side_xy * w_spine)
            sv1 = fronds_bm.verts.new(p0 + side_xy * w_spine)
            sv2 = fronds_bm.verts.new(p1 + side_xy * (w_spine * 0.85))
            sv3 = fronds_bm.verts.new(p1 - side_xy * (w_spine * 0.85))
            sf = fronds_bm.faces.new((sv0, sv1, sv2, sv3))
            sf.material_index = mat_i

            if s >= 1:
                env = math.sin(u0 * math.pi * 0.92)
                leaf_len = 0.62 * env + 0.12
                for sign in (-1.0, 1.0):
                    base_a = p0 + side_xy * (sign * w_spine * 0.6)
                    base_b = p0.lerp(p1, 0.72) + side_xy * (sign * w_spine * 0.5)
                    tip = p0.lerp(p1, 0.88) + side_xy * (sign * leaf_len) + dir_xy * 0.14 + Vector((0.0, 0.0, -0.22 * leaf_len))
                    lv0 = fronds_bm.verts.new(base_a)
                    lv1 = fronds_bm.verts.new(base_b)
                    lv2 = fronds_bm.verts.new(tip)
                    lf = fronds_bm.faces.new((lv0, lv1, lv2) if sign > 0 else (lv1, lv0, lv2))
                    lf.material_index = mat_i
                    lf.smooth = True
                    # Backface so fronds are double-sided in URP Opaque Lit without backface culling holes
                    lv0b = fronds_bm.verts.new(base_a + Vector((0, 0, -0.004)))
                    lv1b = fronds_bm.verts.new(base_b + Vector((0, 0, -0.004)))
                    lv2b = fronds_bm.verts.new(tip + Vector((0, 0, -0.004)))
                    lfb = fronds_bm.faces.new((lv1b, lv0b, lv2b) if sign > 0 else (lv0b, lv1b, lv2b))
                    lfb.material_index = mat_i
                    lfb.smooth = True

    bmesh.ops.recalc_face_normals(fronds_bm, faces=fronds_bm.faces)
    fronds_mesh = bpy.data.meshes.new("PalmFrondsMesh")
    fronds_bm.to_mesh(fronds_mesh)
    fronds_bm.free()
    fronds_obj = bpy.data.objects.new("PalmFronds", fronds_mesh)
    fronds_obj.data.materials.append(mat_frond)
    fronds_obj.data.materials.append(mat_frond_light)
    bpy.context.collection.objects.link(fronds_obj)

    return export_current_scene_glb("Vegetation/coconut_palm.glb")


def build_street_lamp():
    """2. Lagos Galvanized Cobra-Head Street Lamp (arm overhangs +Z in Unity = -Y in Blender)."""
    clear_scene()
    mat_conc = make_pbr_mat("ConcretePlinth", "#8d8980", roughness=0.85)
    mat_galv = make_pbr_mat("GalvanizedSteel", "#9aa2aa", roughness=0.36, metallic=0.82)
    mat_housing = make_pbr_mat("CobraHousing", "#3c4248", roughness=0.42, metallic=0.65)
    mat_lens = make_pbr_mat("LampLens", "#ffd88a", roughness=0.18, metallic=0.0, emission_hex="#ffb84d", emission_strength=2.2)

    # Plinth & anchor flange
    add_cylinder_part("Plinth", (0, 0, 0.25), 0.22, 0.19, 0.50, mat_conc, vertices=8, smooth=False)
    add_cylinder_part("BaseFlange", (0, 0, 0.53), 0.18, 0.18, 0.06, mat_galv, vertices=8, smooth=False)
    # Tapered octagonal pole (0.55m -> 6.65m)
    add_cylinder_part("LampPole", (0, 0, 3.60), 0.11, 0.065, 6.10, mat_galv, vertices=8, smooth=True)
    # Curved bracket arm sweeping toward -Y (Unity +Z) up to height 7.15m
    segs = 6
    pts = []
    for i in range(segs + 1):
        t = i / segs
        y = -1.35 * (t ** 1.35)
        z = 6.55 + 0.62 * math.sin(t * math.pi * 0.5)
        pts.append(Vector((0.0, y, z)))
    for i in range(segs):
        p0, p1 = pts[i], pts[i + 1]
        mid = (p0 + p1) * 0.5
        d = p1 - p0
        pitch = math.atan2(d.y, d.z)
        add_cylinder_part(f"ArmSeg_{i}", mid, 0.052, 0.045, d.length + 0.02, mat_galv, vertices=8, rot_euler=(-pitch, 0.0, 0.0))

    # Cobra-head luminaire housing + separate LampLens object
    add_bevel_box("CobraBody", (0.0, -1.55, 7.18), (0.34, 0.72, 0.14), mat_housing, bevel_width=0.035)
    add_bevel_box("LampLens", (0.0, -1.58, 7.09), (0.26, 0.54, 0.05), mat_lens, bevel_width=0.015)

    return export_current_scene_glb("Props/lagos_street_lamp.glb")


def build_pos_kiosk():
    """3. Authentic Nigerian POS / Mobile-Money Agent Kiosk (front faces -Y = Unity +Z)."""
    clear_scene()
    mat_green = make_pbr_mat("PosGreenMetal", "#1b7a43", roughness=0.46, metallic=0.35)
    mat_white = make_pbr_mat("PosWhiteTrim", "#f0f2ee", roughness=0.42, metallic=0.15)
    mat_zinc = make_pbr_mat("CorrugatedZinc", "#7b828a", roughness=0.42, metallic=0.72)
    mat_dark = make_pbr_mat("PosInteriorDark", "#1d2226", roughness=0.75)
    mat_wood = make_pbr_mat("CounterWood", "#7c5333", roughness=0.68)
    mat_solar = make_pbr_mat("SolarPanelBlue", "#14294a", roughness=0.18, metallic=0.45)
    mat_gold = make_pbr_mat("PosAccentGold", "#f5c518", roughness=0.38, metallic=0.25)

    # Raised concrete base pad
    add_bevel_box("BasePad", (0, 0, 0.06), (2.45, 2.05, 0.12), make_pbr_mat("KioskPad", "#8e8a80", 0.85), bevel_width=0.02)
    # Main kiosk cabin body
    add_bevel_box("CabinLower", (0, 0.05, 0.62), (2.25, 1.80, 1.00), mat_green, bevel_width=0.025)
    add_bevel_box("CabinUpper", (0, 0.05, 1.68), (2.22, 1.76, 1.12), mat_white, bevel_width=0.02)
    # Corner structural steel angles
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_bevel_box(f"Post_{sx}_{sy}", (sx * 1.11, 0.05 + sy * 0.88, 1.18), (0.08, 0.08, 2.12), mat_green, bevel_width=0.01)

    # Front teller window recess + security bars + wooden customer counter (-Y side)
    add_bevel_box("TellerOpening", (0.0, -0.84, 1.56), (1.36, 0.06, 0.74), mat_dark, bevel_width=0.01)
    for bx in np.linspace(-0.52, 0.52, 5):
        add_cylinder_part(f"GrilleBar_{bx:.2f}", (float(bx), -0.86, 1.56), 0.014, 0.014, 0.72, mat_zinc, vertices=8)
    add_bevel_box("CustomerCounter", (0.0, -0.98, 1.14), (1.68, 0.34, 0.06), mat_wood, bevel_width=0.012)

    # Side door outline (+X side)
    add_bevel_box("SideDoor", (1.12, 0.08, 1.05), (0.04, 0.76, 1.82), mat_green, bevel_width=0.01)
    # Corrugated overhanging pitched roof + yellow/green fascia signboard
    for r_idx, rx in enumerate(np.linspace(-1.22, 1.22, 13)):
        z_off = 0.02 if r_idx % 2 == 0 else 0.0
        add_bevel_box(f"RoofRib_{r_idx}", (float(rx), -0.06, 2.34 + z_off), (0.21, 2.38, 0.05), mat_zinc, bevel_width=0.008, rot_euler=(0.06, 0.0, 0.0))
    add_bevel_box("SignHeader", (0.0, -1.16, 2.46), (2.36, 0.08, 0.32), mat_gold, bevel_width=0.015)
    # Rooftop mini solar panel powering POS terminals
    add_bevel_box("SolarPanel", (-0.45, 0.15, 2.48), (0.85, 0.62, 0.04), mat_solar, bevel_width=0.01, rot_euler=(-0.18, 0.0, 0.0))
    # Wooden customer waiting stool beside kiosk
    add_bevel_box("StoolTop", (-0.92, -1.12, 0.46), (0.42, 0.34, 0.04), mat_wood, bevel_width=0.01)
    for lx in (-0.16, 0.16):
        for ly in (-0.12, 0.12):
            add_bevel_box(f"StoolLeg_{lx}_{ly}", (-0.92 + lx, -1.12 + ly, 0.23), (0.04, 0.04, 0.44), mat_wood, bevel_width=0.005)

    return export_current_scene_glb("Props/pos_kiosk.glb")


def build_suya_vendor_stall():
    """4. Roadside Vendor Table, Octagonal Parasol Umbrella, Cooler & Mai Suya Charcoal Grill."""
    clear_scene()
    mat_wood = make_pbr_mat("StallTimber", "#7d5432", roughness=0.74)
    mat_steel = make_pbr_mat("UmbrellaSteel", "#687078", roughness=0.38, metallic=0.78)
    mat_drum = make_pbr_mat("SuyaDrum", "#2a2d32", roughness=0.62, metallic=0.68)
    mat_embers = make_pbr_mat("CharcoalEmbers", "#d93814", roughness=0.65, emission_hex="#ff4d12", emission_strength=1.8)
    mat_cooler = make_pbr_mat("CoolerBlue", "#1c6fb8", roughness=0.35)
    mat_white = make_pbr_mat("CoolerLid", "#f2f4f7", roughness=0.38)
    mat_crate = make_pbr_mat("DrinkCrateYellow", "#eab308", roughness=0.45)
    stripe_mats = [
        make_pbr_mat("CanopyRed", "#d62828", roughness=0.62),
        make_pbr_mat("CanopyGold", "#f59e0b", roughness=0.62),
        make_pbr_mat("CanopyGreen", "#15803d", roughness=0.62),
        make_pbr_mat("CanopyCream", "#f8fafc", roughness=0.62),
    ]

    # Timber vendor table (-0.35X)
    tx, ty = -0.32, 0.0
    add_bevel_box("TableTop", (tx, ty, 0.86), (1.58, 0.92, 0.06), mat_wood, bevel_width=0.012)
    for lx in (-0.70, 0.70):
        for ly in (-0.38, 0.38):
            add_bevel_box(f"TableLeg_{lx}_{ly}", (tx + lx, ty + ly, 0.43), (0.07, 0.07, 0.84), mat_wood, bevel_width=0.008)
    add_bevel_box("LowerShelf", (tx, ty, 0.26), (1.42, 0.76, 0.04), mat_wood, bevel_width=0.008)

    # Pure-water / soft-drink insulated cooler on table + yellow crate below
    add_bevel_box("IceCooler", (tx - 0.42, ty + 0.05, 1.07), (0.52, 0.36, 0.36), mat_cooler, bevel_width=0.02)
    add_bevel_box("IceCoolerLid", (tx - 0.42, ty + 0.05, 1.27), (0.55, 0.39, 0.06), mat_white, bevel_width=0.015)
    add_bevel_box("BottleCrate", (tx + 0.38, ty, 0.42), (0.44, 0.34, 0.28), mat_crate, bevel_width=0.012)
    add_bevel_box("DisplayTray", (tx + 0.24, ty - 0.08, 0.93), (0.64, 0.46, 0.07), mat_white, bevel_width=0.012)

    # Mai Suya half-drum charcoal grill (+0.78X)
    gx, gy = 0.76, -0.05
    add_cylinder_part("SuyaDrum", (gx, gy, 0.78), 0.26, 0.26, 0.78, mat_drum, vertices=14, rot_euler=(0.0, math.pi * 0.5, 0.0))
    add_bevel_box("SuyaEmbers", (gx, gy, 0.88), (0.72, 0.42, 0.08), mat_embers, bevel_width=0.015)
    for glx in (-0.32, 0.32):
        for gly in (-0.18, 0.18):
            add_cylinder_part(f"GrillLeg_{glx}_{gly}", (gx + glx, gy + gly, 0.39), 0.022, 0.022, 0.78, mat_steel, vertices=8)

    # Central steel parasol pole & 8-panel colorful octagonal umbrella canopy
    ux, uy = -0.15, 0.08
    add_cylinder_part("UmbrellaPole", (ux, uy, 1.32), 0.032, 0.028, 2.64, mat_steel, vertices=10)
    bm_u = bmesh.new()
    apex = bm_u.verts.new((ux, uy, 2.68))
    rim_r = 1.42
    rim_z = 2.24
    rim_verts = []
    for i in range(8):
        ang = i * (math.tau / 8.0)
        rim_verts.append(bm_u.verts.new((ux + math.cos(ang) * rim_r, uy + math.sin(ang) * rim_r, rim_z)))
    for i in range(8):
        i_next = (i + 1) % 8
        f_top = bm_u.faces.new((apex, rim_verts[i], rim_verts[i_next]))
        f_top.material_index = i % len(stripe_mats)
        # Double-sided underside
        apex_b = bm_u.verts.new((ux, uy, 2.665))
        rv0 = bm_u.verts.new(rim_verts[i].co - Vector((0, 0, 0.012)))
        rv1 = bm_u.verts.new(rim_verts[i_next].co - Vector((0, 0, 0.012)))
        f_bot = bm_u.faces.new((apex_b, rv1, rv0))
        f_bot.material_index = i % len(stripe_mats)

    bmesh.ops.recalc_face_normals(bm_u, faces=bm_u.faces)
    um_mesh = bpy.data.meshes.new("ParasolCanopyMesh")
    bm_u.to_mesh(um_mesh)
    bm_u.free()
    um_obj = bpy.data.objects.new("ParasolCanopy", um_mesh)
    for sm in stripe_mats:
        um_obj.data.materials.append(sm)
    bpy.context.collection.objects.link(um_obj)

    return export_current_scene_glb("Props/suya_vendor_stall.glb")


def build_lawma_bin():
    """5. Iconic Vivid-Orange LAWMA 240L Street Wheelie Bin."""
    clear_scene()
    mat_orange = make_pbr_mat("LawmaOrangeHDPE", "#ff6200", roughness=0.36)
    mat_lid = make_pbr_mat("LawmaDarkLid", "#1f2328", roughness=0.42)
    mat_rubber = make_pbr_mat("WheelRubber", "#141618", roughness=0.78)
    mat_steel = make_pbr_mat("AxleSteel", "#9ca3af", roughness=0.32, metallic=0.85)

    # Tapered bin body + upper lip collar + front stiffening ribs
    add_bevel_box("BinBody", (0.0, 0.0, 0.56), (0.60, 0.64, 0.92), mat_orange, bevel_width=0.045)
    add_bevel_box("BinCollar", (0.0, 0.0, 1.03), (0.68, 0.72, 0.07), mat_orange, bevel_width=0.018)
    for rx in (-0.18, 0.0, 0.18):
        add_bevel_box(f"FrontRib_{rx:.2f}", (rx, -0.33, 0.58), (0.045, 0.03, 0.74), mat_orange, bevel_width=0.008)

    # Domed charcoal hinged lid + rear push handle + axle & rubber wheels
    add_bevel_box("BinLid", (0.0, 0.0, 1.10), (0.70, 0.74, 0.09), mat_lid, bevel_width=0.03)
    add_cylinder_part("PushHandle", (0.0, 0.39, 1.02), 0.018, 0.018, 0.58, mat_lid, vertices=10, rot_euler=(0.0, math.pi * 0.5, 0.0))
    add_cylinder_part("WheelAxle", (0.0, 0.28, 0.13), 0.016, 0.016, 0.72, mat_steel, vertices=10, rot_euler=(0.0, math.pi * 0.5, 0.0))
    for wx in (-0.35, 0.35):
        add_cylinder_part(f"Wheel_{wx}", (wx, 0.28, 0.13), 0.13, 0.13, 0.055, mat_rubber, vertices=16, rot_euler=(0.0, math.pi * 0.5, 0.0))
        add_cylinder_part(f"Hub_{wx}", (wx * 1.04, 0.28, 0.13), 0.05, 0.05, 0.062, mat_steel, vertices=12, rot_euler=(0.0, math.pi * 0.5, 0.0))

    return export_current_scene_glb("Props/lawma_bin.glb")


def build_diesel_generator():
    """6. Nigerian Compound Frame Generator (Yellow Fuel Tank + Roll Cage + Alternator + Muffler)."""
    clear_scene()
    mat_frame = make_pbr_mat("GenFrameBlack", "#181a1e", roughness=0.45, metallic=0.65)
    mat_yellow = make_pbr_mat("GenTankYellow", "#f5b800", roughness=0.28, metallic=0.35)
    mat_alu = make_pbr_mat("EngineAluminum", "#b0b7c0", roughness=0.38, metallic=0.82)
    mat_copper = make_pbr_mat("AlternatorBronze", "#8f6239", roughness=0.35, metallic=0.78)
    mat_muffler = make_pbr_mat("ExhaustMatte", "#2a2d32", roughness=0.72, metallic=0.55)
    mat_red = make_pbr_mat("StarterRed", "#c62828", roughness=0.42)

    w, d, h = 1.08, 0.68, 0.82
    r = 0.022
    # Tubular steel roll-cage (4 uprights + top/bottom perimeter rails + rubber feet)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            px, py = sx * (w * 0.5), sy * (d * 0.5)
            add_cylinder_part(f"CagePost_{sx}_{sy}", (px, py, h * 0.5 + 0.04), r, r, h, mat_frame, vertices=10)
            add_cylinder_part(f"RubberFoot_{sx}_{sy}", (px, py, 0.025), 0.04, 0.045, 0.05, mat_muffler, vertices=10)
    for sz in (0.06, h + 0.03):
        for sy in (-1.0, 1.0):
            add_cylinder_part(f"RailX_{sz}_{sy}", (0, sy * d * 0.5, sz), r, r, w + 0.04, mat_frame, vertices=10, rot_euler=(0, math.pi * 0.5, 0))
        for sx in (-1.0, 1.0):
            add_cylinder_part(f"RailY_{sz}_{sx}", (sx * w * 0.5, 0, sz), r, r, d + 0.04, mat_frame, vertices=10, rot_euler=(math.pi * 0.5, 0, 0))

    # Top beveled fuel tank + black fuel cap
    add_bevel_box("FuelTank", (0.0, 0.0, h - 0.08), (0.94, 0.56, 0.18), mat_yellow, bevel_width=0.035)
    add_cylinder_part("FuelCap", (-0.24, 0.0, h + 0.03), 0.055, 0.055, 0.04, mat_frame, vertices=12)
    # Cast aluminum engine block + recoil starter + alternator drum + muffler + AVR panel
    add_bevel_box("EngineBlock", (-0.20, 0.02, 0.34), (0.38, 0.38, 0.40), mat_alu, bevel_width=0.025)
    add_cylinder_part("RecoilCover", (-0.41, 0.02, 0.32), 0.14, 0.14, 0.06, mat_red, vertices=14, rot_euler=(0, math.pi * 0.5, 0))
    add_cylinder_part("Alternator", (0.22, 0.02, 0.32), 0.16, 0.16, 0.42, mat_copper, vertices=16, rot_euler=(0, math.pi * 0.5, 0))
    add_cylinder_part("ExhaustMuffler", (0.14, 0.20, 0.55), 0.085, 0.085, 0.46, mat_muffler, vertices=12, rot_euler=(0, math.pi * 0.5, 0))
    add_bevel_box("ControlPanel", (0.18, -0.26, 0.48), (0.44, 0.12, 0.24), mat_frame, bevel_width=0.015)

    return export_current_scene_glb("Props/diesel_generator.glb")


def build_water_tank_tower():
    """7. Nigerian Overhead Steel Stanchion + Ribbed Black Polyethylene Water Tank ('Geepee' style)."""
    clear_scene()
    mat_steel = make_pbr_mat("StanchionSteel", "#39414a", roughness=0.48, metallic=0.72)
    mat_tank = make_pbr_mat("PolyTankBlack", "#12151a", roughness=0.26, metallic=0.05)
    mat_pvc = make_pbr_mat("PvcPipeWhite", "#dce2e8", roughness=0.35)

    tower_h = 2.15
    top_w = 0.62
    bot_w = 0.76
    # 4 tapered steel legs + horizontal ring frames + X-bracing
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            p0 = Vector((sx * bot_w, sy * bot_w, 0.0))
            p1 = Vector((sx * top_w, sy * top_w, tower_h))
            mid = (p0 + p1) * 0.5
            d = p1 - p0
            rot = d.to_track_quat("Z", "Y").to_euler()
            add_bevel_box(f"TowerLeg_{sx}_{sy}", mid, (0.065, 0.065, d.length), mat_steel, bevel_width=0.008, rot_euler=rot)

    for z_frac in (0.48, 1.0):
        z = tower_h * z_frac
        hw = bot_w + (top_w - bot_w) * z_frac
        for sy in (-1.0, 1.0):
            add_bevel_box(f"GirderX_{z:.2f}_{sy}", (0, sy * hw, z), (hw * 2.08, 0.06, 0.07), mat_steel, bevel_width=0.006)
        for sx in (-1.0, 1.0):
            add_bevel_box(f"GirderY_{z:.2f}_{sx}", (sx * hw, 0, z), (0.06, hw * 2.08, 0.07), mat_steel, bevel_width=0.006)

    # Top steel deck platform
    add_bevel_box("TankDeck", (0, 0, tower_h + 0.04), (1.42, 1.42, 0.07), mat_steel, bevel_width=0.01)

    # Ribbed cylindrical polyethylene water tank sitting on top (z = 2.18 .. 3.75)
    tank_base = tower_h + 0.07
    tank_h = 1.42
    add_cylinder_part("WaterTankBody", (0, 0, tank_base + tank_h * 0.5), 0.62, 0.62, tank_h, mat_tank, vertices=20)
    for ring_z in (0.28, 0.58, 0.88, 1.18):
        add_cylinder_part(f"TankRib_{ring_z:.2f}", (0, 0, tank_base + ring_z), 0.645, 0.645, 0.055, mat_tank, vertices=20)
    add_cylinder_part("TankDome", (0, 0, tank_base + tank_h + 0.08), 0.62, 0.24, 0.16, mat_tank, vertices=20)
    add_cylinder_part("ManholeLid", (0, 0, tank_base + tank_h + 0.19), 0.19, 0.19, 0.06, mat_tank, vertices=14)
    # PVC plumbing riser pipe
    add_cylinder_part("PvcRiser", (0.54, -0.54, (tank_base + 0.4) * 0.5), 0.026, 0.026, tank_base + 0.4, mat_pvc, vertices=10)

    return export_current_scene_glb("Props/water_tank_tower.glb")


def build_bus_shelter():
    """8. Cantilevered Steel & Tempered Glass Lagos Bus Shelter (open toward -Y = Unity +Z)."""
    clear_scene()
    mat_steel = make_pbr_mat("ShelterSteel", "#374151", roughness=0.35, metallic=0.82)
    mat_yellow = make_pbr_mat("DanfoFasciaYellow", "#f5c518", roughness=0.32, metallic=0.22)
    mat_roof = make_pbr_mat("ShelterRoofAlu", "#cbd5e1", roughness=0.38, metallic=0.65)
    mat_glass = make_pbr_mat("TemperedGlass", "#6796b8", roughness=0.08, metallic=0.35)
    mat_wood = make_pbr_mat("BenchSlats", "#6e472b", roughness=0.62)

    # Rear steel uprights (+Y = back of shelter)
    for px in (-2.15, 0.0, 2.15):
        add_bevel_box(f"Column_{px}", (px, 0.88, 1.48), (0.11, 0.14, 2.96), mat_steel, bevel_width=0.015)
        # Cantilevered roof rib sweeping forward from +0.95Y to -1.15Y
        add_bevel_box(f"CantileverRib_{px}", (px, -0.08, 2.96), (0.09, 2.26, 0.10), mat_steel, bevel_width=0.012, rot_euler=(0.06, 0, 0))

    # Arched roof deck + vivid Lagos yellow front fascia band
    add_bevel_box("RoofDeck", (0.0, -0.08, 3.04), (5.35, 2.38, 0.07), mat_roof, bevel_width=0.015, rot_euler=(0.06, 0, 0))
    add_bevel_box("RoofFascia", (0.0, -1.25, 3.11), (5.40, 0.09, 0.18), mat_yellow, bevel_width=0.015)

    # Rear framed glass windbreak panels
    for gx in (-1.08, 1.08):
        add_bevel_box(f"BackGlass_{gx}", (gx, 0.88, 1.52), (1.98, 0.035, 1.95), mat_glass, bevel_width=0.005)
        add_bevel_box(f"RailTop_{gx}", (gx, 0.88, 2.52), (2.04, 0.06, 0.05), mat_steel, bevel_width=0.006)
        add_bevel_box(f"RailBot_{gx}", (gx, 0.88, 0.52), (2.04, 0.06, 0.05), mat_steel, bevel_width=0.006)

    # Ergonomic 3-slat passenger bench + steel brackets
    for bx in (-1.45, 0.0, 1.45):
        add_bevel_box(f"BenchLeg_{bx}", (bx, 0.42, 0.25), (0.07, 0.46, 0.48), mat_steel, bevel_width=0.008)
    for sy in (0.26, 0.42, 0.58):
        add_bevel_box(f"BenchSlat_{sy:.2f}", (0.0, sy, 0.50), (3.85, 0.12, 0.04), mat_wood, bevel_width=0.008)

    return export_current_scene_glb("Props/bus_shelter_lagos.glb")


def build_lagoon_canoe():
    """9. Sculpted Wooden Makoko / Lagos Lagoon Dugout Fishing Canoe + Outboard Motor (bow faces -Y = Unity +Z)."""
    clear_scene()
    mat_hull = make_pbr_mat("DugoutTimber", "#5e3e24", roughness=0.76)
    mat_trim = make_pbr_mat("GunwalePaintBlue", "#1d70b8", roughness=0.48)
    mat_motor = make_pbr_mat("OutboardCowling", "#1e293b", roughness=0.32, metallic=0.55)
    mat_basket = make_pbr_mat("WovenFishBasket", "#c8a468", roughness=0.82)
    mat_net = make_pbr_mat("FishingNetTeal", "#2a8a7e", roughness=0.85)

    # Sculpted double-ended canoe hull using station cross-sections along Y (-3.15m bow to +3.15m stern)
    bm = bmesh.new()
    stations = 13
    profile_pts = 9  # port gunwale -> port chine -> flat keel -> stbd chine -> stbd gunwale
    hull_len = 6.2
    rings_outer = []
    rings_inner = []
    thick = 0.055

    for i in range(stations):
        u = i / (stations - 1)  # 0 = bow (-Y), 1 = stern (+Y)
        y = -hull_len * 0.5 + u * hull_len
        # Symmetric fullness with slightly broader stern transom for outboard motor
        s = math.sin(u * math.pi)
        half_beam = 0.10 + 0.72 * (s ** 0.68) + (0.14 * (u ** 3))
        sheer_rise = 0.26 * ((abs(u - 0.5) * 2.0) ** 2.2)
        keel_rise = 0.10 * ((abs(u - 0.5) * 2.0) ** 3.0)
        depth = 0.46

        outer_row = []
        inner_row = []
        for p in range(profile_pts):
            # -1 (port gunwale) .. 0 (keel center) .. +1 (starboard gunwale)
            sn = (p / (profile_pts - 1)) * 2.0 - 1.0
            abs_s = abs(sn)
            x_out = sn * half_beam * (0.68 + 0.32 * (abs_s ** 0.75))
            z_out = keel_rise + (abs_s ** 1.85) * depth + sheer_rise * (0.4 + 0.6 * abs_s)
            x_in = x_out * max(0.25, (half_beam - thick) / max(half_beam, 0.12))
            z_in = z_out + thick * (1.0 - 0.55 * abs_s)
            outer_row.append(bm.verts.new((x_out, y, z_out)))
            inner_row.append(bm.verts.new((x_in, y, z_in)))
        rings_outer.append(outer_row)
        rings_inner.append(inner_row)

    for i in range(stations - 1):
        for p in range(profile_pts - 1):
            # Outer hull skin
            f1 = bm.faces.new((rings_outer[i][p], rings_outer[i + 1][p], rings_outer[i + 1][p + 1], rings_outer[i][p + 1]))
            f1.material_index = 1 if (p == 0 or p == profile_pts - 2) else 0
            f1.smooth = True
            # Inner hull skin
            f2 = bm.faces.new((rings_inner[i][p + 1], rings_inner[i + 1][p + 1], rings_inner[i + 1][p], rings_inner[i][p]))
            f2.material_index = 0
            f2.smooth = True
        # Port & starboard gunwale caps
        fg_l = bm.faces.new((rings_outer[i][0], rings_inner[i][0], rings_inner[i + 1][0], rings_outer[i + 1][0]))
        fg_l.material_index = 1
        fg_r = bm.faces.new((rings_inner[i][-1], rings_outer[i][-1], rings_outer[i + 1][-1], rings_inner[i + 1][-1]))
        fg_r.material_index = 1

    # Close bow & stern end caps
    for end_i, rev in ((0, False), (-1, True)):
        for p in range(profile_pts - 1):
            quad = (rings_outer[end_i][p], rings_outer[end_i][p + 1], rings_inner[end_i][p + 1], rings_inner[end_i][p])
            bm.faces.new(list(reversed(quad)) if rev else quad)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    canoe_mesh = bpy.data.meshes.new("DugoutCanoeMesh")
    bm.to_mesh(canoe_mesh)
    bm.free()
    canoe_obj = bpy.data.objects.new("DugoutCanoe", canoe_mesh)
    canoe_obj.data.materials.append(mat_hull)
    canoe_obj.data.materials.append(mat_trim)
    bpy.context.collection.objects.link(canoe_obj)

    # 3 Wooden cross-thwart seats + woven fish basket + folded net + wooden paddle + stern outboard motor
    for ty, tw in ((-1.35, 1.15), (0.0, 1.38), (1.45, 1.24)):
        add_bevel_box(f"Thwart_{ty}", (0.0, ty, 0.38), (tw, 0.24, 0.045), mat_hull, bevel_width=0.008)
    add_cylinder_part("FishBasket", (-0.12, -0.58, 0.28), 0.24, 0.31, 0.34, mat_basket, vertices=14)
    add_bevel_box("NetBundle", (0.18, 0.68, 0.22), (0.58, 0.75, 0.22), mat_net, bevel_width=0.05)
    # Wooden paddle resting along starboard gunwale
    add_cylinder_part("PaddleShaft", (0.54, -0.25, 0.53), 0.018, 0.018, 1.85, mat_basket, vertices=8, rot_euler=(math.pi * 0.48, 0, 0.08))
    add_bevel_box("PaddleBlade", (0.48, -1.25, 0.56), (0.14, 0.46, 0.022), mat_basket, bevel_width=0.008, rot_euler=(0.04, 0, 0.08))
    # Outboard motor at stern (+Y)
    add_bevel_box("OutboardHead", (0.0, 3.16, 0.72), (0.30, 0.42, 0.32), mat_motor, bevel_width=0.035)
    add_cylinder_part("OutboardShaft", (0.0, 3.22, 0.34), 0.035, 0.028, 0.62, mat_motor, vertices=10, rot_euler=(-0.12, 0, 0))

    return export_current_scene_glb("Props/lagoon_canoe.glb")


def build_lagos_glass_tower():
    """10. Modern Victoria Island / Marina / Ikoyi Curtain-Wall Commercial Tower."""
    clear_scene()
    mat_granite = make_pbr_mat("PodiumGranite", "#d6d1c7", roughness=0.42, metallic=0.08)
    mat_glass = make_pbr_mat("CurtainWallGlass", "#3b7ca8", roughness=0.07, metallic=0.58)
    mat_spandrel = make_pbr_mat("SpandrelSlate", "#1e293b", roughness=0.28, metallic=0.65)
    mat_mullion = make_pbr_mat("AnodizedAlu", "#cbd5e1", roughness=0.32, metallic=0.84)
    mat_gold = make_pbr_mat("LobbyBronze", "#c99a2e", roughness=0.28, metallic=0.78)
    mat_beacon = make_pbr_mat("AviationBeacon", "#ef4444", roughness=0.25, emission_hex="#ff2a2a", emission_strength=2.5)

    # 2-storey granite colonnade podium (14.4m x 14.4m x 4.6m) + entrance canopy on -Y (Unity +Z)
    add_bevel_box("PodiumCore", (0, 0, 2.30), (13.4, 13.4, 4.60), mat_spandrel, bevel_width=0.04)
    add_bevel_box("PodiumSlab", (0, 0, 4.65), (14.6, 14.6, 0.42), mat_granite, bevel_width=0.03)
    for cx in (-6.6, -2.2, 2.2, 6.6):
        for cy in (-6.6, 6.6):
            add_bevel_box(f"ColFB_{cx}_{cy}", (cx, cy, 2.25), (0.68, 0.68, 4.50), mat_granite, bevel_width=0.02)
    for cy in (-2.2, 2.2):
        for cx in (-6.6, 6.6):
            add_bevel_box(f"ColLR_{cx}_{cy}", (cx, cy, 2.25), (0.68, 0.68, 4.50), mat_granite, bevel_width=0.02)
    add_bevel_box("EntranceCanopy", (0.0, -7.75, 3.65), (6.4, 1.85, 0.24), mat_gold, bevel_width=0.02)

    # Main reflective glass curtain-wall shaft (z = 4.85 .. 29.85, 12.2m x 12.2m)
    shaft_h = 25.0
    shaft_z0 = 4.85
    add_bevel_box("GlassCore", (0, 0, shaft_z0 + shaft_h * 0.5), (12.0, 12.0, shaft_h), mat_glass, bevel_width=0.05)

    # Chamfered architectural corner piers
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_bevel_box(f"CornerPier_{sx}_{sy}", (sx * 5.95, sy * 5.95, shaft_z0 + shaft_h * 0.5), (0.95, 0.95, shaft_h + 0.4), mat_granite, bevel_width=0.03)

    # Horizontal floor spandrel bands (7 floors along shaft)
    for fl in range(1, 8):
        fz = shaft_z0 + fl * (shaft_h / 7.0)
        add_bevel_box(f"SpandrelBand_{fl}", (0, 0, fz), (12.26, 12.26, 0.34), mat_spandrel, bevel_width=0.01)

    # Vertical anodized aluminum mullions on all 4 facades
    for m_off in (-3.6, -1.2, 1.2, 3.6):
        add_bevel_box(f"MullionNS_{m_off}", (m_off, 0.0, shaft_z0 + shaft_h * 0.5), (0.14, 12.22, shaft_h), mat_mullion, bevel_width=0.008)
        add_bevel_box(f"MullionEW_{m_off}", (0.0, m_off, shaft_z0 + shaft_h * 0.5), (12.22, 0.14, shaft_h), mat_mullion, bevel_width=0.008)

    # Stepped mechanical penthouse crown + rooftop telecom spire & red aviation beacon
    crown_z = shaft_z0 + shaft_h
    add_bevel_box("MechanicalPenthouse", (0, 0, crown_z + 1.35), (9.2, 9.2, 2.70), mat_spandrel, bevel_width=0.04)
    add_bevel_box("CrownParapet", (0, 0, crown_z + 2.82), (9.8, 9.8, 0.32), mat_gold, bevel_width=0.02)
    add_cylinder_part("TelecomSpire", (0, 0, crown_z + 4.85), 0.16, 0.04, 3.90, mat_mullion, vertices=10)
    add_cylinder_part("AviationBeacon", (0, 0, crown_z + 6.88), 0.14, 0.14, 0.22, mat_beacon, vertices=12)

    return export_current_scene_glb("Landmarks/lagos_glass_tower.glb")


# ==============================================================================
# 4. OPTIONAL STUDIO CYCLES SHOWCASE RENDER
# ==============================================================================

def render_showcase(output_png: str, glb_paths):
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    # Enable Metal GPU if available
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

    # Warm Lagos golden-hour studio environment
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.34, 0.44, 0.62, 1.0)
    bg.inputs["Strength"].default_value = 0.85

    # Ground asphalt-slate stage
    mat_stage = make_pbr_mat("ShowcaseStage", "#26292e", roughness=0.42, metallic=0.1)
    add_bevel_box("StageFloor", (0, 0, -0.08), (38.0, 28.0, 0.16), mat_stage, bevel_width=0.02)

    # Import generated GLBs and arrange in a curated semicircle showcase
    layout = [
        ("Vegetation/coconut_palm.glb", (-7.2, 2.2, 0.0), 0.78, 0.2),
        ("Landmarks/lagos_glass_tower.glb", (7.6, 4.2, 0.0), 0.28, -0.35),
        ("Props/bus_shelter_lagos.glb", (-2.6, 3.0, 0.0), 0.85, 0.18),
        ("Props/lagos_street_lamp.glb", (2.6, 3.2, 0.0), 0.75, -0.25),
        ("Props/water_tank_tower.glb", (5.2, 0.8, 0.0), 0.92, -0.3),
        ("Props/pos_kiosk.glb", (-5.0, -0.6, 0.0), 0.95, 0.35),
        ("Props/suya_vendor_stall.glb", (-1.5, -1.1, 0.0), 0.98, 0.15),
        ("Props/lagoon_canoe.glb", (2.2, -1.5, 0.0), 0.68, -0.85),
        ("Props/diesel_generator.glb", (-3.4, -3.1, 0.0), 1.25, 0.4),
        ("Props/lawma_bin.glb", (-0.2, -3.2, 0.0), 1.25, -0.2),
    ]

    for rel, pos, scale, yaw in layout:
        full = os.path.join(MODELS_DIR, rel)
        if not os.path.exists(full):
            continue
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=full)
        added = [o for o in bpy.data.objects if o not in before]
        parent = bpy.data.objects.new(f"Showcase_{os.path.basename(rel)}", None)
        bpy.context.collection.objects.link(parent)
        for o in added:
            if o.parent is None:
                o.parent = parent
        parent.location = pos
        parent.scale = (scale, scale, scale)
        parent.rotation_euler = (0.0, 0.0, yaw)

    # Warm Sun Key Light + Rim Light
    sun_data = bpy.data.lights.new("LagosSunKey", type="SUN")
    sun_data.energy = 4.2
    sun_data.color = (1.0, 0.86, 0.68)
    sun_data.angle = 0.06
    sun_obj = bpy.data.objects.new("LagosSunKey", sun_data)
    sun_obj.rotation_euler = (math.radians(52), math.radians(12), math.radians(-38))
    bpy.context.collection.objects.link(sun_obj)

    fill_data = bpy.data.lights.new("FillArea", type="AREA")
    fill_data.energy = 650.0
    fill_data.size = 10.0
    fill_data.color = (0.72, 0.85, 1.0)
    fill_obj = bpy.data.objects.new("FillArea", fill_data)
    fill_obj.location = (-10.0, -11.0, 8.5)
    fill_obj.rotation_euler = (math.radians(58), 0.0, math.radians(-35))
    bpy.context.collection.objects.link(fill_obj)

    # Camera looking cleanly at the curated display
    cam_data = bpy.data.cameras.new("ShowcaseCam")
    cam_data.lens = 36.0
    cam_obj = bpy.data.objects.new("ShowcaseCam", cam_data)
    cam_obj.location = (0.2, -13.6, 5.6)
    target = Vector((0.3, 0.4, 2.1))
    direction = target - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    os.makedirs(os.path.dirname(os.path.abspath(output_png)), exist_ok=True)
    scene.render.filepath = os.path.abspath(output_png)
    bpy.ops.render.render(write_still=True)
    print(f"[blender-gen] Rendered Cycles showcase: {output_png}")


def main():
    print("[blender-gen] Starting Blender 4.5 PBR Asset & Texture Pipeline...")
    generate_pbr_textures()
    if "--textures-only" in sys.argv:
        print("[blender-gen] Textures regenerated (--textures-only).")
        return
    glb_paths = [
        build_coconut_palm(),
        build_street_lamp(),
        build_pos_kiosk(),
        build_suya_vendor_stall(),
        build_lawma_bin(),
        build_diesel_generator(),
        build_water_tank_tower(),
        build_bus_shelter(),
        build_lagoon_canoe(),
        build_lagos_glass_tower(),
    ]
    if "--showcase" in sys.argv:
        idx = sys.argv.index("--showcase")
        if idx + 1 < len(sys.argv):
            render_showcase(sys.argv[idx + 1], glb_paths)
    print(f"[blender-gen] Done! Generated 11 PBR textures and {len(glb_paths)} 3D GLB assets.")


if __name__ == "__main__":
    main()
