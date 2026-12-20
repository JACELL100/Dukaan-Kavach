import type { Metadata } from "next";
import { InsurerShell } from "./shell";

export const metadata: Metadata = { title: "Insurer console" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return <InsurerShell>{children}</InsurerShell>;
}
