import { createRoot } from "react-dom/client";
import { FuelPurchases } from "../../src/features/fuel-cards/components/FuelPurchases";
import "../../src/app/styles.css";
import "../../src/shared/components/list-pagination.css";
import "../../src/features/fuel-cards/components/fuel-register.css";
document.body.style.padding = "16px";
document.getElementById("root")!.style.maxWidth = "900px";
createRoot(document.getElementById("root")!).render(<FuelPurchases cardId="11111111-1111-4111-8111-111111111111" />);
