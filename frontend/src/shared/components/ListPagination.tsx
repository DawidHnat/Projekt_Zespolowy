import { ChevronLeft, ChevronRight } from "lucide-react";
import { PAGE_SIZES, normalizePageSize, pageWindow } from "./pagination-model";

type Props = {
  page: number;
  pageSize: number;
  total: number;
  loading?: boolean;
  // Opt in to keeping the current result on screen while the user changes pages.
  requestedPageSize?: number;
  label: string;
  onPage: (page: number) => void;
  onPageSize: (size: number) => void;
};
export function ListPagination({
  page,
  pageSize,
  total,
  loading = false,
  requestedPageSize,
  label,
  onPage,
  onPageSize,
}: Props) {
  const range = pageWindow(page, pageSize, total);
  const keepPage = requestedPageSize !== undefined;
  const previousDisabled = loading || range.page <= 1;
  const nextDisabled = loading || range.page >= range.pages;
  return (
    <nav className="list-pagination" aria-label={`Strony: ${label}`}>
      <span className="list-range" aria-live="polite" aria-atomic="true" data-pending={keepPage ? loading : undefined}>
        <span>{range.from}–{range.to} z {range.total}</span>
        {keepPage && <span className="list-progress">Pobieranie…</span>}
      </span>
      <label className="list-page-size">
        Na stronę
        <select
          aria-label={`Elementów na stronę: ${label}`}
          value={normalizePageSize(requestedPageSize ?? pageSize)}
          disabled={loading && !keepPage}
          onChange={(e) =>
            onPageSize(normalizePageSize(Number(e.target.value)))
          }
        >
          {PAGE_SIZES.map((size) => (
            <option key={size} value={size}>
              {size}
            </option>
          ))}
        </select>
      </label>
      <div className="list-page-navigation">
        <button
          type="button"
          className="icon-button"
          aria-label={`Poprzednia strona: ${label}`}
          aria-disabled={previousDisabled}
          tabIndex={previousDisabled ? -1 : 0}
          onClick={() => { if (!previousDisabled) onPage(range.page - 1); }}
        >
          <ChevronLeft size={17} />
        </button>
        <span aria-label={`Strona ${range.page} z ${range.pages}`}>
          {range.page} / {range.pages}
        </span>
        <button
          type="button"
          className="icon-button"
          aria-label={`Następna strona: ${label}`}
          aria-disabled={nextDisabled}
          tabIndex={nextDisabled ? -1 : 0}
          onClick={() => { if (!nextDisabled) onPage(range.page + 1); }}
        >
          <ChevronRight size={17} />
        </button>
      </div>
    </nav>
  );
}
