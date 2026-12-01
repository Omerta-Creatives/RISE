using System.Collections.Generic;
using UnityEngine;
using Rise.Data;

namespace Rise.World
{
    // Cantilevered 3-aspect Nigerian traffic lights at every lit grid junction (expressways excluded). One shared cycle:
    // h-green 12 s, amber 2 s, v-green 12 s, amber 2 s. Separate Red, Amber, and Green lenses light up in their real
    // vertical positions under sun visors, with LASTMA black-and-gold pole collars.
    public class TrafficLights : MonoBehaviour
    {
        public const float Cycle = 28f;
        public float T;
        readonly HashSet<(float, float)> lit = new HashSet<(float, float)>();   // (vRoadK, hRoadK)
        Material hRed, hAmber, hGreen, vRed, vAmber, vGreen;
        string lastH = "", lastV = "";
        static readonly Color Green = new Color(0.08f, 0.88f, 0.38f), Amber = new Color(1f, 0.72f, 0.10f), Red = new Color(1f, 0.15f, 0.15f);
        static readonly Color OffRed = new Color(0.16f, 0.05f, 0.05f), OffAmber = new Color(0.16f, 0.12f, 0.04f), OffGreen = new Color(0.04f, 0.14f, 0.07f);
        public int Count => lit.Count;

        public string LightFor(string axis)
        {
            float p = T % Cycle;
            if (axis == "h") return p < 12f ? "green" : p < 14f ? "amber" : "red";
            return p < 14f ? "red" : p < 26f ? "green" : "amber";
        }

        public bool HasLight(float vK, float hK) => lit.Contains((vK, hK));

