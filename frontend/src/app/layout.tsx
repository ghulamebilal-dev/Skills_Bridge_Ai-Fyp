import type { Metadata } from "next";
import "./globals.css";
import { Footer, Header } from "@/components/chrome";
import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: "SkillBridge AI — Learn Smart. Grow Faster.",
  description: "An AI-powered learning ecosystem that connects students with personalized " +
    "learning, expert teachers and holistic support. Learn · Grow · Succeed.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Providers>
          <Header />
          <main className="min-h-[70vh]">{children}</main>
          <Footer />
        </Providers>
      </body>
    </html>
  );
}
