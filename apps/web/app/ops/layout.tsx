import type { Metadata } from "next";
import { OpsShell } from "./shell";

export const metadata: Metadata = { title: "Ops console" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return <OpsShell>{children}</OpsShell>;
}
