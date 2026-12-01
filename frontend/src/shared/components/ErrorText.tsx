import { useRef, useState, type ReactNode } from "react";
import { Copy } from "lucide-react";
import { splitReference } from "../api/error-reference";

/** Error text with a copyable reference. Place it inside an existing role="alert". */
export function ErrorText({ message, children }: { message: string; children?: ReactNode }) {
  const { text, id } = splitReference(message);
  return <>{text}{children}{id && <ErrorReference id={id} />}</>;
}

// No key on the ID: polling replaces it and must not take the focus away from the button.
function ErrorReference({ id }: { id: string }) {
  const value = useRef<HTMLElement>(null);
  const [result, setResult] = useState<{ id: string; copied: boolean } | null>(null);
  const current = result?.id === id ? result : null;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(id);
      setResult({ id, copied: true });
    } catch {
      setResult({ id, copied: false });
      if (value.current) window.getSelection()?.selectAllChildren(value.current);
    }
  };

  return <span className="error-reference">
    {" "}<span>ID zgłoszenia: <code ref={value}>{id}</code></span>{" "}
    <button type="button" className="button button-secondary" onClick={() => void copy()}>
      <Copy size={14} aria-hidden="true" /> {current?.copied ? "Skopiowano ID" : "Kopiuj ID"}
    </button>
    {current && !current.copied && <span> Nie udało się skopiować. ID jest zaznaczone, skopiuj je ręcznie.</span>}
  </span>;
}
