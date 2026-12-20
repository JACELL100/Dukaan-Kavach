"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";
import { motion } from "framer-motion";
import { AuthForm } from "@/components/auth-form";
import { ShieldGlyph } from "@/components/logo";
import { Card } from "@/components/ui";
import { useSession } from "@/components/session";

function Login() {
  const router = useRouter();
  const sp = useSearchParams();
  const next = sp.get("next") || "";
  const { signedIn, me } = useSession();
  const dest = next || (me?.user.role === "ops" ? "/ops" : me?.user.role === "insurer" ? "/insurer" : "/m");
  useEffect(() => { if (signedIn && me) router.replace(dest); }, [signedIn, me, dest, router]);
  return (
    <section className="mx-auto flex min-h-[calc(100dvh-8rem)] max-w-md flex-col justify-center px-5 py-16">
      <motion.div initial={{ opacity: 0, y: 24, rotateX: 10 }} animate={{ opacity: 1, y: 0, rotateX: 0 }} transition={{ type: "spring", stiffness: 140, damping: 20 }} style={{ transformPerspective: 1200 }}>
        <Card className="p-8 sm:p-10">
          <div className="relative z-[2] flex flex-col items-center text-center">
            <ShieldGlyph className="size-14" />
            <h1 className="text-metal mt-5 text-[30px] font-semibold tracking-[-0.03em]">Welcome to Kavach</h1>
            <p className="mt-1.5 text-[15px] text-fg-2">Sign in to your shop, the ops console or the insurer console.</p>
          </div>
          <div className="relative z-[2] mt-7"><AuthForm next={dest} onDone={() => router.replace(dest)} /></div>
        </Card>
      </motion.div>
      <p className="mt-6 text-center text-[13px] text-fg-2">By continuing you agree to share your Paytm sales data for this cover. <Link href="/" className="text-accent">Back to home</Link></p>
    </section>
  );
}

export default function Page() {
  return <Suspense><Login /></Suspense>;
}
