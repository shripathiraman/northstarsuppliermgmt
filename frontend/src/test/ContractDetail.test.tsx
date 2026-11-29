import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type * as api from "../api";
import { ContractDetail } from "../components/contracts/ContractDetail";
import { ContractList } from "../components/contracts/ContractList";

const KAVYA: api.UserSummary = {
  id: "u5",
  full_name: "Kavya Rao",
  email: "kavya.rao@northstar.test",
  role: "BUSINESS_OWNER",
  department: "IT Operations",
};

function buildContract(overrides: Partial<api.ContractDetail> = {}): api.ContractDetail {
  return {
    id: "c1",
    contract_ref: "NS-2026-0001",
    title: "Apex IT Services – Support Renewal",
    supplier_name: "Apex IT Services",
    notice_deadline: "2027-01-30",
    days_to_notice: 63,
    bucket: "DUE_SOON",
    awaiting_me: false,
    status: "IN_REVIEW",
    supplier: {
      id: "s1",
      supplier_code: "SUP-0001",
      name: "Apex IT Services",
      country: "LU",
      category: "IT Services",
      erp_reference: null,
      contact_name: null,
      contact_email: null,
      status: "ACTIVE",
      created_at: "2026-09-01T09:00:00Z",
    },
    owner: KAVYA,
    contract_type: "SERVICES",
    start_date: "2024-04-01",
    expiry_date: "2027-03-31",
    notice_period_days: 60,
    is_expired: false,
    value: null,
    currency: null,
    next_action: null,
    current_version: null,
    current_version_is_approved: false,
    approvals: [],
    category: "IT_SERVICES",
    source_reference: null,
    ...overrides,
  } as api.ContractDetail;
}

function renderDetail(contract: api.ContractDetail) {
  return render(
    <ContractDetail
      contract={contract}
      isLoading={false}
      isError={false}
      isNotFound={false}
      hasAnyContracts
      onViewSource={vi.fn()}
    />,
  );
}

describe("ContractDetail category and legacy SharePoint location (AC-8.31, AC-8.32)", () => {
  it("shows the category label in the subtitle", () => {
    renderDetail(buildContract());
    expect(screen.getByText(/IT Services · Supplier/)).toBeInTheDocument();
  });

  it("shows the legacy SharePoint link as reference only, opening in a new tab", () => {
    const url = "https://northstar.sharepoint.com/sites/procurement/contracts/NS-2026-0001";
    renderDetail(buildContract({ source_reference: url }));

    const link = screen.getByRole("link", { name: /Legacy SharePoint folder/ });
    expect(link).toHaveAttribute("href", url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText(/reference only\. The controlled copy is the document under View source\./)).toBeInTheDocument();
  });

  it("shows no legacy link when none is recorded", () => {
    renderDetail(buildContract({ source_reference: null }));
    expect(screen.queryByRole("link", { name: /Legacy SharePoint folder/ })).not.toBeInTheDocument();
  });

  it("never renders a non-https value as a link", () => {
    renderDetail(buildContract({ source_reference: "javascript:alert(1)" }));
    expect(screen.queryByRole("link", { name: /Legacy SharePoint folder/ })).not.toBeInTheDocument();
  });
});

describe("Confidential contract badges", () => {
  it("shows the Confidential badge in ContractDetail only when confidential is true", () => {
    const { rerender } = renderDetail(buildContract({ confidential: true }));
    expect(screen.getByText("Confidential")).toBeInTheDocument();

    rerender(
      <ContractDetail
        contract={buildContract({ confidential: false })}
        isLoading={false}
        isError={false}
        isNotFound={false}
        hasAnyContracts
        onViewSource={vi.fn()}
      />,
    );
    expect(screen.queryByText("Confidential")).not.toBeInTheDocument();
  });

  it("shows the Confidential badge in ContractList only for confidential rows", () => {
    const items: api.ContractListItem[] = [
      {
        id: "c7",
        contract_ref: "NS-2026-0007",
        title: "Lexis Legal – Outside Counsel Retainer",
        supplier_name: "Lexis Legal",
        notice_deadline: "2027-02-01",
        days_to_notice: 65,
        bucket: "DUE_SOON",
        awaiting_me: false,
        status: "IN_REVIEW",
        confidential: true,
      },
      {
        id: "c1",
        contract_ref: "NS-2026-0001",
        title: "Apex IT Services – Support Renewal",
        supplier_name: "Apex IT Services",
        notice_deadline: "2027-01-30",
        days_to_notice: 63,
        bucket: "DUE_SOON",
        awaiting_me: false,
        status: "IN_REVIEW",
        confidential: false,
      },
    ];

    render(
      <ContractList
        items={items}
        total={2}
        selectedId="c7"
        activeSearch=""
        activeBucket={null}
        isLoading={false}
        isError={false}
        isLoadingMore={false}
        onSelect={vi.fn()}
        onLoadMore={vi.fn()}
        onClearSearch={vi.fn()}
        onRetry={vi.fn()}
      />,
    );

    const badges = screen.getAllByTitle("Confidential contract");
    expect(badges).toHaveLength(1);
    expect(badges[0]).toHaveTextContent("Confidential");
  });
});
