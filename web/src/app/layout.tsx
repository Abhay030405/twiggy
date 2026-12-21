import "./style.css";
export const metadata = {
  title: "Twiggy Genie • Food ordering",
  description: "Discover local food and build a cart with Genie.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
