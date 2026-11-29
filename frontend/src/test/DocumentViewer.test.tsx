import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { DocumentViewer } from "../components/contracts/DocumentViewer";
import { sanitizeDocxHtml } from "../utils/docxPreview";

const DOCX_MIME =
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

const MEERA: api.UserSummary = {
  id: "u1",
  full_name: "Meera Iyer",
  email: "meera.iyer@northstar.test",
  role: "PROCUREMENT",
  department: "Procurement",
};

const DOCX_VERSION: api.ContractVersion = {
  id: "v-docx-1",
  version_no: 1,
  version_status: "APPROVED",
  file_name: "Vertex_Licence_v1.docx",
  mime_type: DOCX_MIME,
  size_bytes: 2048,
  sha256: "abc123",
  note: "Initial signed DOCX",
  uploaded_by: MEERA,
  uploaded_at: "2026-11-20T10:00:00Z",
};

function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) {
    crc ^= bytes[i];
    for (let j = 0; j < 8; j++) {
      crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

/** Build a valid uncompressed (STORE) .docx archive in memory for testing. */
function buildTestDocxBlob(heading: string, paragraph: string): Blob {
  const enc = new TextEncoder();
  const files: Array<{ name: string; data: Uint8Array }> = [
    {
      name: "[Content_Types].xml",
      data: enc.encode(
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
          '<Default Extension="xml" ContentType="application/xml"/>' +
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>' +
          "</Types>",
      ),
    },
    {
      name: "_rels/.rels",
      data: enc.encode(
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
          '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
          '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>' +
          "</Relationships>",
      ),
    },
    {
      name: "word/document.xml",
      data: enc.encode(
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
          '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' +
          "<w:body>" +
          `<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>${heading}</w:t></w:r></w:p>` +
          `<w:p><w:r><w:t>${paragraph}</w:t></w:r></w:p>` +
          "</w:body></w:document>",
      ),
    },
  ];

  const localParts: Uint8Array[] = [];
  const centralParts: Uint8Array[] = [];
  let offset = 0;

  for (const file of files) {
    const nameBytes = enc.encode(file.name);
    const sum = crc32(file.data);

    const local = new Uint8Array(30 + nameBytes.length);
    const lv = new DataView(local.buffer);
    lv.setUint32(0, 0x04034b50, true);
    lv.setUint16(4, 20, true);
    lv.setUint32(14, sum, true);
    lv.setUint32(18, file.data.length, true);
    lv.setUint32(22, file.data.length, true);
    lv.setUint16(26, nameBytes.length, true);
    local.set(nameBytes, 30);

    const central = new Uint8Array(46 + nameBytes.length);
    const cv = new DataView(central.buffer);
    cv.setUint32(0, 0x02014b50, true);
    cv.setUint16(4, 20, true);
    cv.setUint16(6, 20, true);
    cv.setUint32(16, sum, true);
    cv.setUint32(20, file.data.length, true);
    cv.setUint32(24, file.data.length, true);
    cv.setUint16(28, nameBytes.length, true);
    cv.setUint32(42, offset, true);
    central.set(nameBytes, 46);

    localParts.push(local, file.data);
    centralParts.push(central);
    offset += local.length + file.data.length;
  }

  const centralSize = centralParts.reduce((acc, p) => acc + p.length, 0);
  const eocd = new Uint8Array(22);
  const ev = new DataView(eocd.buffer);
  ev.setUint32(0, 0x06054b50, true);
  ev.setUint16(8, files.length, true);
  ev.setUint16(10, files.length, true);
  ev.setUint32(12, centralSize, true);
  ev.setUint32(16, offset, true);

  const allParts = [...localParts, ...centralParts, eocd];
  const totalLen = allParts.reduce((acc, p) => acc + p.length, 0);
  const out = new Uint8Array(totalLen);
  let pos = 0;
  for (const part of allParts) {
    out.set(part, pos);
    pos += part.length;
  }
  return new Blob([out], { type: DOCX_MIME });
}

function renderViewer() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <DocumentViewer
        contractId="c3"
        contractTitle="Vertex Software – Licence Renewal"
        contractRef="NS-2026-0003"
        currentVersionId={DOCX_VERSION.id}
        initialVersionId={DOCX_VERSION.id}
        onClose={vi.fn()}
      />
    </QueryClientProvider>,
  );
}

describe("DocumentViewer inline DOCX preview", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "fetchContractVersions").mockResolvedValue([DOCX_VERSION]);
  });

  it("renders valid DOCX content inline without auto-downloading and provides a Download button", async () => {
    const docxBlob = buildTestDocxBlob(
      "Master Software Agreement",
      "Notice period is 60 calendar days prior to renewal.",
    );
    vi.spyOn(api, "fetchVersionFile").mockResolvedValue({
      blob: docxBlob,
      contentType: DOCX_MIME,
      fileName: DOCX_VERSION.file_name,
    });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    renderViewer();

    const preview = await screen.findByTestId("docx-preview");
    expect(preview).toHaveTextContent("Master Software Agreement");
    expect(preview).toHaveTextContent(
      "Notice period is 60 calendar days prior to renewal.",
    );
    expect(clickSpy).not.toHaveBeenCalled();

    const downloadBtn = screen.getByRole("button", {
      name: `Download ${DOCX_VERSION.file_name}`,
    });
    expect(downloadBtn).toBeInTheDocument();
  });

  it("falls back cleanly with a Download file button when DOCX bytes cannot be parsed", async () => {
    vi.spyOn(api, "fetchVersionFile").mockResolvedValue({
      blob: new Blob(["not-a-zip-docx"], { type: DOCX_MIME }),
      contentType: DOCX_MIME,
      fileName: DOCX_VERSION.file_name,
    });

    renderViewer();

    expect(
      await screen.findByText(
        "Unable to render inline preview for this DOCX file. You can download it instead.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download file" })).toBeInTheDocument();

    const user = userEvent.setup();
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    await user.click(screen.getByRole("button", { name: "Download file" }));
    await waitFor(() => expect(clickSpy).toHaveBeenCalledTimes(1));
  });

  it("sanitizes unsafe tags, inline handlers, and javascript URLs from DOCX HTML", () => {
    const clean = sanitizeDocxHtml(
      '<h1>Title</h1><script>alert(1)</script><p onclick="evil()">Clause <a href="javascript:alert(2)">bad</a> <a href="https://example.com">good</a></p>',
    );
    expect(clean).not.toContain("<script");
    expect(clean).not.toContain("onclick");
    expect(clean).not.toContain("javascript:");
    expect(clean).toContain("<h1>Title</h1>");
    expect(clean).toContain('href="https://example.com"');
    expect(clean).toContain('rel="noopener noreferrer"');
  });
});
