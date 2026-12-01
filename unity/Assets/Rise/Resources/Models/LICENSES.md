# Models used by RISE

Copies of files under `../../../../assets`; the licences there apply (`assets/LICENSES.md`, `Vehicles/LICENSE-kenney.txt`,
`Characters/LICENSES.md`). Stadiums and trees are third-party GLBs, Meshopt-compressed
and decoded on import by glTFast with `com.unity.meshopt.decompress`. CesiumMan is CC-BY 4.0 (Cesium / Khronos glTF
Sample Assets).

## First-party Blender 4.5 Procedural Assets (`scripts/blender-generate.py`, `scripts/blender-landmarks-interiors.py` & `scripts/blender-vehicles.py`)

Generated directly from code for *Rise: Hustle or Die Trying* (first-party original geometry and PBR textures):
- **Bespoke Nigerian Hero Vehicles (`scripts/blender-vehicles.py`)**:
  - `Vehicles/lagos_danfo_t3.glb`
  - `Vehicles/lagos_keke_napep.glb`
  - `Vehicles/lagos_okada_boxer.glb`
  - `Vehicles/lamata_brt_bus.glb`
  - `Vehicles/lagos_korope_minibus.glb`
  - `Vehicles/lagos_molue_bus.glb`
  - `Vehicles/npf_hilux_patrol.glb`
  - `Vehicles/lawma_compactor_truck.glb`
  - `Vehicles/nnpc_fuel_tanker.glb`
  - `Vehicles/lasambus_ambulance.glb`
- **Street, Compound & Vegetation (`scripts/blender-generate.py`)**:
  - `Vegetation/coconut_palm.glb`
  - `Props/lagos_street_lamp.glb`
  - `Props/pos_kiosk.glb`
  - `Props/suya_vendor_stall.glb`
  - `Props/lawma_bin.glb`
  - `Props/diesel_generator.glb`
  - `Props/water_tank_tower.glb`
  - `Props/bus_shelter_lagos.glb`
  - `Props/lagoon_canoe.glb`
  - `Landmarks/lagos_glass_tower.glb`
  - `../Textures/{asphalt,pavement,plaster_wall,earth_grass}_{albedo,normal}.png`, `water_normal.png`, `sky_lagos_equirect.png`
- **Hero Lagos Landmarks & Bridges (`scripts/blender-landmarks-interiors.py`)**:
  - `Landmarks/national_theatre_iganmu.glb`
  - `Landmarks/cathedral_marina.glb`
  - `Landmarks/lagos_central_mosque.glb`
  - `Landmarks/civic_centre_vi.glb`
  - `Landmarks/eko_hotel_vi.glb`
  - `Landmarks/tbs_independence_arch.glb`
  - `Landmarks/dangote_refinery_complex.glb`
  - `Landmarks/apapa_port_terminal.glb`
  - `Landmarks/lagos_fuel_station.glb`
  - `Landmarks/lagos_shopping_mall.glb`
  - `Landmarks/cable_stayed_pylon.glb`
  - `Landmarks/lekki_toll_canopy.glb`
- **Enterable 3D Interior Setpieces & Floor PBR (`scripts/blender-landmarks-interiors.py`)**:
  - `Interiors/home_bed_wardrobe.glb`
  - `Interiors/lagos_kitchen_unit.glb`
  - `Interiors/lounge_tv_sectional.glb`
  - `Interiors/gym_boxing_ring.glb`
  - `Interiors/club_dj_stage.glb`
  - `Interiors/snooker_ludo_set.glb`
  - `Interiors/cyber_server_desk.glb`
  - `Interiors/bank_teller_vault.glb`
  - `Interiors/restaurant_buka_set.glb`
  - `Interiors/worship_sanctuary_set.glb`
  - `../Textures/interior_parquet_{albedo,normal}.png`, `../Textures/interior_marble_{albedo,normal}.png`
