"use client";
import { Canvas, useFrame } from "@react-three/fiber";
import { Environment, Float, Lightformer } from "@react-three/drei";
import { useMemo, useRef } from "react";
import * as THREE from "three";

function shieldShape() {
  const s = new THREE.Shape();
  s.moveTo(0, 1.25);
  s.bezierCurveTo(0.45, 1.05, 0.8, 1.0, 1.0, 1.0);
  s.lineTo(1.0, 0.1);
  s.bezierCurveTo(1.0, -0.65, 0.45, -1.15, 0, -1.35);
  s.bezierCurveTo(-0.45, -1.15, -1.0, -0.65, -1.0, 0.1);
  s.lineTo(-1.0, 1.0);
  s.bezierCurveTo(-0.8, 1.0, -0.45, 1.05, 0, 1.25);
  return s;
}

function Shield({ accent, animate }: { accent: string; animate: boolean }) {
  const geo = useMemo(() => {
    const g = new THREE.ExtrudeGeometry(shieldShape(), { depth: 0.32, bevelEnabled: true, bevelThickness: 0.12, bevelSize: 0.1, bevelSegments: 12, curveSegments: 48 });
    g.center();
    return g;
  }, []);
  const tick = useMemo(() => {
    const path = new THREE.CatmullRomCurve3([new THREE.Vector3(-0.42, 0.02, 0), new THREE.Vector3(-0.12, -0.3, 0), new THREE.Vector3(0.46, 0.36, 0)], false, "catmullrom", 0.05);
    return new THREE.TubeGeometry(path, 48, 0.075, 16, false);
  }, []);
  const ref = useRef<THREE.Group>(null);
  useFrame((st) => {
    if (!animate || !ref.current) return;
    const t = st.clock.getElapsedTime();
    ref.current.rotation.y = Math.sin(t * 0.35) * 0.35 + st.pointer.x * 0.25;
    ref.current.rotation.x = -st.pointer.y * 0.15;
  });
  return (
    <group ref={ref}>
      <mesh geometry={geo}>
        <meshPhysicalMaterial color="#d8dbe2" metalness={1} roughness={0.14} clearcoat={1} clearcoatRoughness={0.08} envMapIntensity={1.4} />
      </mesh>
      <mesh geometry={tick} position={[0, 0, 0.3]}>
        <meshStandardMaterial color={accent} emissive={accent} emissiveIntensity={1.6} roughness={0.3} toneMapped={false} />
      </mesh>
    </group>
  );
}

function Rain({ count = 700, animate, dark = true }: { count?: number; animate: boolean; dark?: boolean }) {
  const ref = useRef<THREE.InstancedMesh>(null);
  const drops = useMemo(
    () => Array.from({ length: count }, () => ({ x: (Math.random() - 0.5) * 12, y: Math.random() * 10 - 5, z: (Math.random() - 0.5) * 6 - 2, v: 3 + Math.random() * 3 })),
    [count],
  );
  const m = useMemo(() => new THREE.Matrix4(), []);
  useFrame((_, dt) => {
    if (!ref.current) return;
    for (let i = 0; i < drops.length; i++) {
      const d = drops[i];
      if (animate) {
        d.y -= d.v * Math.min(dt, 0.05);
        // drops part around the shield
        if (Math.abs(d.x) < 1.3 && d.z > -0.6 && d.y < 1.6 && d.y > -1.6) d.x += Math.sign(d.x || 1) * 0.04;
        if (d.y < -5) {
          d.y = 5;
          d.x = (Math.random() - 0.5) * 12;
        }
      }
      m.makeTranslation(d.x, d.y, d.z);
      ref.current.setMatrixAt(i, m);
    }
    ref.current.instanceMatrix.needsUpdate = true;
  });
  return (
    <instancedMesh ref={ref} args={[undefined, undefined, count]}>
      <boxGeometry args={[0.008, 0.22, 0.008]} />
      <meshBasicMaterial color={dark ? "#c9d2e3" : "#3b4a66"} transparent opacity={dark ? 0.35 : 0.42} />
    </instancedMesh>
  );
}

function Rings({ animate }: { animate: boolean }) {
  const a = useRef<THREE.Mesh>(null);
  const b = useRef<THREE.Mesh>(null);
  useFrame((st, dt) => {
    if (!animate) return;
    const t = st.clock.elapsedTime;
    // slow, breathing orbits that sway on two axes so the rings feel like flowing silk, not hoops
    if (a.current) { a.current.rotation.z += dt * 0.22; a.current.rotation.x = 1.1 + Math.sin(t * 0.45) * 0.22; a.current.rotation.y = Math.cos(t * 0.3) * 0.25; }
    if (b.current) { b.current.rotation.z -= dt * 0.15; b.current.rotation.x = 1.3 + Math.cos(t * 0.38) * 0.2; b.current.rotation.y = -0.35 + Math.sin(t * 0.27) * 0.3; }
  });
  const mat = <meshPhysicalMaterial color="#c7cad3" metalness={1} roughness={0.2} clearcoat={1} envMapIntensity={1.2} />;
  return (
    <group>
      <mesh ref={a} rotation={[1.15, 0.2, 0]}><torusGeometry args={[1.7, 0.012, 16, 220]} />{mat}</mesh>
      <mesh ref={b} rotation={[1.35, -0.35, 0.4]}><torusGeometry args={[2.0, 0.006, 16, 220]} />{mat}</mesh>
    </group>
  );
}

export default function Hero3D({ accent, reduced, dark = true }: { accent: string; reduced: boolean; dark?: boolean }) {
  return (
    <Canvas dpr={[1, 1.75]} camera={{ position: [0, 0, 7.2], fov: 40 }} frameloop={reduced ? "demand" : "always"} gl={{ antialias: true, alpha: true }}>
      <ambientLight intensity={0.35} />
      <directionalLight position={[3, 4, 5]} intensity={1.4} />
      <Rain animate={!reduced} dark={dark} />
      <Float enabled={!reduced} speed={1.2} rotationIntensity={0.25} floatIntensity={0.6}>
        <Shield accent={accent} animate={!reduced} />
        <Rings animate={!reduced} />
      </Float>
      <Environment resolution={256}>
        <Lightformer intensity={2.2} position={[0, 4, -2]} scale={[10, 2, 1]} />
        <Lightformer intensity={1.4} position={[-5, 0, 1]} rotation-y={Math.PI / 2} scale={[8, 3, 1]} />
        <Lightformer intensity={1.6} color="#b9c9ff" position={[5, -1, 1]} rotation-y={-Math.PI / 2} scale={[8, 3, 1]} />
        <Lightformer intensity={3} position={[0, -4, 3]} scale={[6, 0.6, 1]} />
      </Environment>
    </Canvas>
  );
}
