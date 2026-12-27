import { useCallback, useEffect, useMemo, useState } from "react";
import Papa from "papaparse";
import {
  acceptImportBatch, createFinancialYear, getImportBatch,
  listFinancialYears, listImportBatches, rejectImportBatch, reconcileImportBatch, uploadImportBatch,
} from "./lib/lifecareApi.js";

const REPORTS = {
  sales_invoices: {
    label: "Sales invoices",
    required: ["invoice_number", "invoice_date", "customer_code", "total_amount", "outstanding_amount"],
    optional: ["customer_name", "due_date", "status"],
  },
  receipts: {
    label: "Customer receipts",
    required: ["receipt_number", "receipt_date", "customer_code", "amount"],
    optional: ["payment_mode", "reference"],
  },
  purchases: {
    label: "Purchase invoices",
    required: ["purchase_invoice_number", "invoice_date", "supplier_code", "total_amount"],
    optional: ["supplier_name", "due_date"],
  },
  inventory: {
    label: "Inventory snapshot",
    required: ["item_code", "item_name", "quantity", "unit", "rate", "as_of_date"],
    optional: ["stock_value"],
  },
};

const labelFor = (key) => key.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
const statusClass = (status) => status === "accepted" ? "bg-green-100 text-green-800"
  : status === "validated" ? "bg-blue-100 text-blue-800"
  : status === "failed" || status === "rejected" ? "bg-red-100 text-red-800"
  : "bg-amber-100 text-amber-800";

