import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import { api } from "../../src/shared/api/client";
import type { OilService } from "../../src/shared/api/generated/contracts";
import { ServiceDialog } from "../../src/features/maintenance/components/ServiceDialog";
import "../../src/app/tokens.css";
import "../../src/app/styles.css";
import "../../src/features/maintenance/components/service.css";

function Harness({ item }: { item: OilService }) {
  const [open, setOpen] = useState(false);
  return <main><button onClick={() => setOpen(true)}>Otwórz interwał w StrictMode</button>
    {open && <ServiceDialog item={item} mode="interval" onClose={() => setOpen(false)} onSaved={() => setOpen(false)} />}
  </main>;
}
const item = await api<OilService>("/maintenance/oil/11111111-1111-4111-8111-111111111111");
createRoot(document.getElementById("root")!).render(<StrictMode><Harness item={item} /></StrictMode>);
