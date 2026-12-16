import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { enquiriesQuery } from "../api/queries";
import { ButtonLink } from "../components/Button";
import { EmptyState, QueryView } from "../components/Feedback";
import { PageHeader } from "../components/Layout";
import { FilterBar, Pager, SearchFilter, SelectFilter } from "../components/ListControls";
import { StatusBadge } from "../components/StatusBadge";
import { Table } from "../components/Table";
import { When } from "../components/When";
import { humanise, LABELS } from "../lib/labels";
import { useListParams } from "../lib/useListParams";

const STATUSES = Object.entries(LABELS.enquiry).map(([value, [text]]) => [value, text] as const);

export function EnquiriesPage() {
  const { filters, page, request, setFilter, setPage } = useListParams("status", "search");
  const query = useQuery(enquiriesQuery(request));
  const isFiltered = Boolean(filters.status || filters.search);

  return (
    <>
      <PageHeader
        title="Enquiries"
        intro="Every message from a customer, and where it stands."
        action={<ButtonLink to="/app/enquiries/new">Add an enquiry</ButtonLink>}
      />
      <FilterBar>
        <SearchFilter
          label="Search subject or customer"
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
            <EmptyState title={isFiltered ? "No enquiries match" : "No enquiries yet"}>
              {isFiltered
                ? "Try another search or status."
                : "Add one by hand to see how the agents handle it."}
            </EmptyState>
          ) : (
            <>
              <Table
                caption="Enquiries, newest first"
                columns={[
                  { label: "Enquiry" },
                  { label: "Category", wide: true },
                  { label: "Priority", wide: true },
                  { label: "Status" },
                  { label: "Received", wide: true },
                ]}
                rows={items}
                rowKey={(enquiry) => enquiry.id}
                cells={(enquiry) => [
                  <>
                    <Link
                      to={`/app/enquiries/${enquiry.id}`}
                      className="font-medium break-words text-accent hover:underline"
                    >
                      {enquiry.subject}
                    </Link>
                    <p className="text-sm break-all text-muted">
                      {enquiry.customer_name ?? enquiry.customer_email ?? "Unknown customer"}
                    </p>
                  </>,
                  enquiry.category ? humanise(enquiry.category) : <Unset />,
                  enquiry.priority ? humanise(enquiry.priority) : <Unset />,
                  <StatusBadge key="status" group="enquiry" value={enquiry.status} />,
                  <When key="when" at={enquiry.created_at} />,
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

const Unset = () => <span className="text-muted">Not set</span>;
