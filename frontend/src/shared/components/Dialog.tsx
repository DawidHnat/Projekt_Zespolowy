import { useRef, type ComponentPropsWithRef, type MouseEvent } from "react";
import { X } from "lucide-react";
import "./dialog.css";

function onBackdrop(event: MouseEvent<HTMLDialogElement>) {
  const { currentTarget, target, clientX, clientY } = event;
  if (target !== currentTarget) return false;
  const rect = currentTarget.getBoundingClientRect();
  return clientX < rect.left || clientX >= rect.right || clientY < rect.top || clientY >= rect.bottom;
}

// A native backdrop targets the dialog itself, just like its padding and scrollbar.
export function Dialog(props: ComponentPropsWithRef<"dialog">) {
  const startedOutside = useRef(false);
  return (
    <dialog
      {...props}
      onPointerDownCapture={event => {
        startedOutside.current = event.isPrimary && event.button === 0 && onBackdrop(event);
        props.onPointerDownCapture?.(event);
      }}
      onClick={event => {
        const dismiss = startedOutside.current && onBackdrop(event);
        startedOutside.current = false;
        props.onClick?.(event);
        if (!dismiss || event.defaultPrevented) return;
        const dialog = event.currentTarget;
        // Follow Escape's cancel path, including busy and unsaved draft guards.
        if (typeof dialog.requestClose === "function") dialog.requestClose();
        else if (dialog.dispatchEvent(new Event("cancel", { cancelable: true }))) dialog.close();
      }}
    />
  );
}

export function DialogHeader({ id, title, disabled, onClose, closeLabel = "Zamknij okno" }: {
  id: string;
  title: string;
  disabled?: boolean;
  onClose: () => void;
  closeLabel?: string;
}) {
  return (
    <header className="dialog-header">
      <h2 id={id}>{title}</h2>
      <button type="button" className="icon-button" aria-label={closeLabel} disabled={disabled} onClick={onClose}>
        <X size={20} aria-hidden="true" />
      </button>
    </header>
  );
}
