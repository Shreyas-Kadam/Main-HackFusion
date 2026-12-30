/* Root layout for HackFusion Next.js app. */

export const metadata = {
  title: "HackFusion — Grievance Redressal",
  description: "Agentic AI-Powered Grievance Redressal Ecosystem",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