        public void Build(WorldData data, Transform parent)
        {
            var root = new GameObject("Traffic lights").transform; root.SetParent(parent, false);
            var shader = ShaderLib.Lit;
            hRed = Lamp(shader, "tl-h-red", OffRed); hAmber = Lamp(shader, "tl-h-amber", OffAmber); hGreen = Lamp(shader, "tl-h-green", OffGreen);
            vRed = Lamp(shader, "tl-v-red", OffRed); vAmber = Lamp(shader, "tl-v-amber", OffAmber); vGreen = Lamp(shader, "tl-v-green", OffGreen);

            var pole = new Material(shader) { color = new Color(0.32f, 0.35f, 0.38f) };
            pole.SetFloat("_Smoothness", 0.58f);
            if (pole.HasProperty("_Metallic")) pole.SetFloat("_Metallic", 0.72f);

            var collar = new Material(shader) { color = new Color(0.92f, 0.68f, 0.08f) };
            collar.SetFloat("_Smoothness", 0.45f);

            var head = new Material(shader) { color = new Color(0.09f, 0.10f, 0.12f) };
            head.SetFloat("_Smoothness", 0.40f);

            var backing = new Material(shader) { color = new Color(0.95f, 0.95f, 0.92f) };

            foreach (var j in data.junctions)
            {
                var h = data.FindRoad("h", j.z); var v = data.FindRoad("v", j.x);
                if (h == null || v == null || !h.lights) continue;
                lit.Add((v.k, h.k));
                float hw = v.width * 0.5f + 1.5f, hd = h.width * 0.5f + 1.5f;
                foreach (var (sx, sz, axis) in new[] { (1, 1, "h"), (-1, -1, "h"), (1, -1, "v"), (-1, 1, "v") })
                {
                    var basePos = WorldData.W(j.x + sx * hw, 0.3f, j.z + sz * hd);
                    // Galvanized mast + LASTMA yellow warning band
                    var p = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
                    p.name = "Pole"; p.transform.SetParent(root, false); p.transform.position = basePos + Vector3.up * 2.75f; p.transform.localScale = new Vector3(0.18f, 2.75f, 0.18f);
                    p.GetComponent<MeshRenderer>().sharedMaterial = pole; p.isStatic = true;

                    var colBand = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
                    colBand.name = "PoleBand"; colBand.transform.SetParent(root, false); colBand.transform.position = basePos + Vector3.up * 1.1f; colBand.transform.localScale = new Vector3(0.20f, 0.38f, 0.20f);
                    colBand.GetComponent<MeshRenderer>().sharedMaterial = collar; Remove(colBand.GetComponent<Collider>()); colBand.isStatic = true;

                    // Cantilever arm reaching slightly toward carriageway + 3-aspect signal head with reflective border
                    Vector3 overRoad = axis == "h" ? new Vector3(0f, 0f, -sz * 0.95f) : new Vector3(-sx * 0.95f, 0f, 0f);
                    Vector3 faceDir = axis == "h" ? new Vector3(-sx, 0f, 0f) : new Vector3(0f, 0f, sz);
                    // Wait: original faced along -sz on z for h? Let's keep visibility from all approaches by placing lenses on both front & back faces of the signal box!
                    Vector3 armMid = basePos + Vector3.up * 5.45f + overRoad * 0.5f;
                    var arm = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    arm.name = "SignalArm"; arm.transform.SetParent(root, false); arm.transform.position = armMid;
                    arm.transform.localScale = axis == "h" ? new Vector3(0.10f, 0.10f, 1.05f) : new Vector3(1.05f, 0.10f, 0.10f);
                    arm.GetComponent<MeshRenderer>().sharedMaterial = pole; Remove(arm.GetComponent<Collider>()); arm.isStatic = true;

                    Vector3 headPos = basePos + Vector3.up * 5.25f + overRoad;
                    bool faceAlongX = axis == "h";
                    var border = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    border.name = "Backplate"; border.transform.SetParent(root, false); border.transform.position = headPos;
                    border.transform.localScale = faceAlongX ? new Vector3(0.26f, 1.36f, 0.54f) : new Vector3(0.54f, 1.36f, 0.26f);
                    border.GetComponent<MeshRenderer>().sharedMaterial = backing; Remove(border.GetComponent<Collider>()); border.isStatic = true;

                    var hb = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    hb.name = "Head"; hb.transform.SetParent(root, false); hb.transform.position = headPos;
                    hb.transform.localScale = faceAlongX ? new Vector3(0.32f, 1.26f, 0.44f) : new Vector3(0.44f, 1.26f, 0.32f);
                    hb.GetComponent<MeshRenderer>().sharedMaterial = head; Remove(hb.GetComponent<Collider>()); hb.isStatic = true;

                    (float dy, Material m)[] aspects = axis == "h"
                        ? new[] { (0.38f, hRed), (0.0f, hAmber), (-0.38f, hGreen) }
                        : new[] { (0.38f, vRed), (0.0f, vAmber), (-0.38f, vGreen) };

                    foreach (var (dy, mat) in aspects)
                    {
                        var lamp = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                        lamp.name = "Lamp " + axis; lamp.transform.SetParent(root, false);
                        lamp.transform.position = headPos + Vector3.up * dy;
                        lamp.transform.localScale = faceAlongX ? new Vector3(0.38f, 0.28f, 0.28f) : new Vector3(0.28f, 0.28f, 0.38f);
                        lamp.GetComponent<MeshRenderer>().sharedMaterial = mat;
                        Remove(lamp.GetComponent<Collider>());
                    }
                }
            }
            StaticBatchingUtility.Combine(root.gameObject);
            lastH = ""; lastV = "";
            Apply();
        }

        static Material Lamp(Shader shader, string name, Color off)
        {
            var m = new Material(shader) { name = name, color = off };
            if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", off);
            m.SetFloat("_Smoothness", 0.85f);
            m.EnableKeyword("_EMISSION");
            m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
            m.SetColor("_EmissionColor", Color.black);
            return m;
        }

        static void Remove(Object o) { if (Application.isPlaying) Destroy(o); else DestroyImmediate(o); }

        void Update() { T += Time.deltaTime; Apply(); }

        void Apply()
        {
            if (hRed == null) return;
            string sh = LightFor("h"), sv = LightFor("v");
            if (sh != lastH)
            {
                lastH = sh;
                SetAspect(hRed, sh == "red", Red, OffRed);
                SetAspect(hAmber, sh == "amber", Amber, OffAmber);
                SetAspect(hGreen, sh == "green", Green, OffGreen);
            }
            if (sv != lastV)
            {
                lastV = sv;
                SetAspect(vRed, sv == "red", Red, OffRed);
                SetAspect(vAmber, sv == "amber", Amber, OffAmber);
                SetAspect(vGreen, sv == "green", Green, OffGreen);
            }
        }

        static void SetAspect(Material m, bool on, Color litCol, Color offCol)
        {
            var c = on ? litCol : offCol;
            m.color = c;
            if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", c);
            m.SetColor("_EmissionColor", on ? litCol * 2.8f : Color.black);
        }
    }
}
