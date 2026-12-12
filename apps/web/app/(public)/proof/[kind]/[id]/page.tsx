import type { Metadata } from "next";
import { notFound } from "next/navigation";
import ProofClient from "./proof-client";

export const metadata: Metadata = { title: "Proof" };

export default async function Page({ params }: { params: Promise<{ kind: string; id: string }> }) {
  const { kind, id } = await params;
  if (!["policy", "trigger", "payout"].includes(kind)) notFound();
  return <ProofClient kind={kind as "policy" | "trigger" | "payout"} id={id} />;
}
