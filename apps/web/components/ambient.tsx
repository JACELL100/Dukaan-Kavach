"use client";
import { useEffect } from "react";

/** Fixed ambient backdrop (drifting silver light, 3D perspective floor, film grain) + cursor spotlight for `.spot` cards. */
export function Ambient() {
  useEffect(() => {
    let raf = 0;
    const onMove = (e: PointerEvent) => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const el = (e.target as HTMLElement | null)?.closest?.(".spot") as HTMLElement | null;
        if (!el) return;
        const r = el.getBoundingClientRect();
        el.style.setProperty("--mx", `${e.clientX - r.left}px`);
        el.style.setProperty("--my", `${e.clientY - r.top}px`);
      });
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => window.removeEventListener("pointermove", onMove);
  }, []);
  return (
    <div className="ambient" aria-hidden>
      <div className="orb a" />
      <div className="orb b" />
      <div className="orb c" />
      <div className="floor" />
      <div className="grain" />
    </div>
  );
}
