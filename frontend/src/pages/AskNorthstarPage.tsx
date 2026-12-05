import { useState } from "react";
import type { RagCitation } from "../api";
import { DocumentViewer } from "../components/contracts/DocumentViewer";
import { AskPanel } from "../components/knowledge/AskPanel";

export function AskNorthstarPage() {
  const [activeCitation, setActiveCitation] = useState<RagCitation | null>(null);

  return (
    <div className="mx-auto w-full max-w-4xl flex-1 space-y-6 p-4 sm:p-6">
      <header>
        <h1 className="text-xl font-bold text-(--color-foreground)">
          Ask Northstar
        </h1>
        <p className="mt-1 text-sm text-(--color-muted-foreground)">
          Search across your authorized contracts, attachments, supplier compliance files, and policy library with grounded citations.
        </p>
      </header>

      <AskPanel onOpenCitation={setActiveCitation} />

      {activeCitation && (
        <DocumentViewer
          contractId={
            activeCitation.source_kind === "CONTRACT_VERSION"
              ? activeCitation.contract_id ?? undefined
              : undefined
          }
          documentId={
            activeCitation.source_kind === "DOCUMENT_VERSION"
              ? activeCitation.document_id ?? undefined
              : undefined
          }
          contractTitle={activeCitation.title}
          contractRef={
            activeCitation.contract_ref ?? activeCitation.owner_label
          }
          currentVersionId={activeCitation.version_id}
          initialVersionId={activeCitation.version_id}
          initialPage={activeCitation.page_no}
          onClose={() => setActiveCitation(null)}
        />
      )}
    </div>
  );
}
