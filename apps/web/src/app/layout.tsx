import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Agentic QA Pipeline",
  description: "Closed-loop, grounded QA verification for everyone",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui, -apple-system, sans-serif", margin: 0, background: "#0b1020", color: "#e5e7eb" }}>
        {children}
      </body>
    </html>
  );
}
