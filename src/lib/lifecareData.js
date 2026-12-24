// Life Care BI: browser-side Tally export import utilities.
// TallyPrime remains the accounting source of truth. Imported data is stored
// only in this browser profile until a secured backend persistence layer exists.

export const LIFECARE_STORAGE_KEY = "lifecare-bi-imports-v1";

export const DATASETS = [
  { key: "sales", label: "Sales Register", description: "Voucher-level sales export" },
  { key: "inventory", label: "Stock Summary", description: "Stock item closing balances" },
  { key: "customers", label: "Party Ledgers", description: "Customer ledger / party master export" },
  { key: "payments", label: "Bills Receivable", description: "Customer outstanding bills" },
];

export function normalizeHeader(value) {
  return String(value ?? "")
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

export function parseAmount(value) {
  if (value == null || value === "") return 0;
  const cleaned = String(value).replace(/[₹,\s]/g, "").replace(/\b(Cr|Dr)\b/gi, "");
  const number = Number(cleaned);
  return Number.isFinite(number) ? number : 0;
}

function findValue(row, aliases) {
  for (const alias of aliases) {
    const entry = Object.entries(row).find(([header]) => normalizeHeader(header) === alias);
    if (entry) return entry[1];
  }
  for (const alias of aliases) {
    const entry = Object.entries(row).find(([header]) => normalizeHeader(header).includes(alias));
    if (entry) return entry[1];
  }
  return "";
}
function findNonZeroAmount(row, aliases) {
  let fallback = "";
  for (const alias of aliases) {
    const entry = Object.entries(row).find(([header]) => normalizeHeader(header) === alias);
    if (entry) {
      if (fallback === "") fallback = entry[1];
      if (parseAmount(entry[1]) !== 0) return entry[1];
    }
  }
  for (const alias of aliases) {
    const entry = Object.entries(row).find(([header]) => normalizeHeader(header).includes(alias));
    if (entry) {
      if (fallback === "") fallback = entry[1];
      if (parseAmount(entry[1]) !== 0) return entry[1];
    }
  }
  return fallback;
}

export function normalizeTallyRows(dataset, rows) {
  return rows.map((source) => ({
    ...source,
    _date: String(findValue(source, ["date", "voucher_date"]) ?? ""),
    _customer: String(findValue(source, ["party", "customer", "ledger", "particular"]) ?? ""),
    _product: String(findValue(source, ["stock_item", "item_name", "product", "item"]) ?? ""),
    _voucher: String(findValue(source, ["voucher_no", "voucher_number", "vch_no", "reference"]) ?? ""),
    _quantity: parseAmount(findValue(source, ["quantity", "qty", "closing_balance_qty"])),
    _rate: parseAmount(findValue(source, ["rate", "price"])),
    _amount: parseAmount(findNonZeroAmount(source,
      dataset === "sales"
        ? ["amount", "sales_amount", "credit_amount", "debit_amount", "credit", "debit", "sales", "value"]
        : dataset === "inventory"
          ? ["closing_balance_value", "closing_value", "value", "amount"]
          : ["amount", "balance", "outstanding", "value"]
    )),
    _balance: parseAmount(findValue(source, ["outstanding", "balance", "closing_balance"])),
    _dataset: dataset,
  }));
}

export function readLifeCareImports() {
  try {
    return JSON.parse(localStorage.getItem(LIFECARE_STORAGE_KEY) || "{}");
  } catch {
    return {};
  }
}

export function saveLifeCareImport(dataset, rows, fileName) {
  const current = readLifeCareImports();
  const normalizedRows = normalizeTallyRows(dataset, rows);
  const next = {
    ...current,
    [dataset]: {
      fileName,
      importedAt: new Date().toISOString(),
      rowCount: rows.length,
      rows: normalizedRows,
    },
  };
  localStorage.setItem(LIFECARE_STORAGE_KEY, JSON.stringify(next));
  return next[dataset];
}

export function getLifeCareSummary(imports = readLifeCareImports()) {
  const sales = imports.sales?.rows ?? [];
  const inventory = imports.inventory?.rows ?? [];
  const customers = imports.customers?.rows ?? [];
  const payments = imports.payments?.rows ?? [];
  const totalSales = sales.reduce((sum, row) => sum + row._amount, 0);
  const outstanding = payments.reduce((sum, row) => sum + (row._balance || row._amount), 0);
  const productSales = new Map();
  const customerSales = new Map();
  for (const row of sales) {
    if (row._product) productSales.set(row._product, (productSales.get(row._product) || 0) + row._amount);
    if (row._customer) customerSales.set(row._customer, (customerSales.get(row._customer) || 0) + row._amount);
  }
  return {
    totalSales,
    outstanding,
    salesRows: sales.length,
    inventoryRows: inventory.length,
    customerRows: customers.length,
    receivableRows: payments.length,
    topProducts: [...productSales].map(([name, revenue]) => ({ name, revenue })).sort((a, b) => b.revenue - a.revenue).slice(0, 10),
    topCustomers: [...customerSales].map(([name, revenue]) => ({ name, revenue })).sort((a, b) => b.revenue - a.revenue).slice(0, 10),
    source: "TallyPrime exports imported in this browser",
  };
}
