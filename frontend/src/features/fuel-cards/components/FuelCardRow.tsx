import { useRef, type PointerEvent, type ReactNode } from "react";
import { GripVertical } from "lucide-react";

type Props = {
  children: ReactNode;
  actions: ReactNode;
  size: string;
  editing: boolean;
  id: string;
  name: string;
  visible: string[];
  disabled: boolean;
  onMove: (from: string, to: string) => void;
};

export function FuelCardRow({
  children,
  actions,
  size,
  editing,
  id,
  name,
  visible,
  disabled,
  onMove,
}: Props) {
  const drag = useRef<{ card: HTMLElement; x: number; y: number } | null>(null);
  const target = useRef<HTMLElement | null>(null);
  function highlight(element: HTMLElement | null) {
    target.current?.classList.remove("fuel-drop-target");
    target.current = element;
    element?.classList.add("fuel-drop-target");
  }
  function finish() {
    const card = drag.current?.card;
    card?.style.removeProperty("translate");
    card?.classList.remove("fuel-dragging");
    drag.current = null;
    highlight(null);
  }
  function destination(event: PointerEvent) {
    return document
      .elementFromPoint(event.clientX, event.clientY)
      ?.closest<HTMLElement>("[data-fuel-id]");
  }
  return (
    <li
      data-fuel-id={id}
      data-size={size}
      data-movable={editing && !disabled}
      onPointerDown={(event) => {
        if (!editing || disabled || !event.isPrimary || event.button !== 0)
          return;
        // Preserve touch scrolling outside the grip.
        if (
          event.pointerType === "touch" &&
          !(event.target as Element).closest(".fuel-drag-handle")
        )
          return;
        const card = event.currentTarget;
        drag.current = { card, x: event.clientX, y: event.clientY };
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={(event) => {
        if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
        if (!drag.current) return;
        const { card, x, y } = drag.current;
        if (
          Math.hypot(event.clientX - x, event.clientY - y) < 4 &&
          !card.classList.contains("fuel-dragging")
        )
          return;
        card.classList.add("fuel-dragging");
        card.style.translate = `${event.clientX - x}px ${event.clientY - y}px`;
        const next = destination(event);
        highlight(next && next.dataset.fuelId !== id ? next : null);
      }}
      onPointerUp={(event) => {
        if (!drag.current || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
        const to = destination(event)?.dataset.fuelId;
        finish();
        if (to && to !== id && visible.includes(to)) onMove(id, to);
      }}
      onLostPointerCapture={finish}
      onPointerCancel={finish}
    >
      {children}
      <div className="fuel-actions" data-editing={editing}>
        {actions}
        {editing && (
          <button
            type="button"
            className="button fuel-drag-handle"
            disabled={disabled}
            aria-label={`Przenieś: ${name}`}
            title="Przeciągnij na inną kartę lub użyj strzałek"
            onKeyDown={(event) => {
              if (
                !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(
                  event.key,
                )
              )
                return;
              event.preventDefault();
              const direction = ["ArrowLeft", "ArrowUp"].includes(event.key)
                ? -1
                : 1;
              const to = visible[visible.indexOf(id) + direction];
              if (to) onMove(id, to);
            }}
          >
            <GripVertical size={17} aria-hidden="true" /> Przeciągnij
          </button>
        )}
      </div>
    </li>
  );
}
