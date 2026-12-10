import { useId, useRef, type ButtonHTMLAttributes } from "react";
import { FeedbackMessage } from "./FeedbackMessage";
import "./permission-button.css";

/** A denied action explains its permission requirement without opening a write form. */
export function PermissionButton({
  allowed,
  onClick,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { allowed: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  return (
    <>
      <button
        {...props}
        type={props.type ?? "button"}
        aria-disabled={!allowed || props.disabled || undefined}
        onClick={(event) => {
          if (!allowed) {
            event.preventDefault();
            dialog.current?.showModal();
            return;
          }
          onClick?.(event);
        }}
      >
        {children}
      </button>
      {!allowed && (
        <dialog ref={dialog} className="permission-dialog" aria-labelledby={titleId}>
          <h2 id={titleId}>Brak uprawnień</h2>
          <FeedbackMessage tone="error">
            Nie masz uprawnień do tej operacji. Wymagana jest rola Administrator lub Kierownik floty.
            Poproś administratora o zmianę uprawnień konta.
          </FeedbackMessage>
          <button type="button" className="button button-secondary"
            onClick={() => dialog.current?.close()}>
            Zamknij komunikat
          </button>
        </dialog>
      )}
    </>
  );
}
