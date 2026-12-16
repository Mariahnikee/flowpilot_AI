import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { leadsQuery } from "../api/queries";
import { EmptyState, QueryView } from "../components/Feedback";
import { PageHeader } from "../components/Layout";
import { FilterBar, Pager, SearchFilter, SelectFilter } from "../components/ListControls";
import { StatusBadge } from "../components/StatusBadge";
import { Table } from "../components/Table";
import { When } from "../components/When";
import { LABELS } from "../lib/labels";
import { useListParams } from "../lib/useListParams";

const STATUSES = Object.entries(LABELS.lead).map(([value, [text]]) => [value, text] as const);

export function LeadsPage() {
  const { filters, page, request, setFilter, setPage } = useListParams("status", "search");
  const query = useQuery(leadsQuery(request));
  const isFiltered = Boolean(filters.status || filters.search);

  return (
    <>
      <PageHeader
        title="Leads"
        intro="People who may become customers. The lead agent adds them from enquiries."
      />
      <FilterBar>
        <SearchFilter
          label="Search name, contact or company"
          value={filters.search}
          onChange={(value) => setFilter("search", value)}
        />
        <SelectFilter
          label="Status"
          value={filters.status}
          onChange={(value) => setFilter("status", value)}
          options={STATUSES}
        />
      </FilterBar>
      <QueryView query={query}>
        {({ items, total }) =>
          items.length === 0 ? (
            <EmptyState title={isFiltered ? "No leads match" : "No leads yet"}>
              {isFiltered
                ? "Try another search or status."
                : "A lead is created when a sales, booking or partnership enquiry is processed."}
            </EmptyState>
          ) : (
            <>
              <Table
                caption="Leads, newest first"
                columns={[
                  { label: "Lead" },
                  { label: "Company", wide: true },
                  { label: "Status" },
                  { label: "Added", wide: true },
                ]}
                rows={items}
                rowKey={(lead) => lead.id}
                cells={(lead) => [
                  <>
                    <Link
                      to={`/app/leads/${lead.id}`}
                      className="font-medium break-words text-accent hover:underline"
                    >
                      {lead.full_name}
                    </Link>
                    <p className="text-sm break-all text-muted">{lead.email ?? lead.phone}</p>
                  </>,
                  lead.company ?? <span className="text-muted">Not set</span>,
                  <StatusBadge key="status" group="lead" value={lead.status} />,
                  <When key="when" at={lead.created_at} />,
                ]}
              />
              <Pager page={page} total={total} onChange={setPage} />
            </>
          )
        }
      </QueryView>
    </>
  );
}
