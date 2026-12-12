import type { Metadata } from "next";
import SoundboxClient from "./soundbox-client";

export const metadata: Metadata = { title: "Soundbox" };
export default function Page() {
  return <SoundboxClient />;
}
