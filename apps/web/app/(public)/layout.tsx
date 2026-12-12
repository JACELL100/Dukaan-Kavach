import { Footer, SiteNav } from "@/components/nav";

export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <SiteNav />
      <main id="main">{children}</main>
      <Footer />
    </>
  );
}
