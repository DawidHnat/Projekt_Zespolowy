import { createRoot } from "react-dom/client";
import { FeedbackMessage } from "../../src/shared/components/FeedbackMessage";
import { ErrorText } from "../../src/shared/components/ErrorText";
import "@fontsource-variable/inter";
import "../../src/app/styles.css";
import "../../src/app/fleet-data.css";
import "../../src/app/profile.css";
import "../../src/app/drivers.css";
import "../../src/app/glass.css";
import "../../src/app/backgrounds.css";
import "../../src/shared/components/error-text.css";
import "../../src/shared/components/feedback-message.css";

createRoot(document.getElementById("root")!).render(
  <main style={{ padding: 16, display: "grid", gap: 16, maxWidth: 720, margin: "auto", background: "repeating-linear-gradient(45deg, #fff 0 8px, #000 8px 16px)" }}>
    <h1 style={{ background: "var(--surface)", padding: 12 }}>Komunikaty — test</h1>
    <FeedbackMessage tone="success">Zmiany zostały zapisane. Możesz kontynuować pracę.</FeedbackMessage>
    <section className="profile-card" aria-label="Przykład błędu formularza">
      <FeedbackMessage tone="error" className="profile-error fleet-notice">
        <ErrorText message="Nie udało się zapisać zmian. Twoje dane są zachowane." />
        <button type="button" className="button button-secondary">Spróbuj ponownie</button>
      </FeedbackMessage>
    </section>
    <FeedbackMessage tone="warning">Dane zmieniły się na innym urządzeniu. Sprawdź aktualną wersję przed zapisem.</FeedbackMessage>
    <FeedbackMessage tone="info">Nazwa pliku: {"syntetyczny-bardzo-dlugi-plik-".repeat(8)}.pdf</FeedbackMessage>
  </main>,
);
