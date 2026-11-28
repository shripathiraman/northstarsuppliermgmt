import mammoth from "mammoth";

const ALLOWED_TAGS = new Set([
  "a",
  "b",
  "blockquote",
  "br",
  "code",
  "div",
  "em",
  "h1",
  "h2",
  "h3",
  "h4",
  "h5",
  "h6",
  "hr",
  "i",
  "img",
  "li",
  "ol",
  "p",
  "pre",
  "s",
  "span",
  "strong",
  "sub",
  "sup",
  "table",
  "tbody",
  "td",
  "tfoot",
  "th",
  "thead",
  "tr",
  "u",
  "ul",
]);

const DROP_WITH_CONTENT_TAGS = new Set([
  "embed",
  "form",
  "iframe",
  "link",
  "meta",
  "object",
  "script",
  "style",
  "svg",
]);

function isSafeHref(url: string): boolean {
  const trimmed = url.trim().toLowerCase();
  return (
    trimmed.startsWith("https://") ||
    trimmed.startsWith("http://") ||
    trimmed.startsWith("mailto:") ||
    trimmed.startsWith("#")
  );
}

function isSafeImageSrc(src: string): boolean {
  const trimmed = src.trim().toLowerCase();
  return trimmed.startsWith("data:image/");
}

function sanitizeHtmlNode(node: Node, doc: Document): void {
  const children = Array.from(node.childNodes);
  for (const child of children) {
    if (child.nodeType === Node.COMMENT_NODE) {
      node.removeChild(child);
      continue;
    }
    if (child.nodeType !== Node.ELEMENT_NODE) {
      continue;
    }

    const el = child as Element;
    const tag = el.tagName.toLowerCase();

    if (DROP_WITH_CONTENT_TAGS.has(tag)) {
      node.removeChild(el);
      continue;
    }

    if (!ALLOWED_TAGS.has(tag)) {
      sanitizeHtmlNode(el, doc);
      const frag = doc.createDocumentFragment();
      while (el.firstChild) {
        frag.appendChild(el.firstChild);
      }
      node.replaceChild(frag, el);
      continue;
    }

    for (const attr of Array.from(el.attributes)) {
      const name = attr.name.toLowerCase();
      if (name.startsWith("on")) {
        el.removeAttribute(attr.name);
        continue;
      }

      if (tag === "a" && name === "href") {
        if (!isSafeHref(attr.value)) {
          el.removeAttribute(attr.name);
        } else if (!attr.value.trim().startsWith("#")) {
          el.setAttribute("target", "_blank");
          el.setAttribute("rel", "noopener noreferrer");
        }
        continue;
      }

      if (tag === "img" && (name === "src" || name === "alt")) {
        if (name === "src" && !isSafeImageSrc(attr.value)) {
          el.removeAttribute(attr.name);
        }
        continue;
      }

      if ((tag === "td" || tag === "th") && (name === "colspan" || name === "rowspan")) {
        continue;
      }

      if (tag === "a" && (name === "target" || name === "rel")) {
        continue;
      }

      el.removeAttribute(attr.name);
    }

    sanitizeHtmlNode(el, doc);
  }
}

export function sanitizeDocxHtml(rawHtml: string): string {
  const parser = new DOMParser();
  const doc = parser.parseFromString(rawHtml, "text/html");
  sanitizeHtmlNode(doc.body, doc);
  return doc.body.innerHTML;
}

type NodeBufferLike = { from: (data: Uint8Array) => unknown };

function readBlobAsArrayBuffer(blob: Blob): Promise<ArrayBuffer> {
  if (typeof blob.arrayBuffer === "function") {
    return blob.arrayBuffer();
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (reader.result instanceof ArrayBuffer) {
        resolve(reader.result);
      } else {
        reject(new Error("Failed to read document blob."));
      }
    };
    reader.onerror = () => reject(reader.error ?? new Error("Failed to read document blob."));
    reader.readAsArrayBuffer(blob);
  });
}

export async function renderDocxToSanitizedHtml(blob: Blob): Promise<string> {
  const arrayBuffer = await readBlobAsArrayBuffer(blob);
  const nodeBuffer = (globalThis as { Buffer?: NodeBufferLike }).Buffer;
  const input = nodeBuffer
    ? ({
        arrayBuffer,
        buffer: nodeBuffer.from(new Uint8Array(arrayBuffer)),
      } as unknown as Parameters<typeof mammoth.convertToHtml>[0])
    : { arrayBuffer };
  const result = await mammoth.convertToHtml(input);
  return sanitizeDocxHtml(result.value);
}