export default function LifeCareImportCenter({ dark, identity }) {
  const [years, setYears] = useState([]);
  const [batches, setBatches] = useState([]);
  const [reportType, setReportType] = useState("sales_invoices");
  const [financialYearId, setFinancialYearId] = useState("");
  const [file, setFile] = useState(null);
  const [headers, setHeaders] = useState([]);
  const [mapping, setMapping] = useState({});
  const [selectedBatch, setSelectedBatch] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [showOptional, setShowOptional] = useState(false);
  const [control, setControl] = useState({ row_count: "", total: "", note: "" });
  const owner = identity?.role === "owner";
  const schema = REPORTS[reportType];
  const bg = dark ? "bg-slate-800 border-slate-700" : "bg-white border-slate-200";
  const muted = dark ? "text-slate-400" : "text-slate-500";
  const input = `w-full rounded-lg border px-3 py-2 text-sm outline-none focus:border-blue-500 ${dark ? "bg-slate-900 border-slate-700 text-white" : "bg-white border-slate-300 text-slate-800"}`;

  const load = useCallback(async () => {
    const [fyRows, importRows] = await Promise.all([listFinancialYears(), listImportBatches()]);
    setYears(fyRows);
    setBatches(importRows);
    setFinancialYearId((current) => current || fyRows.find((item) => !item.is_closed)?.id || "");
  }, []);

  useEffect(() => {
    load().catch((err) => setError(err.message || "Could not load import workspace."));
  }, [load]);

  const fields = useMemo(() => [
    ...schema.required.map((key) => ({ key, required: true })),
    ...(showOptional ? schema.optional.map((key) => ({ key, required: false })) : []),
  ], [schema, showOptional]);

  const chooseFile = (nextFile) => {
    setError("");
    setNotice("");
    setFile(null);
    setHeaders([]);
    setMapping({});
    if (!nextFile) return;
    if (!nextFile.name.toLowerCase().endsWith(".csv")) {
      setError("Select a CSV export.");
      return;
    }
    if (nextFile.size > 8 * 1024 * 1024) {
      setError("The server accepts CSV files up to 8 MiB.");
      return;
    }
    Papa.parse(nextFile, {
      header: true,
      preview: 1,
      skipEmptyLines: true,
      complete: ({ meta, errors }) => {
        if (errors.length || !meta.fields?.length) {
          setError("Could not read the CSV header. Check the file encoding and delimiter.");
          return;
        }
        setFile(nextFile);
        setHeaders(meta.fields);
      },
      error: () => setError("Could not read the selected CSV file."),
    });
  };

  const updateMapping = (field, header) => {
    setMapping((current) => {
      const next = { ...current };
      if (header) next[field] = header;
      else delete next[field];
      return next;
    });
  };

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    setNotice("");
    if (!file || !financialYearId) {
      setError("Select a financial year and a CSV file.");
      return;
    }
    const missing = schema.required.filter((field) => !mapping[field]);
    if (missing.length) {
      setError(`Map all required columns: ${missing.map(labelFor).join(", ")}.`);
      return;
    }
    setBusy(true);
    try {
      const form = new FormData();
      form.append("report_type", reportType);
      form.append("financial_year_id", financialYearId);
      form.append("column_mapping", JSON.stringify(mapping));
      form.append("file", file);
      const result = await uploadImportBatch(form);
      setNotice(result.status === "validated"
        ? `Validated ${result.row_count.toLocaleString("en-IN")} rows. Awaiting owner acceptance.`
        : "The file failed validation. No normalized rows were stored.");
      setSelectedBatch(await getImportBatch(result.id));
      setControl({ row_count: "", total: "", note: "" });
      setFile(null);
      setHeaders([]);
      setMapping({});
      await load();
    } catch (err) {
      setError(err.message || "Upload failed.");
    } finally {
      setBusy(false);
    }
  };

  const decide = async (batchId, decision) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = decision === "accept"
        ? await acceptImportBatch(batchId)
        : await rejectImportBatch(batchId);
      setNotice(decision === "accept"
        ? "Batch accepted for reconciliation. It will not appear in financial reports until the owner matches its Tally control totals."
        : "Batch rejected. Its normalized preview rows have been discarded.");
      setSelectedBatch(await getImportBatch(result.id));
      setControl({ row_count: "", total: "", note: "" });
      await load();
    } catch (err) {
      setError(err.message || "Could not record the decision.");
    } finally {
      setBusy(false);
    }
  };

  const reconcile = async () => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await reconcileImportBatch(selectedBatch.id, control.row_count, control.total, control.note);
      setSelectedBatch(await getImportBatch(result.id));
      setNotice(result.reconciliation_status === "matched"
        ? `Tally control totals matched. ${result.promoted_count} canonical reporting rows are now available to reports.`
        : "Control totals do not match. Nothing from this batch was promoted to financial reports. Verify the Tally control totals and retry.");
      await load();
    } catch (err) {
      setError(err.message || "Could not reconcile this import.");
    } finally {
      setBusy(false);
    }
  };

  const createCurrentFinancialYear = async () => {
    setBusy(true);
    setError("");
    try {
      const now = new Date();
      const startYear = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
      const label = `${startYear}-${String((startYear + 1) % 100).padStart(2, "0")}`;
      await createFinancialYear(label);
      setNotice(`Financial year ${label} created.`);
      await load();
    } catch (err) {
      setError(err.message || "Could not create financial year.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <header>
        <h2 className={`text-lg font-semibold ${dark ? "text-white" : "text-slate-900"}`}>Secure Tally import workspace</h2>
        <p className={`mt-1 text-sm ${muted}`}>Upload → map exact headers → validate → owner acceptance. The original CSV is handled as temporary request data and is not retained as a durable file. Only mapped normalized fields are retained for accepted batches.</p>
      </header>

      <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
        <strong>Testing data only:</strong> do not upload real LifeCare customer, employee, phone or financial records until production database encryption, key management, backups and access controls are configured and verified.
      </div>

      <section className={`rounded-xl border p-4 ${bg}`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className={`font-semibold ${dark ? "text-white" : "text-slate-900"}`}>Financial year</h3>
            <p className={`text-xs mt-1 ${muted}`}>India financial year: 1 April to 31 March.</p>
          </div>
          {owner && <button type="button" disabled={busy} onClick={createCurrentFinancialYear} className="rounded-lg border border-blue-300 px-3 py-2 text-xs font-semibold text-blue-700">Create current FY</button>}
        </div>
        <select className={`${input} mt-3 max-w-sm`} value={financialYearId} onChange={(e) => setFinancialYearId(e.target.value)}>
          <option value="">Select financial year</option>
          {years.map((year) => <option key={year.id} value={year.id}>{year.label}{year.is_closed ? " · Closed" : ""}</option>)}
        </select>
        {years.length === 0 && <p className={`mt-2 text-xs ${muted}`}>Create a financial year before uploading a report.</p>}
      </section>

      <section className={`rounded-xl border p-4 ${bg}`}>
        <h3 className={`font-semibold ${dark ? "text-white" : "text-slate-900"}`}>Prepare a CSV import</h3>
        <form onSubmit={submit} className="mt-4 space-y-4">
          <div className="grid gap-3 md:grid-cols-2">
            <label className="text-sm">
              <span className={`mb-1 block ${muted}`}>Report type</span>
              <select className={input} value={reportType} onChange={(e) => { setReportType(e.target.value); setMapping({}); setFile(null); setHeaders([]); }}>
                {Object.entries(REPORTS).map(([key, value]) => <option key={key} value={key}>{value.label}</option>)}
              </select>
            </label>
            <label className="text-sm">
              <span className={`mb-1 block ${muted}`}>CSV file</span>
              <input className={input} type="file" accept=".csv,text/csv" onChange={(e) => chooseFile(e.target.files?.[0])} />
            </label>
          </div>

          {file && (
            <div className="space-y-3">
              <div className={`rounded-lg p-3 text-sm ${dark ? "bg-slate-900 text-slate-200" : "bg-slate-50 text-slate-700"}`}>
                <strong>{file.name}</strong> · {(file.size / 1024).toFixed(1)} KiB · {headers.length} headers detected
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className={`text-sm font-semibold ${dark ? "text-white" : "text-slate-800"}`}>Map source columns explicitly</h4>
                <button type="button" onClick={() => setShowOptional((value) => !value)} className="text-xs font-semibold text-blue-600">{showOptional ? "Hide optional fields" : "Show optional fields"}</button>
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                {fields.map(({ key, required }) => (
                  <label key={key} className="text-sm">
                    <span className={`mb-1 block ${muted}`}>{labelFor(key)} {required ? <span className="text-red-500">*</span> : "(optional)"}</span>
                    <select className={input} value={mapping[key] || ""} onChange={(e) => updateMapping(key, e.target.value)}>
                      <option value="">Choose exact CSV header</option>
                      {headers.map((header) => <option key={header} value={header}>{header}</option>)}
                    </select>
                  </label>
                ))}
              </div>
              <button disabled={busy || !financialYearId} className="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{busy ? "Validating…" : "Upload and validate CSV"}</button>
            </div>
          )}
        </form>
      </section>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {notice && <div className="rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-800">{notice}</div>}

      {selectedBatch && (
        <section className={`rounded-xl border p-4 ${bg}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className={`font-semibold ${dark ? "text-white" : "text-slate-900"}`}>Import validation result</h3>
            <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${statusClass(selectedBatch.status)}`}>{selectedBatch.status}</span>
          </div>
          <p className={`mt-2 text-xs ${muted}`}>{selectedBatch.source_filename} · {selectedBatch.row_count} rows · SHA-256 {selectedBatch.file_sha256}</p>
          <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
            <div><p className={`text-xs ${muted}`}>Valid rows</p><p className={`text-xl font-bold ${dark ? "text-white" : "text-slate-900"}`}>{selectedBatch.validation_summary?.valid_rows ?? 0}</p></div>
            <div><p className={`text-xs ${muted}`}>Errors</p><p className={`text-xl font-bold ${dark ? "text-white" : "text-slate-900"}`}>{selectedBatch.validation_summary?.error_count ?? 0}</p></div>
            <div><p className={`text-xs ${muted}`}>Mapped fields</p><p className={`text-xl font-bold ${dark ? "text-white" : "text-slate-900"}`}>{selectedBatch.validation_summary?.mapped_fields?.length ?? 0}</p></div>
            <div><p className={`text-xs ${muted}`}>Accepted</p><p className={`text-xl font-bold ${dark ? "text-white" : "text-slate-900"}`}>{selectedBatch.accepted_at ? new Date(selectedBatch.accepted_at).toLocaleString("en-IN") : "—"}</p></div>
          </div>
          {selectedBatch.validation_summary?.errors?.length > 0 && (
            <div className="mt-3 max-h-52 overflow-auto rounded-lg bg-red-50 p-3 text-xs text-red-800">
              {selectedBatch.validation_summary.errors.map((item, index) => <p key={index}>Row {item.row} · {labelFor(item.field)} · {item.code}</p>)}
              {selectedBatch.validation_summary.errors_truncated && <p className="mt-2 font-semibold">Additional errors were omitted from this preview.</p>}
            </div>
          )}
          {selectedBatch.preview_rows?.length > 0 && (
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-xs">
                <thead><tr className={dark ? "text-slate-400" : "text-slate-500"}><th className="px-2 py-2 text-left">Source row</th>{Object.keys(selectedBatch.preview_rows[0].data).map((key) => <th key={key} className="px-2 py-2 text-left">{labelFor(key)}</th>)}</tr></thead>
                <tbody>{selectedBatch.preview_rows.slice(0, 8).map((row) => <tr key={row.source_row_number} className="border-t border-slate-200/50"><td className="px-2 py-2">{row.source_row_number}</td>{Object.values(row.data).map((value, index) => <td key={index} className="px-2 py-2">{value}</td>)}</tr>)}</tbody>
              </table>
            </div>
          )}
          {owner && (selectedBatch.status === "validated" || (selectedBatch.status === "accepted" && selectedBatch.reconciliation_status !== "matched")) && (
            <div className="mt-4 flex flex-wrap gap-2">
              {selectedBatch.status === "validated" && <button disabled={busy} onClick={() => decide(selectedBatch.id, "accept")} className="rounded-lg bg-green-600 px-4 py-2 text-sm font-semibold text-white">Accept for reconciliation</button>}
              <button disabled={busy} onClick={() => decide(selectedBatch.id, "reject")} className="rounded-lg border border-red-300 px-4 py-2 text-sm font-semibold text-red-700">Reject and discard rows</button>
            </div>
          )}
          {selectedBatch.status === "accepted" && (
            <div className="mt-4 space-y-3 rounded-lg border border-amber-200 bg-amber-50 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <strong className="text-sm text-amber-900">Tally control-total reconciliation</strong>
                <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${selectedBatch.reconciliation_status === "matched" ? "bg-green-100 text-green-800" : selectedBatch.reconciliation_status === "mismatch" ? "bg-red-100 text-red-800" : "bg-amber-100 text-amber-800"}`}>{selectedBatch.reconciliation_status || "pending"}</span>
              </div>
              {selectedBatch.reconciliation_summary?.imported_total && (
                <p className="text-xs text-amber-900">Imported total: ₹{selectedBatch.reconciliation_summary.imported_total} · Control total: ₹{selectedBatch.reconciliation_summary.control_total} · Imported rows: {selectedBatch.reconciliation_summary.imported_row_count} · Control rows: {selectedBatch.reconciliation_summary.control_row_count}</p>
              )}
              {selectedBatch.reconciliation_status !== "matched" && owner && (
                <>
                  <p className="text-xs text-amber-900">Enter the data-row count (excluding the header) and matching Tally control total: invoice total for sales/purchases, receipt amount for receipts, or stock value for inventory. Both must match before facts appear in reports.</p>
                  <div className="grid gap-2 md:grid-cols-3">
                    <input className={input} type="number" min="0" max="10000" step="1" placeholder="Tally row count" value={control.row_count} onChange={(e) => setControl({ ...control, row_count: e.target.value })} />
                    <input className={input} type="number" min="0" step="0.01" placeholder="Tally control total (₹)" value={control.total} onChange={(e) => setControl({ ...control, total: e.target.value })} />
                    <input className={input} maxLength={500} placeholder="Reconciliation note (optional)" value={control.note} onChange={(e) => setControl({ ...control, note: e.target.value })} />
                  </div>
                  <button type="button" disabled={busy || control.row_count === "" || !control.total} onClick={reconcile} className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{busy ? "Checking…" : "Compare with Tally and publish"}</button>
                </>
              )}
              {selectedBatch.reconciliation_status === "matched" && <p className="text-xs text-green-800">Control totals matched. This batch is now available to the read-only financial reports. No ledger entry was posted.</p>}
            </div>
          )}
        </section>
      )}

      <section className={`rounded-xl border p-4 ${bg}`}>
        <h3 className={`font-semibold ${dark ? "text-white" : "text-slate-900"}`}>Recent import batches</h3>
        <div className="mt-3 divide-y divide-slate-200/50">
          {batches.length === 0 ? <p className={`py-3 text-sm ${muted}`}>No server-side imports yet.</p> : batches.map((batch) => (
            <button type="button" key={batch.id} onClick={async () => { try { setSelectedBatch(await getImportBatch(batch.id)); setControl({ row_count: "", total: "", note: "" }); setError(""); } catch (err) { setError(err.message); } }} className="flex w-full flex-wrap items-center justify-between gap-3 py-3 text-left">
              <span><strong className={`block text-sm ${dark ? "text-slate-100" : "text-slate-800"}`}>{batch.source_filename}</strong><span className={`text-xs ${muted}`}>{REPORTS[batch.report_type]?.label || batch.report_type} · {batch.row_count} rows · reconciliation {batch.reconciliation_status || "pending"}</span></span>
              <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${statusClass(batch.status)}`}>{batch.status}</span>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
