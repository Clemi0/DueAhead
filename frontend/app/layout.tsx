import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DueAhead — Academic feasibility planner",
  description: "Your deadlines don't move. Your plan should.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
