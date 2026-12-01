#!/usr/bin/env node
// Ensures deterministic Unity 6 + glTFast .meta files and NR_LitNormal.mat exist for all
// Blender-generated PBR textures and 3D .glb assets so Unity imports normal maps and models
// cleanly on first open without missing-meta warnings.

import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readdirSync, writeFileSync, readFileSync } from 'node:fs';
import { join, resolve, dirname, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const rootDir = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const resDir = join(rootDir, 'unity', 'Assets', 'Rise', 'Resources');
const texDir = join(resDir, 'Textures');
const matDir = join(resDir, 'Materials');
const modelsDir = join(resDir, 'Models');

function guidFor(relPath) {
  return createHash('md5').update('rise-blender-asset:' + relPath).digest('hex');
}

function readExistingGuid(metaPath) {
  if (!existsSync(metaPath)) return null;
  const m = readFileSync(metaPath, 'utf8').match(/^guid:\s*([0-9a-f]{32})/m);
  return m ? m[1] : null;
}

function writeFolderMeta(folderPath) {
  const metaPath = folderPath + '.meta';
  if (existsSync(metaPath)) return;
  const rel = relative(rootDir, folderPath).replace(/\\/g, '/');
  const guid = guidFor(rel);
  writeFileSync(
    metaPath,
    `fileFormatVersion: 2
guid: ${guid}
folderAsset: yes
DefaultImporter:
  externalObjects: {}
  userData: 
  assetBundleName: 
  assetBundleVariant: 
`
  );
  console.log(`[unity-metas] Created folder meta: ${rel}.meta`);
}

function writeGlbMeta(glbPath) {
  const metaPath = glbPath + '.meta';
  if (existsSync(metaPath)) return;
  const rel = relative(rootDir, glbPath).replace(/\\/g, '/');
  const guid = guidFor(rel);
  writeFileSync(
    metaPath,
    `fileFormatVersion: 2
guid: ${guid}
ScriptedImporter:
  internalIDToNameTable: []
  externalObjects: {}
  serializedVersion: 2
  userData: 
  assetBundleName: 
  assetBundleVariant: 
  script: {fileID: 11500000, guid: 715df9372183c47e389bb6e19fbc3b52, type: 3}
  editorImportSettings:
    generateSecondaryUVSet: 0
  importSettings:
    nodeNameMethod: 1
    animationMethod: 2
    generateMipMaps: 1
    defaultMinFilterMode: 9987
    defaultMagFilterMode: 9729
    anisotropicFilterLevel: 4
  instantiationSettings:
    mask: -1
    layer: 0
    skinUpdateWhenOffscreen: 1
    lightIntensityFactor: 1
    sceneObjectCreation: 2
  assetDependencies: []
  reportItems: []
`
  );
  console.log(`[unity-metas] Created glTFast meta: ${rel}.meta`);
}

function writeTextureMeta(pngPath) {
  const metaPath = pngPath + '.meta';
  const rel = relative(rootDir, pngPath).replace(/\\/g, '/');
  const existing = readExistingGuid(metaPath);
  const guid = existing || guidFor(rel);
  const name = pngPath.split(/[\\/]/).pop() || '';
  const isNormal = name.includes('_normal');
  const isSky = name.startsWith('sky_');
  const isIcon = name.includes('_icon');
  const enableMip = isSky || isIcon ? 0 : 1;
  const sRGB = isNormal ? 0 : 1;
  const texType = isNormal ? 1 : 0;
  const aniso = isSky || isIcon ? 1 : 8;
  const maxSz = isSky ? 1024 : 512;
  const alphaTrans = isIcon ? 1 : 0;

  writeFileSync(
    metaPath,
    `fileFormatVersion: 2
guid: ${guid}
TextureImporter:
  internalIDToNameTable: []
  externalObjects: {}
  serializedVersion: 13
  mipmaps:
    mipMapMode: 0
    enableMipMap: ${enableMip}
    sRGBTexture: ${sRGB}
    linearTexture: 0
    fadeOut: 0
    borderMipMap: 0
    mipMapsPreserveCoverage: 0
    alphaTestReferenceValue: 0.5
    mipMapFadeDistanceStart: 1
    mipMapFadeDistanceEnd: 3
  bumpmap:
    convertToNormalMap: 0
    externalNormalMap: 0
    heightScale: 0.25
    normalMapFilter: 0
    flipGreenChannel: 0
  isReadable: 0
  streamingMipmaps: 0
  streamingMipmapsPriority: 0
  vTOnly: 0
  ignoreMipmapLimit: 0
  grayScaleToAlpha: 0
  generateCubemap: 6
  cubemapConvolution: 0
  seamlessCubemap: 0
  textureFormat: 1
  maxTextureSize: ${maxSz}
  textureSettings:
    serializedVersion: 2
    filterMode: 1
    aniso: ${aniso}
    mipBias: 0
    wrapU: 0
    wrapV: 0
    wrapW: 0
  nPOTScale: 1
  lightmap: 0
  compressionQuality: 50
  spriteMode: 0
  spriteExtrude: 1
  spriteMeshType: 1
  alignment: 0
  spritePivot: {x: 0.5, y: 0.5}
  spritePixelsToUnits: 100
  spriteBorder: {x: 0, y: 0, z: 0, w: 0}
  spriteGenerateFallbackPhysicsShape: 1
  alphaUsage: 1
  alphaIsTransparency: ${alphaTrans}
  spriteTessellationMethod: 0
  spriteTessellationDetail: -1
  spriteGeometrySubdivision: -1
  textureType: ${texType}
  textureShape: 1
  singleChannelComponent: 0
  flipbookRows: 1
  flipbookColumns: 1
  maxTextureSizeSet: 0
  compressionQualitySet: 0
  textureFormatSet: 0
  ignorePngGamma: 0
  applyGammaDecoding: 0
  swizzle: 50462976
  cookieLightType: 0
  platformSettings:
  - serializedVersion: 4
    buildTarget: DefaultTexturePlatform
    maxTextureSize: ${maxSz}
    resizeAlgorithm: 0
    textureFormat: -1
    textureCompression: 1
    compressionQuality: 50
    crunchedCompression: 0
    allowsAlphaSplitting: 0
    overridden: 0
    ignorePlatformSupport: 0
    androidETC2FallbackOverride: 0
    forceMaximumCompressionQuality_BC6H_BC7: 0
  spriteSheet:
    serializedVersion: 2
    sprites: []
    outline: []
    customData: 
    physicsShape: []
    bones: []
    spriteID: 
    internalID: 0
    vertices: []
    indices: 
    edges: []
    weights: []
    secondaryTextures: []
    spriteCustomMetadata:
      entries: []
    nameFileIdTable: {}
  mipmapLimitGroupName: 
  pSDRemoveMatte: 0
  userData: 
  assetBundleName: 
  assetBundleVariant: 
`
  );
  if (!existing) console.log(`[unity-metas] Created TextureImporter meta (normal=${isNormal}): ${rel}.meta`);
  return guid;
}

writeFolderMeta(texDir);

let asphaltNormGuid = null;
let waterNormGuid = null;
if (existsSync(texDir)) {
  for (const f of readdirSync(texDir)) {
    if (f.startsWith('._') || !f.endsWith('.png')) continue;
    const g = writeTextureMeta(join(texDir, f));
    if (f === 'asphalt_normal.png') asphaltNormGuid = g;
    if (f === 'water_normal.png') waterNormGuid = g;
  }
}

function scanGlbs(dir) {
  if (!existsSync(dir)) return;
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (entry.name.startsWith('._')) continue;
    const full = join(dir, entry.name);
    if (entry.isDirectory()) scanGlbs(full);
    else if (entry.name.endsWith('.glb')) writeGlbMeta(full);
  }
}
scanGlbs(modelsDir);

