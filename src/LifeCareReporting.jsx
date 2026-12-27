import { useCallback, useEffect, useState } from "react";
import { getInventoryReport, getReceivablesReport, getReportsOverview, getSalesReport, listFinancialYears } from "./lib/lifecareApi.js";

const money = (v) => `₹${Number(v || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const panel = "rounded-xl border border-slate-200 bg-white p-4";
const muted = "text-xs text-slate-500";
const metric = "mt-1 text-2xl font-semibold text-slate-900";

function useReport(fetcher) {
  const [years, setYears] = useState([]);
  const [yearId, setYearId] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async (id = yearId) => {
    setLoading(true); setError("");
    try {
      let available = years;
      if (!available.length) {
        available = await listFinancialYears();
        setYears(available);
        id = id || available.find((x) => !x.is_closed)?.id || available[0]?.id || "";
        setYearId(id);
      }
      if (!id) { setData(null); return; }
      setData(await fetcher(id));
    } catch (e) { setError(e.message || "Could not load accepted financial data."); }
    finally { setLoading(false); }
  }, [fetcher, yearId, years]);
  useEffect(() => { load(); }, [load]);
  const changeYear = async (id) => { setYearId(id); await load(id); };
  return { years, yearId, data, loading, error, changeYear, reload: load };
}

function Header({ title, subtitle, report }) {
  return <header className="flex flex-wrap items-end justify-between gap-3">
    <div><h2 className="text-xl font-semibold text-slate-900">{title}</h2><p className="mt-1 text-sm text-slate-500">{subtitle}</p></div>
    <select className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" value={report.yearId} onChange={(e) => report.changeYear(e.target.value)}>
      <option value="">Select financial year</option>
      {report.years.map((year) => <option key={year.id} value={year.id}>{year.label}{year.is_closed ? " · Closed" : ""}</option>)}
    </select>
  </header>;
}

function State({ report, hasData, children }) {
  if (report.loading) return <div className={panel + " text-sm text-slate-500"}>Loading accepted financial data…</div>;
  if (report.error) return <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{report.error}</div>;
  if (!hasData) return <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">No owner-reconciled data for this financial year. Upload a synthetic Tally CSV, map its exact columns, validate it and have the owner accept it before figures appear.</div>;
  return children;
}

function Metric({ title, value, note }) {
  return <div className={panel}><p className={muted}>{title}</p><p className={metric}>{value}</p>{note && <p className={muted}>{note}</p>}</div>;
}

export function LifeCareReportingDashboard({ onNavigate }) {
  const fetcher = useCallback((id) => getReportsOverview(id), []);
  const report = useReport(fetcher);
  const d = report.data;
  const hasData = d && Object.values(d.data_sources || {}).some((n) => n > 0);
  return <div className="space-y-5">
    <Header title="LifeCare business overview" subtitle="Owner-reconciled, normalized Tally imports. TallyPrime remains the accounting source of truth." report={report} />
    <State report={report} hasData={hasData}>{d && <>
      <div className="rounded-xl border border-blue-200 bg-blue-50 p-3 text-sm text-blue-900">Reconciled reporting data only. Reconcile every total with Tally before decisions. No ledger entries are posted back to Tally.
        {d.last_imported_at && <span className="block mt-1 text-xs">Latest accepted update: {new Date(d.last_imported_at).toLocaleString("en-IN")}</span>}
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <Metric title="Sales invoiced" value={money(d.sales_total)} note={`${d.sales_invoice_count} invoices`} />
        <Metric title="Outstanding receivables" value={money(d.outstanding_total)} note={`${d.overdue_invoice_count} overdue invoices`} />
        <Metric title="Customer receipts" value={money(d.receipts_total)} note={`${d.receipt_count} receipts`} />
        <Metric title="Purchases" value={money(d.purchases_total)} note={`${d.purchase_invoice_count} purchase invoices`} />
        <Metric title="Latest inventory value" value={money(d.inventory_value)} note={`${d.inventory_item_count} items`} />
        <Metric title="Unique customers" value={d.unique_customers.toLocaleString("en-IN")} note="Distinct customer codes in invoices" />
      </div>
      <section className={panel}><h3 className="mb-3 font-semibold text-slate-900">Monthly sales</h3>
        {d.sales_by_month.length ? <table className="w-full text-sm"><tbody>{d.sales_by_month.map((x) => <tr key={x.month} className="border-b border-slate-100"><td className="py-2">{x.month}</td><td className="py-2 text-right font-semibold">{money(x.sales)}</td></tr>)}</tbody></table> : <p className={muted}>No sales invoices accepted for this period.</p>}
      </section>
      <div className="flex flex-wrap gap-2">
        <button onClick={() => onNavigate?.("upload")} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white">Import report</button>
        <button onClick={() => onNavigate?.("customers")} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700">Customer directory</button>
        <button onClick={() => onNavigate?.("staff")} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700">Team and expenses</button>
      </div>
    </>}</State>
  </div>;
}

export function SalesAnalyticsPage() {
  const fetcher = useCallback((id) => getSalesReport(id), []);
  const report = useReport(fetcher); const d = report.data;
  return <div className="space-y-5"><Header title="Sales intelligence" subtitle="Latest accepted version per invoice number." report={report} />
    <State report={report} hasData={d?.invoice_count > 0}>{d && <>
      <div className="grid gap-3 sm:grid-cols-2"><Metric title="Sales total" value={money(d.sales_total)} /><Metric title="Invoices" value={d.invoice_count} /></div>
      <section className={panel}><h3 className="mb-3 font-semibold">Invoice register</h3><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b text-left text-xs text-slate-500"><th className="py-2">Invoice</th><th>Date</th><th>Customer</th><th className="text-right">Total</th><th className="text-right">Outstanding</th></tr></thead><tbody>{d.rows.map((r) => <tr key={r.invoice_number} className="border-b border-slate-50"><td className="py-2">{r.invoice_number}</td><td>{r.invoice_date}</td><td>{r.customer_name || r.customer_code}</td><td className="text-right">{money(r.total_amount)}</td><td className="text-right">{money(r.outstanding_amount)}</td></tr>)}</tbody></table></div></section>
      <section className={panel}><h3 className="mb-3 font-semibold">Top customers</h3>{d.top_customers.map((r) => <div key={r.customer_code} className="flex justify-between border-b border-slate-50 py-2 text-sm"><span>{r.customer_name}</span><strong>{money(r.sales)}</strong></div>)}</section>
    </>}</State>
  </div>;
}

export function PaymentsPage() {
  const fetcher = useCallback((id) => getReceivablesReport(id), []);
  const report = useReport(fetcher); const d = report.data;
  const [copied, setCopied] = useState("");
  const copyDraft = async (r) => {
    const message = `Dear ${r.customer_name || r.customer_code}, reminder for invoice ${r.invoice_number}: outstanding ${money(r.outstanding_amount)}. Kindly confirm the expected payment date. — Life Care Medical Agency.`;
    try { await navigator.clipboard.writeText(message); setCopied(r.invoice_number); } catch { setCopied("Clipboard unavailable"); }
  };
  return <div className="space-y-5"><Header title="Receivables and collections" subtitle="Open balances from accepted sales invoices. Verify terms in Tally before contacting customers." report={report} />
    <State report={report} hasData={d?.open_invoice_count > 0}>{d && <>
      <div className="grid gap-3 sm:grid-cols-2"><Metric title="Open receivables" value={money(d.outstanding_total)} /><Metric title="Open invoices" value={d.open_invoice_count} /></div>
      <section className={panel}><h3 className="mb-3 font-semibold">Follow-up queue</h3><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b text-left text-xs text-slate-500"><th className="py-2">Customer</th><th>Invoice</th><th>Due date</th><th className="text-right">Outstanding</th><th className="text-right">Action</th></tr></thead><tbody>{d.rows.map((r) => <tr key={r.invoice_number} className="border-b border-slate-50"><td className="py-2">{r.customer_name || r.customer_code}</td><td>{r.invoice_number}</td><td>{r.due_date || "Not mapped"}</td><td className="text-right">{money(r.outstanding_amount)}</td><td className="text-right"><button onClick={() => copyDraft(r)} className="rounded bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white">Copy draft</button></td></tr>)}</tbody></table></div>{copied && <p className="mt-3 text-xs text-slate-500">{copied === "Clipboard unavailable" ? copied : `Reminder draft copied for invoice ${copied}; it has not been sent.`}</p>}</section>
    </>}</State>
  </div>;
}

export function InventoryPage() {
  const fetcher = useCallback((id) => getInventoryReport(id), []);
  const report = useReport(fetcher); const d = report.data;
  return <div className="space-y-5"><Header title="Inventory intelligence" subtitle="Latest accepted dated inventory snapshot. Reorder thresholds are not guessed." report={report} />
    <State report={report} hasData={d?.item_count > 0}>{d && <>
      <div className="grid gap-3 sm:grid-cols-3"><Metric title="Snapshot date" value={d.as_of_date} /><Metric title="Items" value={d.item_count} /><Metric title="Inventory value" value={money(d.inventory_value)} /></div>
      <section className={panel}><h3 className="mb-3 font-semibold">Stock balances</h3><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b text-left text-xs text-slate-500"><th className="py-2">Item</th><th>Code</th><th className="text-right">Quantity</th><th className="text-right">Rate</th><th className="text-right">Value</th></tr></thead><tbody>{d.rows.map((r) => <tr key={r.item_code} className="border-b border-slate-50"><td className="py-2">{r.item_name}</td><td>{r.item_code}</td><td className="text-right">{r.quantity} {r.unit}</td><td className="text-right">{money(r.rate)}</td><td className="text-right">{money(r.stock_value)}</td></tr>)}</tbody></table></div></section>
    </>}</State>
  </div>;
}
