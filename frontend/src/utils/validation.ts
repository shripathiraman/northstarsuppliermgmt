export const EMAIL_FORMAT_ERROR =
  "Please enter a valid email address (for example, name@company.com).";

const LOCAL_PART_RE = /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+$/;
const DOMAIN_LABEL_RE = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$/;
const TLD_RE = /^(?:[A-Za-z]{2,63}|xn--[A-Za-z0-9-]{2,59})$/;

/**
 * Validate a mandatory text/date input consistently across all forms.
 * Returns a user-facing error message or null when valid.
 */
export function validateRequiredField(
  value: string,
  label: string,
  options: { minLength?: number } = {},
): string | null {
  const trimmed = value.trim();
  if (!trimmed) {
    return `${label} is required.`;
  }
  if (options.minLength !== undefined && trimmed.length < options.minLength) {
    return `${label} must be at least ${options.minLength} characters.`;
  }
  return null;
}

/**
 * Build consistent border/focus classes for inputs with optional inline errors.
 */
export function getFieldInputClass(
  hasError: boolean,
  baseClass = "mt-1 h-9.5 w-full rounded-lg border px-3 text-sm focus:outline-2",
): string {
  return `${baseClass} ${
    hasError
      ? "border-[#b42318] focus:border-[#b42318] focus:outline-[#b42318]/25"
      : "border-[#d0d5dd] focus:border-[#1d4ed8] focus:outline-[#1d4ed8]/25"
  }`;
}

/**
 * Validate email syntax consistently across all frontend forms.
 * Returns a user-facing error message or null when valid.
 */
export function validateEmailFormat(
  value: string,
  options: { required?: boolean; label?: string } = {},
): string | null {
  const { required = false, label = "Email" } = options;
  const trimmed = value.trim();

  if (!trimmed) {
    return required ? `${label} is required.` : null;
  }
  if (trimmed.length > 254) {
    return "Email address must not exceed 254 characters.";
  }

  const atParts = trimmed.split("@");
  if (atParts.length !== 2) {
    return EMAIL_FORMAT_ERROR;
  }

  const [local, domain] = atParts;
  if (
    !local ||
    local.length > 64 ||
    local.startsWith(".") ||
    local.endsWith(".") ||
    local.includes("..") ||
    !LOCAL_PART_RE.test(local)
  ) {
    return EMAIL_FORMAT_ERROR;
  }

  if (!domain || !domain.includes(".") || domain.includes("..")) {
    return EMAIL_FORMAT_ERROR;
  }

  const domainLabels = domain.split(".");
  if (domainLabels.some((lbl) => !DOMAIN_LABEL_RE.test(lbl))) {
    return EMAIL_FORMAT_ERROR;
  }

  const tld = domainLabels[domainLabels.length - 1];
  if (!TLD_RE.test(tld)) {
    return EMAIL_FORMAT_ERROR;
  }

  return null;
}
