import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: {
    default: "Eurepraxis",
    template: "%s - Eurepraxis",
  },
  description:
    "Eurepraxis is a research operating system. Every claim stays tied to a passage, and a proposed gap can be walked back to its sources.",
};

/**
 * Applied before the first paint.
 *
 * React cannot set the theme early enough: the document is painted before
 * hydration, so a stored dark preference arrives after a white page has already
 * been shown. Running this synchronously in <head> is what removes that flash,
 * and `suppressHydrationWarning` on <html> is required because this script
 * edits the element React is about to reconcile.
 */
const themeScript = `(function(){try{
var stored=localStorage.getItem("eurepraxis-theme");
var dark=stored?stored==="dark":matchMedia("(prefers-color-scheme: dark)").matches;
document.documentElement.classList.toggle("dark",dark);
document.documentElement.style.colorScheme=dark?"dark":"light";
}catch(e){}})();`

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-full flex flex-col bg-surface text-ink">{children}</body>
    </html>
  );
}
