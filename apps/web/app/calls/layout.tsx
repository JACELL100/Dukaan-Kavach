import type { Metadata } from "next";
import { CallsShell } from "./shell";

export const metadata: Metadata = { title: "AI calling agent" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return <CallsShell>{children}</CallsShell>;
}
