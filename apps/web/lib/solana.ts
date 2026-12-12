import { Connection, PublicKey } from "@solana/web3.js";
import { env } from "@/lib/env";

export type ProofKind = "policy" | "trigger" | "payout";

/** Byte offset of the 32-byte hash in each account (8-byte Anchor discriminator first), per plan §8.2. */
const HASH_OFFSET: Record<ProofKind, number> = {
  policy: 8 + 16,
  trigger: 8 + 16 + 8 + 1 + 1 + 8 + 8 + 2,
  payout: 8 + 16 + 32 + 32 + 8,
};

export const uuidBytes = (uuid: string) => {
  const hex = uuid.replace(/-/g, "");
  return Uint8Array.from(hex.match(/.{2}/g) ?? [], (h) => parseInt(h, 16));
};

export const explorerUrl = (kind: "address" | "tx", id: string) =>
  `https://explorer.solana.com/${kind}/${id}?cluster=devnet`;

export type ChainRead =
  | { status: "no-program" }
  | { status: "missing"; pda: string }
  | { status: "found"; pda: string; hash: string }
  | { status: "error"; message: string };

export async function readOnChainHash(kind: ProofKind, id: string, pdaHint?: string | null): Promise<ChainRead> {
  if (!env.programId) return { status: "no-program" };
  try {
    const programId = new PublicKey(env.programId);
    const pda = pdaHint
      ? new PublicKey(pdaHint)
      : (await PublicKey.findProgramAddress([new TextEncoder().encode(kind), uuidBytes(id)], programId))[0];
    const conn = new Connection(env.solanaRpc, "confirmed");
    const info = await conn.getAccountInfo(pda);
    if (!info) return { status: "missing", pda: pda.toBase58() };
    const off = HASH_OFFSET[kind];
    const bytes = info.data.subarray(off, off + 32);
    const hash = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    return { status: "found", pda: pda.toBase58(), hash };
  } catch (e) {
    return { status: "error", message: e instanceof Error ? e.message : String(e) };
  }
}
