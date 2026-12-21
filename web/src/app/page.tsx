"use client";
import { MotionConfig } from "motion/react";
import { InviteRedirect } from "../ui/InviteRedirect";
import { StoreProvider } from "../order/store";
import { Overlays } from "../order/Overlays";
import { Header, Hero, Discovery, Footer } from "../landing/Menu";
import { GenieStory, Sharing, Journey } from "../landing/Story";
import { SmoothScroll } from "../landing/SmoothScroll";
import "./landing.css";

export default function Landing() {
  return (
    <MotionConfig reducedMotion="user">
      <StoreProvider landing>
        <div className="tw front">
          <InviteRedirect />
          <SmoothScroll />
          <Header />
          <main>
            <Hero />
            <Discovery />
            <GenieStory />
            <Sharing />
            <Journey />
          </main>
          <Footer />
          <Overlays />
        </div>
      </StoreProvider>
    </MotionConfig>
  );
}
