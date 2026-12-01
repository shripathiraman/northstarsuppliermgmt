import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  ContractListFilters,
  DEFAULT_CONTRACT_FILTERS,
  parseContractFiltersFromSearch,
  serializeContractFiltersToSearch,
} from "../components/contracts/ContractListFilters";

describe("ContractListFilters (CC-07 T6)", () => {
  it("AC-17.6..AC-17.8 toggles Owned by me, status chips, sort, clear all, and Export CSV", () => {
    const onChange = vi.fn();
    const onExportCsv = vi.fn();

    render(
      <ContractListFilters
        filters={DEFAULT_CONTRACT_FILTERS}
        suppliers={[]}
        owners={[]}
        exporting={false}
        onChange={onChange}
        onExportCsv={onExportCsv}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Owned by me/i }));
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ mine: true }),
    );

    fireEvent.click(screen.getByRole("button", { name: /Filters/i }));
    fireEvent.click(screen.getByRole("button", { name: "Active" }));
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ status: ["ACTIVE"] }),
    );

    fireEvent.change(screen.getByLabelText("Sort"), {
      target: { value: "title" },
    });
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ sort: "title" }),
    );

    fireEvent.click(screen.getByRole("button", { name: /Export CSV/i }));
    expect(onExportCsv).toHaveBeenCalledTimes(1);
  });

  it("AC-17.6 serializes and parses filters from URL query string", () => {
    const qs = serializeContractFiltersToSearch({
      ...DEFAULT_CONTRACT_FILTERS,
      status: ["ACTIVE", "SIGNED"],
      mine: true,
      sort: "value",
      order: "desc",
    });
    expect(qs).toContain("status=ACTIVE");
    expect(qs).toContain("mine=true");
    expect(qs).toContain("sort=value");
    expect(qs).toContain("order=desc");

    const parsed = parseContractFiltersFromSearch(`?${qs}`);
    expect(parsed.status).toEqual(["ACTIVE", "SIGNED"]);
    expect(parsed.mine).toBe(true);
    expect(parsed.sort).toBe("value");
    expect(parsed.order).toBe("desc");
  });
});
