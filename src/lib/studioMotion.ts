import { useEffect, useState, type PointerEvent as ReactPointerEvent, type RefObject } from "react";

/**
 * Updates a CSS custom property `--scroll-progress` (0..1) on the target bar element
 * directly inside requestAnimationFrame so scrolling triggers zero React re-renders.
 */
export function useScrollProgressBar(
  scrollRef: RefObject<HTMLElement | null>,
  barRef: RefObject<HTMLElement | null>,
  resetKey: string,
) {
  useEffect(() => {
    const scroller = scrollRef.current;
    const bar = barRef.current;
    if (!scroller || !bar) return;

    let frame = 0;
    const sync = () => {
      frame = 0;
      const maxScroll = scroller.scrollHeight - scroller.clientHeight;
      const ratio = maxScroll > 24 ? Math.max(0, Math.min(1, scroller.scrollTop / maxScroll)) : 0;
      bar.style.setProperty("--scroll-progress", ratio.toFixed(4));
      bar.dataset.active = ratio > 0.005 ? "true" : "false";
    };

    const schedule = () => {
      if (!frame) frame = window.requestAnimationFrame(sync);
    };

    sync();
    scroller.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule, { passive: true });
    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      scroller.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
    };
  }, [barRef, resetKey, scrollRef]);
}

/**
 * Tracks whether the user has scrolled past the episode hero header and which
 * section ID is currently active in the viewport.
 */
export function useEpisodeScrollSpy(
  scrollRef: RefObject<HTMLElement | null>,
  heroRef: RefObject<HTMLElement | null>,
  sectionIds: readonly string[],
  enabled: boolean,
  resetKey: string,
) {
  const [pastHero, setPastHero] = useState(false);
  const [activeId, setActiveId] = useState(sectionIds[0] ?? "");

  useEffect(() => {
    if (!enabled) {
      setPastHero(false);
      return;
    }
    const scroller = scrollRef.current;
    if (!scroller) return;

    let frame = 0;
    const evaluate = () => {
      frame = 0;
      const scrollerRect = scroller.getBoundingClientRect();
      const hero = heroRef.current;
      if (hero) {
        const heroBottom = hero.getBoundingClientRect().bottom - scrollerRect.top;
        setPastHero(heroBottom < 12);
      } else {
        setPastHero(scroller.scrollTop > 180);
      }

      const activationOffset = scrollerRect.top + 130;
      let current = sectionIds[0] ?? "";
      for (const id of sectionIds) {
        const el = document.getElementById(id);
        if (!el) continue;
        if (el.getBoundingClientRect().top <= activationOffset) {
          current = id;
        }
      }
      if (scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 16) {
        for (let index = sectionIds.length - 1; index >= 0; index -= 1) {
          if (document.getElementById(sectionIds[index])) {
            current = sectionIds[index];
            break;
          }
        }
      }
      setActiveId(current);
    };

    const schedule = () => {
      if (!frame) frame = window.requestAnimationFrame(evaluate);
    };

    evaluate();
    scroller.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule, { passive: true });
    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      scroller.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
    };
  }, [enabled, heroRef, resetKey, scrollRef, sectionIds]);

  return { pastHero, activeId };
}

/**
 * Scroll-reveal animation disabled so cards never get stuck invisible (`opacity: 0`)
 * during fast scrolling or dynamic list renders.
 */
export function useScrollReveal(
  _scrollRef: RefObject<HTMLElement | null>,
  _contentRef: RefObject<HTMLElement | null>,
  _resetKey: string,
) {
  // Intentionally no-op: all [data-reveal] elements render immediately visible.
}

/**
 * Pure GPU pointer-tracking spotlight coordinates (no React state re-renders).
 */
export function updateSpotlightPosition(event: ReactPointerEvent<HTMLElement>) {
  const target = event.currentTarget;
  const rect = target.getBoundingClientRect();
  target.style.setProperty("--spot-x", `${event.clientX - rect.left}px`);
  target.style.setProperty("--spot-y", `${event.clientY - rect.top}px`);
}
