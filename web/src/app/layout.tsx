import "@fontsource/rozha-one/400.css";
import "@fontsource/anek-latin/400.css";
import "@fontsource/anek-latin/500.css";
import "@fontsource/anek-latin/600.css";
import "./twiggy.css";

export const metadata = {
  title: "Twiggy Genie",
  description:
    "Browse nearby menus yourself, or tell Genie what you’re in the mood for. Simulated food ordering in six Indian cities.",
};
export const viewport = { themeColor: "#FAF6EC" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
