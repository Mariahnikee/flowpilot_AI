import { useSearchParams } from "react-router";

import { PAGE_SIZE } from "../api/queries";

/** Filters and page number, kept in the address so that Back, reload and sharing work. */
export function useListParams<Name extends string>(...names: Name[]) {
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Math.floor(Number(params.get("page"))) || 1);
  const filters = Object.fromEntries(
    names.map((name) => [name, params.get(name) ?? ""]),
  ) as Record<Name, string>;

  function update(name: Name | "page", value: string) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value) next.set(name, value);
        else next.delete(name);
        if (name !== "page") next.delete("page"); // A new filter starts at the first page.
        return next;
      },
      { replace: name !== "page" },
    );
  }

  return {
    filters,
    page,
    request: { ...filters, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE },
    setFilter: update,
    setPage: (next: number) => update("page", next > 1 ? String(next) : ""),
  };
}
