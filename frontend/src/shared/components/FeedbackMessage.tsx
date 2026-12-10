import type { ReactNode } from "react";
import { Check, CircleAlert, Info, TriangleAlert } from "lucide-react";

type Tone = "info" | "success" | "warning" | "error";
const icons = { info: Info, success: Check, warning: TriangleAlert, error: CircleAlert };

/** Use announce=false when an existing live region owns the announcement. */
export function FeedbackMessage({
  tone = "info", title, children, announce = true, className = "",
}: {
  tone?: Tone;
  title?: string;
  children: ReactNode;
  announce?: boolean;
  className?: string;
}) {
  const Icon = icons[tone];
  return (
    <div
      className={`feedback-message feedback-message-${tone} ${className}`.trim()}
      role={announce ? tone === "error" ? "alert" : "status" : undefined}
      aria-atomic={announce ? true : undefined}
    >
      <Icon className="feedback-message-icon" size={18} strokeWidth={1.8} aria-hidden="true" />
      <div className="feedback-message-content">
        {title && <strong>{title}</strong>}
        <div>{children}</div>
      </div>
    </div>
  );
}
