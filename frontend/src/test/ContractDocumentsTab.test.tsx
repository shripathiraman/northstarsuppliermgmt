import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../api";
import { ManagedDocumentsTable } from "../components/documents/ManagedDocumentsTable";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    createDocument: vi.fn(),
  };
});

import * as api from "../api";

describe("ContractDocumentsTab", () => {
  it("AC-19.7 shows duplicate warning and allows Upload anyway", async () => {
    vi.mocked(api.createDocument)
      .mockRejectedValueOnce(
        new ApiError(409, "DUPLICATE_FILE", "Duplicate file"),
      )
      .mockResolvedValueOnce({} as never);

    const onRefresh = vi.fn();
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={qc}>
        <ManagedDocumentsTable
          title="Attachments"
          ownerType="CONTRACT"
          contractId="c1"
          documents={[]}
          isLoading={false}
          canWrite={true}
          canArchive={true}
          addLabel="Add attachment"
          onRefresh={onRefresh}
        />
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: /add attachment/i }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/title/i), {
      target: { value: "C1 SOW" },
    });

    const fileInput = screen.getByLabelText(/choose pdf or docx file/i);
    const pdfFile = new File(["%PDF-1.4"], "sow.pdf", {
      type: "application/pdf",
    });
    fireEvent.change(fileInput, { target: { files: [pdfFile] } });

    fireEvent.click(screen.getByRole("button", { name: /^upload$/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/identical file/i);
    });

    fireEvent.click(screen.getByRole("button", { name: /upload anyway/i }));
    await waitFor(() => {
      expect(onRefresh).toHaveBeenCalledTimes(1);
    });
  });

  it("AC-19.12 closes Add attachment dialog on Escape", () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <ManagedDocumentsTable
          title="Attachments"
          ownerType="CONTRACT"
          contractId="c1"
          documents={[]}
          isLoading={false}
          canWrite={true}
          canArchive={false}
          addLabel="Add attachment"
          onRefresh={vi.fn()}
        />
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: /add attachment/i }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
