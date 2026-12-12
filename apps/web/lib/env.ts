export const env = {
  apiUrl: (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, ""),
  supabaseUrl: process.env.NEXT_PUBLIC_SUPABASE_URL || "",
  supabaseAnonKey: process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "",
  solanaRpc: process.env.NEXT_PUBLIC_SOLANA_RPC || "https://api.devnet.solana.com",
  programId: process.env.NEXT_PUBLIC_PROGRAM_ID || "",
  demoMerchantId: process.env.NEXT_PUBLIC_DEMO_MERCHANT_ID || "",
  devAuth: process.env.NEXT_PUBLIC_DEV_AUTH === "1",
};

export const supabaseConfigured = Boolean(env.supabaseUrl && env.supabaseAnonKey);
