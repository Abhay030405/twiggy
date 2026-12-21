import { useEffect } from "react";
import gsap from "gsap";
import { ScrollToPlugin } from "gsap/ScrollToPlugin";

gsap.registerPlugin(ScrollToPlugin);

/** True when something under the pointer can use this scroll itself. */
function nested(target: EventTarget | null, delta: number) {
  let el = target instanceof Element ? target : null;
  for (; el && el !== document.body; el = el.parentElement) {
    const room = el.scrollHeight - el.clientHeight;
    if (room < 1 || !/auto|scroll/.test(getComputedStyle(el).overflowY))
      continue;
    if (delta > 0 ? el.scrollTop < room - 1 : el.scrollTop > 0) return true;
  }
  return false;
}

/**
 * GSAP eases the page's own scroll position after each wheel turn. Nothing is
 * wrapped or transformed, so sticky sections and scroll-linked motion still
 * work. Touch, keys, the scrollbar and reduced motion keep native scrolling.
 */
export function SmoothScroll() {
  useEffect(() => {
    const media = gsap.matchMedia();
    media.add("(prefers-reduced-motion: no-preference)", () => {
      const page = document.documentElement;
      let goal = 0;
      let tween: gsap.core.Tween | undefined;
      const wheel = (e: WheelEvent) => {
        if (
          e.defaultPrevented ||
          e.ctrlKey ||
          e.shiftKey ||
          Math.abs(e.deltaX) > Math.abs(e.deltaY) ||
          page.classList.contains("locked") ||
          nested(e.target, e.deltaY)
        )
          return;
        const unit = [1, 33, innerHeight][e.deltaMode];
        const from = tween?.isActive() ? goal : scrollY;
        const end = page.scrollHeight - innerHeight;
        goal = gsap.utils.clamp(0, end, from + e.deltaY * unit);
        e.preventDefault();
        tween?.kill();
        tween = gsap.to(window, {
          duration: 0.9,
          ease: "power3.out",
          // Stop as soon as a key, the scrollbar or the page moves it instead.
          scrollTo: { y: goal, autoKill: true },
        });
      };
      // Opening the bag or a dish holds the page still at once.
      const lock = new MutationObserver(() => {
        if (page.classList.contains("locked")) tween?.kill();
      });
      lock.observe(page, { attributeFilter: ["class"] });
      addEventListener("wheel", wheel, { passive: false });
      return () => {
        removeEventListener("wheel", wheel);
        lock.disconnect();
        tween?.kill();
      };
    });
    return () => media.revert();
  }, []);
  return null;
}
