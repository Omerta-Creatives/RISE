using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Rise.World
{
    // Filmic West African URP Volume stack: HDR frame, warm bloom on street lamps & vehicle lights, ACES tonemapping,
    // skylight/sunlight split-toning (ShadowsMidtonesHighlights), crisp contrast, and speed-reactive motion blur &
    // subtle lens chromatic aberration when driving fast or firing NOS.
    public static class PostFx
    {
        static ChromaticAberration chroma;
        static MotionBlur motionBlur;
        static Vignette vignette;

        public static Volume Setup(Camera cam, GameObject host)
        {
            var camData = cam.GetUniversalAdditionalCameraData();
            camData.renderPostProcessing = true;
            camData.antialiasing = AntialiasingMode.SubpixelMorphologicalAntiAliasing;
            camData.antialiasingQuality = AntialiasingQuality.Medium;
            camData.renderShadows = true;
            cam.allowHDR = true;

            var profile = ScriptableObject.CreateInstance<VolumeProfile>();
            profile.name = "Lagos Filmic PBR Look";

            var bloom = profile.Add<Bloom>(true);
            bloom.threshold.Override(0.88f);
            bloom.intensity.Override(0.72f);
            bloom.scatter.Override(0.74f);
            bloom.tint.Override(new Color(1.0f, 0.96f, 0.90f));

            var tone = profile.Add<Tonemapping>(true);
            tone.mode.Override(TonemappingMode.ACES);

            var smh = profile.Add<ShadowsMidtonesHighlights>(true);
            smh.shadows.Override(new Vector4(0.95f, 0.98f, 1.04f, 0f));
            smh.midtones.Override(new Vector4(1.00f, 1.00f, 0.99f, 0f));
            smh.highlights.Override(new Vector4(1.03f, 1.00f, 0.96f, 0f));

            var grade = profile.Add<ColorAdjustments>(true);
            grade.postExposure.Override(0.24f);
            grade.contrast.Override(15f);
            grade.saturation.Override(11f);
            grade.colorFilter.Override(new Color(1.02f, 0.99f, 0.96f));

            chroma = profile.Add<ChromaticAberration>(true);
            chroma.intensity.Override(0f);

            motionBlur = profile.Add<MotionBlur>(true);
            motionBlur.quality.Override(MotionBlurQuality.Medium);
            motionBlur.intensity.Override(0f);

            vignette = profile.Add<Vignette>(true);
            vignette.intensity.Override(0.17f);
            vignette.smoothness.Override(0.56f);

            var volume = host.AddComponent<Volume>();
            volume.isGlobal = true;
            volume.priority = 1f;
            volume.profile = profile;
            return volume;
        }

        // Driven each frame by ThirdPersonCamera so high-speed highway runs and NOS bursts feel visceral without blurring on-foot play.
        public static void SetSpeedEffects(float speed01, bool nosBoost)
        {
            float rush = Mathf.Clamp01((speed01 - 0.35f) / 0.65f);
            if (chroma != null)
                chroma.intensity.value = nosBoost ? 0.24f : rush * 0.08f;
            if (motionBlur != null)
                motionBlur.intensity.value = nosBoost ? 0.32f : rush * 0.16f;
            if (vignette != null)
                vignette.intensity.value = nosBoost ? 0.24f : Mathf.Lerp(0.17f, 0.21f, rush);
        }
    }
}
