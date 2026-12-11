import { createRoot } from "react-dom/client";
import { FuelCardPreview } from "../../src/features/fuel-cards/components/FuelCardPreview";
import "../../src/app/tokens.css";
document.body.style.margin = "0"; document.getElementById("root")!.style.width = "320px";
const long = "Bardzo długa nazwa ".repeat(12);
createRoot(document.getElementById("root")!).render(<FuelCardPreview name={long} operator={long} lastFour="0012" expiresOn={null} kind="canister" status="blocked" />);
