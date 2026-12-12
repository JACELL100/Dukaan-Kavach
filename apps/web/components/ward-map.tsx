"use client";
import type * as GeoJSON from "geojson";
import { useEffect, useRef, useState } from "react";
import type { Map as MLMap, Marker, GeoJSONSource } from "maplibre-gl";
import type { KEvent, OpsMap } from "@/lib/types";
import { Skeleton } from "./ui";

const STYLE = "https://tiles.openfreemap.org/styles/positron";

export default function WardMap({ data, height = 520, focusWard, onWardClick }: { data: OpsMap; height?: number; focusWard?: string; onWardClick?: (code: string) => void }) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MLMap | null>(null);
  const markers = useRef<Marker[]>([]);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let disposed = false;
    (async () => {
      const ml = await import("maplibre-gl");
      if (disposed || !el.current) return;
      const m = new ml.Map({ container: el.current, style: STYLE, center: [72.87, 19.07], zoom: 10.6, attributionControl: { compact: true }, cooperativeGestures: true });
      m.addControl(new ml.NavigationControl({ showCompass: false }), "top-right");
      m.on("error", (e) => { if (!m.isStyleLoaded() && String(e.error?.message).includes("style")) setFailed(true); });
      m.on("load", () => {
        m.addSource("wards", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
        m.addLayer({
          id: "ward-fill",
          type: "fill",
          source: "wards",
          paint: {
            "fill-color": ["interpolate", ["linear"], ["get", "risk"], 0, "#9ecbff", 0.4, "#0071e3", 0.7, "#ff9f0a", 1, "#ff3b30"],
            "fill-opacity": ["case", ["boolean", ["feature-state", "hover"], false], 0.5, 0.32],
          },
        });
        m.addLayer({ id: "ward-line", type: "line", source: "wards", paint: { "line-color": "#0071e3", "line-width": 1.2, "line-opacity": 0.7 } });
        m.addLayer({
          id: "ward-label", type: "symbol", source: "wards",
          layout: { "text-field": ["get", "name"], "text-size": 12, "text-font": ["Noto Sans Regular"] },
          paint: { "text-color": "#1d1d1f", "text-halo-color": "#ffffff", "text-halo-width": 1.4 },
        });
        let hovered: string | number | undefined;
        m.on("mousemove", "ward-fill", (e) => {
          m.getCanvas().style.cursor = "pointer";
          const f = e.features?.[0];
          if (hovered !== undefined) m.setFeatureState({ source: "wards", id: hovered }, { hover: false });
          hovered = f?.id;
          if (hovered !== undefined) m.setFeatureState({ source: "wards", id: hovered }, { hover: true });
        });
        m.on("mouseleave", "ward-fill", () => {
          m.getCanvas().style.cursor = "";
          if (hovered !== undefined) m.setFeatureState({ source: "wards", id: hovered }, { hover: false });
        });
        m.on("click", "ward-fill", (e) => {
          const p = e.features?.[0]?.properties as Record<string, unknown> | undefined;
          if (!p) return;
          new ml.Popup({ closeButton: false })
            .setLngLat(e.lngLat)
            .setHTML(`<strong>${p.name}</strong><br/>Risk ${p.risk_level} · ${p.merchants} shops · ${p.active_policies} policies<br/>Rain today ${p.today_precip_mm ?? "—"} mm`)
            .addTo(m);
          onWardClick?.(String(p.code));
        });
        setReady(true);
      });
      map.current = m;
    })();
    return () => {
      disposed = true;
      map.current?.remove();
      map.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    (async () => {
      const ml = await import("maplibre-gl");
      const fc = { type: "FeatureCollection" as const, features: data.features.map((f, i) => ({ ...f, id: i })) };
      (m.getSource("wards") as GeoJSONSource).setData(fc as GeoJSON.FeatureCollection);
      markers.current.forEach((mk) => mk.remove());
      const centroid = Object.fromEntries(data.features.map((f) => [f.properties.code, f.properties.centroid]));
      markers.current = data.events
        .filter((e: KEvent) => e.status !== "rejected" && centroid[e.ward_code])
        .map((e, i) => {
          const node = document.createElement("div");
          node.className = "pulse-marker";
          node.dataset.peril = e.peril;
          node.title = `${e.peril} · ${e.ward_code} · ${(e.details?.title as string) || e.source}`;
          const [lon, lat] = centroid[e.ward_code];
          return new ml.Marker({ element: node }).setLngLat([lon + ((i % 3) - 1) * 0.004, lat + (Math.floor(i / 3) % 3 - 1) * 0.004]).addTo(m);
        });
      if (data.features.length) {
        const pts = data.features.map((f) => f.properties.centroid);
        const focus = focusWard && centroid[focusWard];
        if (focus) m.easeTo({ center: focus as [number, number], zoom: 12.5, duration: 800 });
        else {
          const lons = pts.map((p) => p[0]);
          const lats = pts.map((p) => p[1]);
          m.fitBounds([[Math.min(...lons) - 0.04, Math.min(...lats) - 0.04], [Math.max(...lons) + 0.04, Math.max(...lats) + 0.04]], { padding: 40, duration: 0 });
        }
      }
    })();
  }, [data, ready, focusWard]);

  return (
    <div className="relative w-full overflow-hidden rounded-[24px] bg-surface-2" style={{ height }}>
      {!ready && !failed && <Skeleton className="absolute inset-0 rounded-none" />}
      {failed && <div className="absolute inset-0 grid place-items-center text-[13px] text-fg-2">Map tiles unavailable</div>}
      <div ref={el} className="absolute inset-0" />
    </div>
  );
}