// Ensure NR_LitNormal.mat + .meta exist so _NORMALMAP & _DETAIL_MULX2 variants are always preserved
mkdirSync(matDir, { recursive: true });
const litNormalPath = join(matDir, 'NR_LitNormal.mat');
const litNormalMeta = litNormalPath + '.meta';
const bumpRef = asphaltNormGuid ? `{fileID: 2800000, guid: ${asphaltNormGuid}, type: 3}` : '{fileID: 0}';
const detailBumpRef = waterNormGuid ? `{fileID: 2800000, guid: ${waterNormGuid}, type: 3}` : '{fileID: 0}';

writeFileSync(
  litNormalPath,
  `%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!21 &2100000
Material:
  serializedVersion: 8
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {fileID: 0}
  m_PrefabInstance: {fileID: 0}
  m_PrefabAsset: {fileID: 0}
  m_Name: NR_LitNormal
  m_Shader: {fileID: 4800000, guid: 933532a4fcc9baf4fa0491de14d08ed7, type: 3}
  m_Parent: {fileID: 0}
  m_ModifiedSerializedProperties: 0
  m_ValidKeywords:
  - _DETAIL_MULX2
  - _EMISSION
  - _NORMALMAP
  m_InvalidKeywords: []
  m_LightmapFlags: 1
  m_EnableInstancingVariants: 1
  m_DoubleSidedGI: 0
  m_CustomRenderQueue: -1
  stringTagMap:
    RenderType: Opaque
  disabledShaderPasses:
  - MOTIONVECTORS
  m_LockedProperties: 
  m_SavedProperties:
    serializedVersion: 3
    m_TexEnvs:
    - _BaseMap:
        m_Texture: {fileID: 0}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    - _BumpMap:
        m_Texture: ${bumpRef}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    - _DetailAlbedoMap:
        m_Texture: {fileID: 0}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    - _DetailMask:
        m_Texture: {fileID: 0}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    - _DetailNormalMap:
        m_Texture: ${detailBumpRef}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    - _EmissionMap:
        m_Texture: {fileID: 0}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    - _MainTex:
        m_Texture: {fileID: 0}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    - _MetallicGlossMap:
        m_Texture: {fileID: 0}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    - _OcclusionMap:
        m_Texture: {fileID: 0}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    - _ParallaxMap:
        m_Texture: {fileID: 0}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    - _SpecGlossMap:
        m_Texture: {fileID: 0}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    m_Ints: []
    m_Floats:
    - _BumpScale: 1
    - _Cull: 2
    - _Cutoff: 0.5
    - _DetailAlbedoMapScale: 1
    - _DetailNormalMapScale: 1
    - _EnvironmentReflections: 1
    - _Metallic: 0
    - _OcclusionStrength: 1
    - _ReceiveShadows: 1
    - _Smoothness: 0.5
    - _SpecularHighlights: 1
    - _Surface: 0
    - _WorkflowMode: 1
    - _ZWrite: 1
    m_Colors:
    - _BaseColor: {r: 1, g: 1, b: 1, a: 1}
    - _Color: {r: 1, g: 1, b: 1, a: 1}
    - _EmissionColor: {r: 1, g: 1, b: 1, a: 1}
    - _SpecColor: {r: 0.2, g: 0.2, b: 0.2, a: 1}
  m_BuildTextureStacks: []
  m_AllowLocking: 1
`
);

if (!existsSync(litNormalMeta)) {
  const matRel = relative(rootDir, litNormalPath).replace(/\\/g, '/');
  writeFileSync(
    litNormalMeta,
    `fileFormatVersion: 2
guid: ${guidFor(matRel)}
NativeFormatImporter:
  externalObjects: {}
  mainObjectFileID: 2100000
  userData: 
  assetBundleName: 
  assetBundleVariant: 
`
  );
  console.log(`[unity-metas] Created material + meta: ${matRel}`);
}
