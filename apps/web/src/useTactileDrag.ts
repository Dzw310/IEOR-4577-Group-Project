import {
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";

export interface DragView {
  id: string;
  label: string;
  x: number;
  y: number;
  rotation: number;
  target: string | null;
}
export function useTactileDrag(
  onDrop: (source: string, target: string) => void,
) {
  const [drag, setDrag] = useState<DragView | null>(null),
    onDropRef = useRef(onDrop),
    cleanup = useRef<(() => void) | null>(null),
    moved = useRef(false);
  onDropRef.current = onDrop;
  useEffect(() => () => cleanup.current?.(), []);
  function start(event: ReactPointerEvent, id: string, label: string) {
    if (event.button !== 0) return;
    event.preventDefault();
    cleanup.current?.();
    moved.current = false;
    const startX = event.clientX,
      startY = event.clientY;
    let tx = startX,
      ty = startY,
      x = startX,
      y = startY,
      frame = 0,
      target: string | null = null,
      active = false;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    function draw() {
      x += (tx + 14 - x) * (reduced ? 1 : 0.2);
      y += (ty + 14 - y) * (reduced ? 1 : 0.2);
      if (active)
        setDrag({
          id,
          label,
          x,
          y,
          rotation: reduced
            ? 0
            : Math.max(-5, Math.min(5, (tx + 14 - x) * 0.1)),
          target,
        });
      frame = requestAnimationFrame(draw);
    }
    function move(e: PointerEvent) {
      tx = e.clientX;
      ty = e.clientY;
      if (Math.hypot(tx - startX, ty - startY) > 6) {
        active = true;
        moved.current = true;
      }
      const element = document.elementFromPoint(tx, ty);
      target = element?.closest("[data-chat-drop]")
        ? "chat"
        : (element?.closest<HTMLElement>("[data-widget-id]")?.dataset
            .widgetId ?? null);
      e.preventDefault();
    }
    const finish = () => {
      if (active && target) onDropRef.current(id, target);
      stop();
    };
    const keyboard = (e: KeyboardEvent) => {
      if (e.key === "Escape") stop();
    };
    function stop() {
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", finish);
      window.removeEventListener("pointercancel", stop);
      window.removeEventListener("keydown", keyboard);
      window.removeEventListener("blur", stop);
      setDrag(null);
      cleanup.current = null;
    }
    cleanup.current = stop;
    window.addEventListener("pointermove", move, { passive: false });
    window.addEventListener("pointerup", finish, { once: true });
    window.addEventListener("pointercancel", stop, { once: true });
    window.addEventListener("keydown", keyboard);
    window.addEventListener("blur", stop, { once: true });
    frame = requestAnimationFrame(draw);
  }
  return { drag, start, moved };
}
