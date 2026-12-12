import type { Metadata } from "next";
import { MerchantShell } from "./shell";

export const metadata: Metadata = { title: "Merchant" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <MerchantShell>{children}</MerchantShell>;
}
