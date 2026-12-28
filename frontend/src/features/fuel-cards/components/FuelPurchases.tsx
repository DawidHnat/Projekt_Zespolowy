import type { FuelPurchaseList } from "../../../shared/api/generated/contracts";
import { useEffect, useState } from "react";
import { api } from "../../../shared/api/client";
import { ListPagination } from "../../../shared/components/ListPagination";
import { ErrorText } from "../../../shared/components/ErrorText";
import { withErrorReference } from "../../../shared/api/error-reference";
import { fuelTime } from "../model/messages";

type Result = FuelPurchaseList;
const quantity = (value: string) => Number(value).toLocaleString("pl-PL", { maximumFractionDigits: 3 });

export function FuelPurchases({ cardId, revision: refresh = 0 }: { cardId: string; revision?: number }) {
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [revision, setRevision] = useState(0);
  const [data, setData] = useState<Result | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const request = new AbortController(); setData(null); setError("");
    api<Result>(`/fuel-cards/${cardId}/purchases?page=${page}&page_size=${size}`, { signal: request.signal })
      .then(value => { if (!request.signal.aborted) setData(value); })
      .catch(failure => { if (!request.signal.aborted) setError(withErrorReference("Nie można pobrać zakupów tej karty.", failure)); });
    return () => request.abort();
  }, [cardId, page, size, revision, refresh]);
  return <section className="fuel-purchases" aria-label="Zakupy przypisane do karty">
    <h3>Zakupy paliwa i pozostałe transakcje</h3>
    {!!data?.total && <p>Raport operatora obejmuje też inne produkty. Zakupy nie są pomiarem spalania.</p>}
    {error ? <div role="alert"><ErrorText message={error} /><button className="button button-secondary" onClick={() => setRevision(value => value + 1)}>Ponów odczyt zakupów</button></div> : !data ? <p role="status">Pobieranie zakupów…</p> : data.total === 0 ? <p>Brak zaimportowanych zakupów tej karty.</p> : <>
      <ul className="fuel-purchase-list">{data.items.map(item => <li key={item.id}>
        <strong>{item.product} · {quantity(item.quantity)} {item.unit}</strong>
        <span>{fuelTime(item.occurred_at)} · {item.station || "Brak stacji"}</span>
        <span>{item.category === "adblue" ? "AdBlue" : item.category === "fuel" ? "Paliwo" : "Pozostałe produkty"}</span>
        <span>Kwota: {quantity(item.amount)} {item.currency} · {item.amount_basis === "gross" ? "brutto" : "podstawa kwoty nieokreślona w źródle"}</span>
        {item.billed_amount !== null && <span>Kwota zafakturowana: {quantity(item.billed_amount)} {item.currency}</span>}
      </li>)}</ul>
      {data.total > 10 && <ListPagination label="Zakupy karty" page={page} pageSize={size} total={data.total} onPage={setPage} onPageSize={value => { setSize(value); setPage(1); }} />}
    </>}
  </section>;
}
