#if UNITY_EDITOR
using System.IO;
using UnityEditor;
using UnityEngine;

namespace Rise.EditorTools
{
    // Makes the runtime-created materials work in players: creates the template materials ShaderLib loads from Resources
    // (so the shader and its keyword variants are compiled into the build), configures Blender-generated PBR normal/albedo
    // texture importers, and lists the shaders under Always Included Shaders as a second guarantee.
    public static class ShaderSetup
    {
        const string Dir = "Assets/Rise/Resources/Materials";
        const string TexDir = "Assets/Rise/Resources/Textures";
        static readonly (string asset, string shader, bool emissive, bool normalMapped)[] Templates =
        {
            ("NR_Lit", "Universal Render Pipeline/Lit", false, false),
            ("NR_LitEmissive", "Universal Render Pipeline/Lit", true, false),    // lamps, traffic lights and the objective arrow enable _EMISSION at runtime
            ("NR_LitNormal", "Universal Render Pipeline/Lit", true, true),       // preserves _NORMALMAP & _DETAIL_MULX2 variants in player builds
            ("NR_Unlit", "Universal Render Pipeline/Unlit", false, false),
            ("NR_ParticlesUnlit", "Universal Render Pipeline/Particles/Unlit", false, false),
        };

        [MenuItem("RISE/Prepare Shaders")]
        public static void Prepare()
        {
            PreparePbrTextures();
            Directory.CreateDirectory(Dir);
            int made = 0, listed = 0;
            var bumpSample = AssetDatabase.LoadAssetAtPath<Texture2D>($"{TexDir}/asphalt_normal.png");
            var detailBumpSample = AssetDatabase.LoadAssetAtPath<Texture2D>($"{TexDir}/water_normal.png");

            foreach (var (asset, shaderName, emissive, normalMapped) in Templates)
            {
                var shader = Shader.Find(shaderName);
                if (shader == null) { Debug.LogError($"RISE: shader '{shaderName}' not found in the editor"); continue; }
                string path = $"{Dir}/{asset}.mat";
                var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
                if (mat == null) { mat = new Material(shader); AssetDatabase.CreateAsset(mat, path); made++; }
                else mat.shader = shader;
                if (emissive)
                {
                    mat.EnableKeyword("_EMISSION");
                    mat.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
                    mat.SetColor("_EmissionColor", Color.white);
                }
                if (normalMapped)
                {
                    mat.EnableKeyword("_NORMALMAP");
                    mat.EnableKeyword("_DETAIL_MULX2");
                    if (bumpSample != null && mat.HasProperty("_BumpMap")) mat.SetTexture("_BumpMap", bumpSample);
                    if (detailBumpSample != null && mat.HasProperty("_DetailNormalMap")) mat.SetTexture("_DetailNormalMap", detailBumpSample);
                }
                EditorUtility.SetDirty(mat);
                listed += AlwaysInclude(shader) ? 1 : 0;
            }
            AssetDatabase.SaveAssets();
            Debug.Log($"RISE: shaders & PBR textures prepared ({made} material assets created, {listed} shaders added to Always Included)");
        }

        static void PreparePbrTextures()
        {
            if (!Directory.Exists(TexDir)) return;
            foreach (var file in Directory.GetFiles(TexDir, "*.png"))
            {
                string fileName = Path.GetFileName(file);
                if (fileName.StartsWith("._")) continue;
                string assetPath = file.Replace('\\', '/');
                var importer = AssetImporter.GetAtPath(assetPath) as TextureImporter;
                if (importer == null)
                {
                    AssetDatabase.ImportAsset(assetPath, ImportAssetOptions.ForceSynchronousImport);
                    importer = AssetImporter.GetAtPath(assetPath) as TextureImporter;
                }
                if (importer == null) continue;

                bool isNormal = fileName.Contains("_normal");
                bool isSky = fileName.StartsWith("sky_");
                bool dirty = false;

                var targetType = isNormal ? TextureImporterType.NormalMap : TextureImporterType.Default;
                if (importer.textureType != targetType) { importer.textureType = targetType; dirty = true; }
                if (!isNormal && importer.sRGBTexture != true) { importer.sRGBTexture = true; dirty = true; }
                if (importer.wrapMode != TextureWrapMode.Repeat) { importer.wrapMode = TextureWrapMode.Repeat; dirty = true; }

                bool wantMips = !isSky;
                if (importer.mipmapEnabled != wantMips) { importer.mipmapEnabled = wantMips; dirty = true; }

                int wantAniso = isSky ? 1 : 8;
                if (importer.anisoLevel != wantAniso) { importer.anisoLevel = wantAniso; dirty = true; }

                int wantMax = isSky ? 1024 : 512;
                if (importer.maxTextureSize != wantMax) { importer.maxTextureSize = wantMax; dirty = true; }

                if (dirty) importer.SaveAndReimport();
            }
        }

        static bool AlwaysInclude(Shader shader)
        {
            var graphics = AssetDatabase.LoadAssetAtPath<Object>("ProjectSettings/GraphicsSettings.asset");
            var so = new SerializedObject(graphics);
            var list = so.FindProperty("m_AlwaysIncludedShaders");
            for (int i = 0; i < list.arraySize; i++) if (list.GetArrayElementAtIndex(i).objectReferenceValue == shader) return false;
            list.arraySize++; list.GetArrayElementAtIndex(list.arraySize - 1).objectReferenceValue = shader;
            so.ApplyModifiedPropertiesWithoutUndo();
            return true;
        }

        public static bool AllPresent(out string detail)
        {
            var missing = new System.Collections.Generic.List<string>();
            foreach (var (asset, _, _, _) in Templates) if (AssetDatabase.LoadAssetAtPath<Material>($"{Dir}/{asset}.mat") == null) missing.Add(asset);
            var so = new SerializedObject(AssetDatabase.LoadAssetAtPath<Object>("ProjectSettings/GraphicsSettings.asset"));
            var list = so.FindProperty("m_AlwaysIncludedShaders"); int always = 0;
            for (int i = 0; i < list.arraySize; i++) { var s = list.GetArrayElementAtIndex(i).objectReferenceValue as Shader; if (s != null && s.name.StartsWith("Universal Render Pipeline/")) always++; }
            detail = $"{Templates.Length - missing.Count}/{Templates.Length} template materials, {always} URP shaders in Always Included" + (missing.Count > 0 ? " (missing " + string.Join(", ", missing) + ")" : "");
            return missing.Count == 0 && always >= 3;
        }
    }
}
#endif
