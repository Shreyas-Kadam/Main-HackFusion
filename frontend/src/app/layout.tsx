import type { Metadata } from "next";
import "./globals.css";
import { ClientShell } from "./client-shell";

export const metadata: Metadata = {
  title: "HackFusion — Civic Grievance Redressal Portal",
  description: "Agentic AI-Powered Grievance Redressal Ecosystem",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen bg-background text-foreground antialiased">
        <ClientShell>{children}</ClientShell>
      </body>
    </html>
  );
}
