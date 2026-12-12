import type { Metadata } from "next";
import Landing from "./landing";

export const metadata: Metadata = { title: "When the shop shuts, the money doesn’t" };

export default function Page() {
  return <Landing />;
}
