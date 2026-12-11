export interface CurrencyOption {
  code: string;
  name: string;
}

export const ISO_4217_CURRENCIES: readonly CurrencyOption[] = [
  { code: "EUR", name: "Euro" },
  { code: "USD", name: "US Dollar" },
  { code: "GBP", name: "British Pound" },
  { code: "CHF", name: "Swiss Franc" },
  { code: "JPY", name: "Japanese Yen" },
  { code: "CAD", name: "Canadian Dollar" },
  { code: "AUD", name: "Australian Dollar" },
  { code: "NZD", name: "New Zealand Dollar" },
  { code: "SEK", name: "Swedish Krona" },
  { code: "NOK", name: "Norwegian Krone" },
  { code: "DKK", name: "Danish Krone" },
  { code: "PLN", name: "Polish Zloty" },
  { code: "CZK", name: "Czech Koruna" },
  { code: "HUF", name: "Hungarian Forint" },
  { code: "RON", name: "Romanian Leu" },
  { code: "BGN", name: "Bulgarian Lev" },
  { code: "INR", name: "Indian Rupee" },
  { code: "SGD", name: "Singapore Dollar" },
  { code: "HKD", name: "Hong Kong Dollar" },
  { code: "CNY", name: "Chinese Yuan" },
  { code: "KRW", name: "South Korean Won" },
  { code: "BRL", name: "Brazilian Real" },
  { code: "MXN", name: "Mexican Peso" },
  { code: "ZAR", name: "South African Rand" },
  { code: "AED", name: "UAE Dirham" },
  { code: "SAR", name: "Saudi Riyal" },
  { code: "TRY", name: "Turkish Lira" },
  { code: "ILS", name: "Israeli New Shekel" },
];

const EXTRA_ISO_4217_CODES = [
  "AFN", "ALL", "AMD", "ANG", "AOA", "ARS", "AWG", "AZN", "BAM", "BBD", "BDT",
  "BHD", "BIF", "BMD", "BND", "BOB", "BOV", "BSD", "BTN", "BWP", "BYN", "BZD",
  "CDF", "CHE", "CHW", "CLF", "CLP", "COP", "COU", "CRC", "CUP", "CVE", "DJF",
  "DOP", "DZD", "EGP", "ERN", "ETB", "FJD", "FKP", "GEL", "GHS", "GIP", "GMD",
  "GNF", "GTQ", "GYD", "HNL", "HTG", "IDR", "IQD", "IRR", "ISK", "JMD", "JOD",
  "KES", "KGS", "KHR", "KMF", "KPW", "KWD", "KYD", "KZT", "LAK", "LBP", "LKR",
  "LRD", "LSL", "LYD", "MAD", "MDL", "MGA", "MKD", "MMK", "MNT", "MOP", "MRU",
  "MUR", "MVR", "MWK", "MXV", "MYR", "MZN", "NAD", "NGN", "NIO", "NPR", "OMR",
  "PAB", "PEN", "PGK", "PHP", "PKR", "PYG", "QAR", "RSD", "RUB", "RWF", "SBD",
  "SCR", "SDG", "SHP", "SLE", "SOS", "SRD", "SSP", "STN", "SVC", "SYP", "SZL",
  "THB", "TJS", "TMT", "TND", "TOP", "TTD", "TWD", "TZS", "UAH", "UGX", "USN",
  "UYI", "UYU", "UYW", "UZS", "VED", "VES", "VND", "VUV", "WST", "XAF", "XCD",
  "XCG", "XOF", "XPF", "YER", "ZMW", "ZWL",
];

const ISO_4217_SET = new Set([
  ...ISO_4217_CURRENCIES.map((c) => c.code),
  ...EXTRA_ISO_4217_CODES,
]);

export function isValidIso4217Currency(code: string): boolean {
  return ISO_4217_SET.has(code.trim().toUpperCase());
}

export const CURRENCY_SELECT_OPTIONS = [
  ...ISO_4217_CURRENCIES.map((c) => ({
    value: c.code,
    label: `${c.code} — ${c.name}`,
    searchText: `${c.code} ${c.name}`,
  })),
  ...EXTRA_ISO_4217_CODES.map((code) => ({
    value: code,
    label: code,
    searchText: code,
  })),
];
