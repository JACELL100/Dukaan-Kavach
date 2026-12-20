"use client";
import { Canvas, useFrame } from "@react-three/fiber";
import { ContactShadows, Environment, Html, Lightformer, OrbitControls, RoundedBox } from "@react-three/drei";
import { useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";

/** Grille: a perforated disc (instanced holes) that pulses while the box speaks. */
function Grille({ speaking }: { speaking: boolean }) {
  const ref = useRef<THREE.Group>(null);
  const holes = useMemo(() => {
    const pts: [number, number][] = [];
    for (let r = 0.09; r < 0.78; r += 0.085) {
      const n = Math.max(6, Math.round((2 * Math.PI * r) / 0.085));
      for (let i = 0; i < n; i++) pts.push([Math.cos((i / n) * Math.PI * 2) * r, Math.sin((i / n) * Math.PI * 2) * r]);
    }
    return pts;
  }, []);
  const inst = useRef<THREE.InstancedMesh>(null);
  useLayoutEffect(() => {
    if (!inst.current) return;
    const m = new THREE.Matrix4();
    holes.forEach(([x, y], i) => { m.makeRotationX(Math.PI / 2); m.setPosition(x, y, 0.004); inst.current!.setMatrixAt(i, m); });
    inst.current.instanceMatrix.needsUpdate = true;
  }, [holes]);
  useFrame((st) => {
    if (!ref.current) return;
    const s = speaking ? 1 + Math.abs(Math.sin(st.clock.elapsedTime * 14)) * 0.035 : 1;
    ref.current.scale.lerp(new THREE.Vector3(s, s, 1), 0.4);
  });
  return (
    <group ref={ref} position={[0, -0.18, 0.81]}>
      <mesh><circleGeometry args={[0.84, 96]} /><meshPhysicalMaterial color="#0c0d10" metalness={0.6} roughness={0.45} /></mesh>
      <mesh position={[0, 0, 0.002]}><ringGeometry args={[0.84, 0.9, 96]} /><meshPhysicalMaterial color="#c9ccd4" metalness={1} roughness={0.2} /></mesh>
      <instancedMesh ref={inst} args={[undefined, undefined, holes.length]}>
        <cylinderGeometry args={[0.022, 0.022, 0.01, 12]} />
        <meshBasicMaterial color="#000000" />
      </instancedMesh>
    </group>
  );
}

function SoundRings({ speaking }: { speaking: boolean }) {
  const rings = [useRef<THREE.Mesh>(null), useRef<THREE.Mesh>(null), useRef<THREE.Mesh>(null)];
  useFrame((st) => {
    rings.forEach((r, i) => {
      if (!r.current) return;
      const t = ((st.clock.elapsedTime * 0.9 + i / 3) % 1);
      const s = 1 + t * 1.6;
      r.current.scale.set(s, s, 1);
      (r.current.material as THREE.MeshBasicMaterial).opacity = speaking ? (1 - t) * 0.5 : 0;
    });
  });
  return (
    <group position={[0, -0.18, 0.86]}>
      {rings.map((r, i) => (
        <mesh key={i} ref={r}><ringGeometry args={[0.9, 0.93, 96]} /><meshBasicMaterial color="#8ab4ff" transparent opacity={0} /></mesh>
      ))}
    </group>
  );
}

function qrTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 256;
  const g = c.getContext("2d")!;
  g.fillStyle = "#fff"; g.fillRect(0, 0, 256, 256);
  g.fillStyle = "#0b0c10";
  let seed = 7;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  for (let y = 0; y < 29; y++) for (let x = 0; x < 29; x++) if (rnd() > 0.52) g.fillRect(14 + x * 8, 14 + y * 8, 8, 8);
  const eye = (x: number, y: number) => { g.fillStyle = "#0b0c10"; g.fillRect(x, y, 56, 56); g.fillStyle = "#fff"; g.fillRect(x + 8, y + 8, 40, 40); g.fillStyle = "#0b0c10"; g.fillRect(x + 16, y + 16, 24, 24); };
  eye(14, 14); eye(186, 14); eye(14, 186);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function Device({ display, speaking, online, label }: { display: string; speaking: boolean; online: boolean; label: string }) {
  const led = useRef<THREE.MeshStandardMaterial>(null);
  const qr = useMemo(() => (typeof document !== "undefined" ? qrTexture() : null), []);
  useFrame((st) => {
    if (led.current) led.current.emissiveIntensity = online ? (speaking ? 2.5 + Math.sin(st.clock.elapsedTime * 12) * 1.5 : 1.4) : 0.2;
  });
  const body = <meshPhysicalMaterial color="#132652" metalness={0.25} roughness={0.32} clearcoat={1} clearcoatRoughness={0.12} />;
  return (
    <group position={[0, -0.1, 0]}>
      {/* body */}
      <RoundedBox args={[2.1, 2.3, 1.6]} radius={0.42} smoothness={8}>{body}</RoundedBox>
      {/* front bezel */}
      <RoundedBox args={[1.86, 2.06, 0.06]} radius={0.3} smoothness={6} position={[0, 0, 0.79]}>
        <meshPhysicalMaterial color="#0e1c3e" metalness={0.3} roughness={0.5} />
      </RoundedBox>
      <Grille speaking={speaking} />
      <SoundRings speaking={speaking} />
      {/* display */}
      <group position={[0, 0.78, 0.83]}>
        <RoundedBox args={[1.36, 0.38, 0.04]} radius={0.06} smoothness={4}><meshPhysicalMaterial color="#020a06" roughness={0.15} clearcoat={1} /></RoundedBox>
        <Html transform position={[0, 0, 0.03]} distanceFactor={1.6} pointerEvents="none">
          <div style={{ width: 300, height: 82, display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 16px", fontFamily: "ui-monospace, Menlo, monospace", color: "#5bf0a5", textShadow: "0 0 10px #5bf0a5aa" }}>
            <span style={{ fontSize: 13, letterSpacing: 3, opacity: 0.65 }}>{label}</span>
            <span style={{ fontSize: 34, fontWeight: 700 }}>{display}</span>
          </div>
        </Html>
      </group>
      {/* status LED */}
      <mesh position={[0.74, 0.78, 0.83]}><sphereGeometry args={[0.035, 16, 16]} /><meshStandardMaterial ref={led} color={online ? "#5bf0a5" : "#ff5f57"} emissive={online ? "#5bf0a5" : "#ff5f57"} toneMapped={false} /></mesh>
      {/* top buttons */}
      {[-0.45, 0, 0.45].map((x) => (
        <RoundedBox key={x} args={[0.32, 0.08, 0.2]} radius={0.04} smoothness={4} position={[x, 1.17, 0.2]}>
          <meshPhysicalMaterial color="#d6d9e0" metalness={0.9} roughness={0.25} />
        </RoundedBox>
      ))}
      {/* QR stand card behind */}
      <group position={[0, 1.55, -0.55]} rotation={[-0.18, 0, 0]}>
        <RoundedBox args={[1.5, 1.3, 0.05]} radius={0.08} smoothness={4}><meshPhysicalMaterial color="#f4f5f7" roughness={0.4} clearcoat={0.6} /></RoundedBox>
        {qr && <mesh position={[0, 0.02, 0.03]}><planeGeometry args={[0.95, 0.95]} /><meshBasicMaterial map={qr} toneMapped={false} /></mesh>}
        <Html transform position={[0, -0.55, 0.03]} distanceFactor={1.6} pointerEvents="none">
          <div style={{ fontFamily: "system-ui", fontSize: 12, fontWeight: 600, color: "#132652", letterSpacing: 2 }}>SCAN · PAY · PROTECTED</div>
        </Html>
      </group>
      {/* rubber feet */}
      <mesh position={[0, -1.16, 0]}><cylinderGeometry args={[0.85, 0.9, 0.04, 64]} /><meshStandardMaterial color="#05070c" roughness={0.9} /></mesh>
    </group>
  );
}

export default function Soundbox3D({ display, speaking, online, label = "KAVACH" }: { display: string; speaking: boolean; online: boolean; label?: string }) {
  return (
    <Canvas dpr={[1, 1.75]} camera={{ position: [2.4, 1.4, 5.2], fov: 38 }} gl={{ antialias: true, alpha: true }}>
      <ambientLight intensity={0.4} />
      <directionalLight position={[3, 5, 4]} intensity={1.6} />
      <Device display={display} speaking={speaking} online={online} label={label} />
      <ContactShadows position={[0, -1.32, 0]} opacity={0.55} scale={7} blur={2.6} far={2.5} />
      <Environment resolution={256}>
        <Lightformer intensity={2.2} position={[0, 5, -2]} scale={[10, 2, 1]} />
        <Lightformer intensity={1.2} position={[-5, 1, 2]} rotation-y={Math.PI / 2} scale={[6, 3, 1]} />
        <Lightformer intensity={1.4} color="#b9c9ff" position={[5, 0, 1]} rotation-y={-Math.PI / 2} scale={[6, 3, 1]} />
      </Environment>
      {/* drag = rotate, right-drag / two-finger = move, wheel = zoom */}
      <OrbitControls enablePan enableZoom minDistance={3.5} maxDistance={9} autoRotate autoRotateSpeed={0.8} enableDamping makeDefault />
    </Canvas>
  );
}
