import type { AppSection } from "./navigation";
import { EmptyState } from "../shared/components/EmptyState";
import { WidgetFrame } from "../shared/components/WidgetFrame";

export function WorkspacePage({ section }: { section: AppSection }) {
  const placeholder = "placeholder" in section ? section.placeholder : null;
  if (!placeholder || typeof placeholder !== "object" || !("title" in placeholder) ||
      !("description" in placeholder) || typeof placeholder.title !== "string" ||
      typeof placeholder.description !== "string") return null;

  return (
    <WidgetFrame
      title={section.title}
      icon={section.icon}
      badge="Planowane"
      className="planned-page"
    >
      <EmptyState
        icon={section.icon}
        title={placeholder.title}
        description={placeholder.description}
      />
    </WidgetFrame>
  );
}
