import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { AskPanel } from "../components/knowledge/AskPanel";

describe("AskPanel (CC-10 T7)", () => {
  it("AC-20.1 renders suggested questions, cited answer, mode badge, and opens citation", async () => {
    const mockCitation: api.RagCitation = {
      n: 1,
      source_kind: "CONTRACT_VERSION",
      contract_id: "c1-id",
      contract_ref: "NS-2026-0001",
      document_id: null,
      title: "Apex Support Renewal (Agreement)",
      owner_label: "Apex IT Services",
      version_id: "v3-id",
      version_no: 3,
      version_status: "SIGNED",
      page_no: 2,
      section: "§5 Notice",
      snippet: "Written notice must be delivered at least 90 days before expiry.",
      score: 0.82,
    };

    const spy = vi.spyOn(api, "queryKnowledge").mockResolvedValueOnce({
      found: true,
      mode: "hybrid",
      answer: "Written notice must be delivered at least 90 days before expiry [1].",
      answer_kind: "extractive",
      citations: [mockCitation],
    });
    const onOpenCitation = vi.fn();

    render(<AskPanel onOpenCitation={onOpenCitation} />);

    expect(
      screen.getByText(/Northstar's assistant never approves, signs or renews/i),
    ).toBeInTheDocument();

    const suggestion = screen.getByRole("button", {
      name: /What is the notice period for the Apex IT support contract/i,
    });
    fireEvent.click(suggestion);

    await waitFor(() => {
      expect(
        screen.getByText(/Written notice must be delivered at least 90 days before expiry \[1\]/i),
      ).toBeInTheDocument();
    });

    expect(spy).toHaveBeenCalledWith({
      question: "What is the notice period for the Apex IT support contract?",
      contract_id: null,
    });
    expect(screen.getByText("Hybrid")).toBeInTheDocument();
    expect(screen.getByText("Extractive")).toBeInTheDocument();

    const chip = screen.getByRole("button", {
      name: /Open source \[1\]: Apex IT Services · Agreement v3 · Signed · §5 Notice · p\.2/i,
    });
    fireEvent.click(chip);
    expect(onOpenCitation).toHaveBeenCalledWith(mockCitation);

    spy.mockRestore();
  });

  it("AC-20.3 renders not-found state with access explanation and keyword badge", async () => {
    const spy = vi.spyOn(api, "queryKnowledge").mockResolvedValueOnce({
      found: false,
      mode: "keyword",
      answer: "This is not in the documents you can access.",
      answer_kind: "extractive",
      citations: [],
    });

    render(
      <AskPanel
        contractId="c1-id"
        contractRef="NS-2026-0001"
        compact
        onOpenCitation={vi.fn()}
      />,
    );

    const input = screen.getByPlaceholderText(/Ask about clauses, notice, or terms in NS-2026-0001/i);
    fireEvent.change(input, { target: { value: "retainer fee" } });
    fireEvent.click(screen.getByRole("button", { name: /^Ask$/i }));

    await waitFor(() => {
      expect(
        screen.getByText("This is not in the documents you can access."),
      ).toBeInTheDocument();
    });
    expect(
      screen.getByText("Only documents you can access are searched."),
    ).toBeInTheDocument();
    expect(screen.getByText("Keyword")).toBeInTheDocument();
    expect(spy).toHaveBeenCalledWith({
      question: "retainer fee",
      contract_id: "c1-id",
    });

    spy.mockRestore();
  });
});
