import { useMemo, useState } from 'react';
import { readLifeCareImports, getLifeCareSummary } from './lib/lifecareData.js';

const money = (value) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(Number(value || 0));
const panel = 'rounded-2xl border border-slate-200 bg-white p-5 shadow-sm';
const th = 'px-3 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500';
const td = 'px-3 py-3 text-sm text-slate-700';

function useImports() {
  const [version, setVersion] = useState(0);
  const imports = useMemo(() => readLifeCareImports(), [version]);
  const refresh = () => setVersion((v) => v + 1);
  return { imports, refresh };
}

export function CustomersPage() {
  const { imports } = useImports();
  const sales = imports.sales?.rows || [];
  const customers = imports.customers?.rows || [];
  const summary = new Map();
  sales.forEach((row) => {
    const name = row._customer?.trim();
    if (!name) return;
    const current = summary.get(name) || { name, sales: 0, invoices: 0, lastDate: '' };
    current.sales += row._amount || 0;
    current.invoices += 1;
    if (row._date && row._date > current.lastDate) current.lastDate = row._date;
    summary.set(name, current);
  });
  const rows = [...summary.values()].sort((a, b) => b.sales - a.sales);
  const total = rows.reduce((sum, row) => sum + row.sales, 0);
  const importedAt = imports.sales?.importedAt ? new Date(imports.sales.importedAt).toLocaleString() : 'Not imported';
  return <div className='space-y-5'>
    <div><h2 className='text-xl font-semibold text-slate-900'>Customer intelligence</h2><p className='mt-1 text-sm text-slate-500'>Customer concentration and purchase activity from imported Tally sales vouchers.</p></div>
    <div className='grid gap-4 sm:grid-cols-3'>
      <div className={panel}><p className='text-xs text-slate-500'>Customers found in sales</p><p className='mt-2 text-2xl font-semibold'>{rows.length.toLocaleString('en-IN')}</p></div>
      <div className={panel}><p className='text-xs text-slate-500'>Sales represented</p><p className='mt-2 text-2xl font-semibold'>{money(total)}</p></div>
      <div className={panel}><p className='text-xs text-slate-500'>Sales export imported</p><p className='mt-2 text-sm font-semibold'>{importedAt}</p></div>
    </div>
    <div className={panel}>
      <div className='mb-4 flex flex-wrap items-center justify-between gap-2'><div><h3 className='font-semibold text-slate-900'>Top customers by sales</h3><p className='text-xs text-slate-500'>Based on voucher rows; not a credit-risk score.</p></div><span className='rounded-full bg-blue-50 px-3 py-1 text-xs text-blue-700'>{customers.length ? `${customers.length} party rows also imported` : 'Party ledger not imported'}</span></div>
      {rows.length ? <div className='overflow-x-auto'><table className='w-full'><thead><tr><th className={th}>Customer / Party</th><th className={th}>Vouchers</th><th className={th}>Sales total</th><th className={th}>Last date</th></tr></thead><tbody>{rows.slice(0,100).map((row) => <tr key={row.name} className='border-t border-slate-100'><td className={`${td} font-medium`}>{row.name}</td><td className={td}>{row.invoices}</td><td className={`${td} font-semibold`}>{money(row.sales)}</td><td className={td}>{row.lastDate || '—'}</td></tr>)}</tbody></table></div> : <p className='rounded-xl bg-amber-50 p-4 text-sm text-amber-800'>No sales data imported yet. Upload a Tally Sales Register CSV in Upload Center to populate customer intelligence.</p>}
    </div>
  </div>;
}

export function PaymentsPage() {
  const { imports } = useImports();
  const rows = imports.payments?.rows || [];
  const [copied, setCopied] = useState('');
  const balance = (row) => row._balance || row._amount || 0;
  const total = rows.reduce((sum, row) => sum + balance(row), 0);
  const parties = new Map();
  rows.forEach((row) => { const name = row._customer || 'Unidentified party'; parties.set(name, (parties.get(name) || 0) + balance(row)); });
  const sorted = [...parties].sort((a, b) => b[1] - a[1]);
  const copyFollowUp = async (name, amount) => {
    const message = `Dear ${name}, this is a gentle reminder regarding the outstanding balance of ${money(amount)} in our account. Kindly confirm the expected payment date. Thank you — Life Care Medical Agency.`;
    try { await navigator.clipboard.writeText(message); setCopied(name); } catch { setCopied('Clipboard unavailable'); }
  };
  const importedAt = imports.payments?.importedAt ? new Date(imports.payments.importedAt).toLocaleString() : 'Not imported';
  return <div className='space-y-5'>
    <div><h2 className='text-xl font-semibold text-slate-900'>Receivables & collection follow-ups</h2><p className='mt-1 text-sm text-slate-500'>Outstanding figures from Tally Bills Receivable. Review and approve every customer communication.</p></div>
    <div className='grid gap-4 sm:grid-cols-3'>
      <div className={panel}><p className='text-xs text-slate-500'>Outstanding represented</p><p className='mt-2 text-2xl font-semibold'>{money(total)}</p></div>
      <div className={panel}><p className='text-xs text-slate-500'>Open bill rows</p><p className='mt-2 text-2xl font-semibold'>{rows.length.toLocaleString('en-IN')}</p></div>
      <div className={panel}><p className='text-xs text-slate-500'>Receivables export imported</p><p className='mt-2 text-sm font-semibold'>{importedAt}</p></div>
    </div>
    <div className={panel}>
      <div className='mb-4'><h3 className='font-semibold text-slate-900'>Customer follow-up queue</h3><p className='text-xs text-slate-500'>Grouped by party. Verify bill ageing and credit terms in Tally before contacting customers.</p></div>
      {sorted.length ? <div className='overflow-x-auto'><table className='w-full'><thead><tr><th className={th}>Customer / Party</th><th className={th}>Outstanding</th><th className={th}>Action</th></tr></thead><tbody>{sorted.map(([name, amount]) => <tr key={name} className='border-t border-slate-100'><td className={`${td} font-medium`}>{name}</td><td className={`${td} font-semibold`}>{money(amount)}</td><td className={td}><button onClick={() => copyFollowUp(name, amount)} className='rounded-lg bg-blue-600 px-3 py-2 text-xs font-medium text-white hover:bg-blue-700'>Copy reminder</button></td></tr>)}</tbody></table></div> : <p className='rounded-xl bg-amber-50 p-4 text-sm text-amber-800'>No receivables imported yet. Upload Tally Bills Receivable CSV in Upload Center.</p>}
      {copied && <p className='mt-3 text-xs text-emerald-700'>{copied === 'Clipboard unavailable' ? 'Clipboard access is unavailable in this browser.' : `Reminder draft copied for ${copied}. Review it before sending.`}</p>}
    </div>
  </div>;
}
export function SalesAnalyticsPage() {
  const { imports } = useImports();
  const rows = imports.sales?.rows || [];
  const total = rows.reduce((sum, row) => sum + (row._amount || 0), 0);
  const products = new Map();
  rows.forEach((row) => { if (row._product) products.set(row._product, (products.get(row._product) || 0) + (row._amount || 0)); });
  const topProducts = [...products].sort((a, b) => b[1] - a[1]).slice(0, 12);
  return <div className='space-y-5'>
    <div><h2 className='text-xl font-semibold text-slate-900'>Sales intelligence</h2><p className='mt-1 text-sm text-slate-500'>Sales figures derived from the imported Tally Sales Register. Reconcile the total with Tally before business use.</p></div>
    <div className='grid gap-4 sm:grid-cols-3'>
      <div className={panel}><p className='text-xs text-slate-500'>Imported sales amount</p><p className='mt-2 text-2xl font-semibold'>{money(total)}</p></div>
      <div className={panel}><p className='text-xs text-slate-500'>Imported rows</p><p className='mt-2 text-2xl font-semibold'>{rows.length.toLocaleString('en-IN')}</p></div>
      <div className={panel}><p className='text-xs text-slate-500'>Source file</p><p className='mt-2 break-all text-sm font-semibold'>{imports.sales?.fileName || 'Not imported'}</p></div>
    </div>
    <div className={panel}><h3 className='mb-3 font-semibold text-slate-900'>Product revenue ranking</h3>{topProducts.length ? <table className='w-full'><tbody>{topProducts.map(([name, value]) => <tr key={name} className='border-t border-slate-100'><td className={td}>{name}</td><td className={td + ' text-right font-semibold'}>{money(value)}</td></tr>)}</tbody></table> : <p className='text-sm text-slate-500'>Product-level data is not present in the imported file. Export voucher item details from Tally to enable this analysis.</p>}</div>
    <div className={panel}><h3 className='mb-3 font-semibold text-slate-900'>Imported sales rows</h3>{rows.length ? <div className='overflow-x-auto'><table className='w-full'><thead><tr><th className={th}>Date</th><th className={th}>Customer / Party</th><th className={th}>Product</th><th className={th}>Voucher</th><th className={th}>Amount</th></tr></thead><tbody>{rows.slice(0,100).map((row, i) => <tr key={i} className='border-t border-slate-100'><td className={td}>{row._date || '—'}</td><td className={td}>{row._customer || '—'}</td><td className={td}>{row._product || '—'}</td><td className={td}>{row._voucher || '—'}</td><td className={td}>{money(row._amount)}</td></tr>)}</tbody></table></div> : <p className='text-sm text-amber-800'>Import a Sales Register CSV to populate this page. No demo revenue is presented as actual Life Care data.</p>}</div>
  </div>;
}

export function InventoryPage() {
  const { imports } = useImports();
  const rows = imports.inventory?.rows || [];
  const units = rows.reduce((sum, row) => sum + (row._quantity || 0), 0);
  const value = rows.reduce((sum, row) => sum + (row._amount || 0), 0);
  return <div className='space-y-5'>
    <div><h2 className='text-xl font-semibold text-slate-900'>Inventory intelligence</h2><p className='mt-1 text-sm text-slate-500'>Stock quantities and values imported from Tally Stock Summary. Reorder thresholds are not guessed.</p></div>
    <div className='grid gap-4 sm:grid-cols-3'>
      <div className={panel}><p className='text-xs text-slate-500'>Stock item rows</p><p className='mt-2 text-2xl font-semibold'>{rows.length.toLocaleString('en-IN')}</p></div>
      <div className={panel}><p className='text-xs text-slate-500'>Quantity represented</p><p className='mt-2 text-2xl font-semibold'>{units.toLocaleString('en-IN')}</p></div>
      <div className={panel}><p className='text-xs text-slate-500'>Stock value represented</p><p className='mt-2 text-2xl font-semibold'>{money(value)}</p></div>
    </div>
    <div className={panel}><h3 className='mb-3 font-semibold text-slate-900'>Stock item balances</h3>{rows.length ? <div className='overflow-x-auto'><table className='w-full'><thead><tr><th className={th}>Stock item</th><th className={th}>Closing quantity</th><th className={th}>Closing value</th></tr></thead><tbody>{rows.slice(0,200).map((row, i) => <tr key={i} className='border-t border-slate-100'><td className={td}>{row._product || Object.values(row)[0] || '—'}</td><td className={td}>{row._quantity.toLocaleString('en-IN')}</td><td className={td}>{money(row._amount)}</td></tr>)}</tbody></table></div> : <p className='text-sm text-amber-800'>Import a Stock Summary CSV. Low-stock alerts require agreed minimum stock levels or replenishment lead times.</p>}</div>
  </div>;
}

export function LifeCareOverview() {
  const { imports } = useImports();
  const summary = getLifeCareSummary(imports);
  const sources = [
    ['Sales Register', imports.sales],
    ['Stock Summary', imports.inventory],
    ['Party Ledgers', imports.customers],
    ['Bills Receivable', imports.payments],
  ];
  return <section className='space-y-4 rounded-2xl border border-blue-100 bg-blue-50/60 p-5'>
    <div className='flex flex-wrap items-start justify-between gap-2'><div><h2 className='text-lg font-semibold text-slate-900'>Life Care — imported business data</h2><p className='text-sm text-slate-600'>Figures below come only from Tally exports imported in this browser.</p></div><span className='rounded-full bg-white px-3 py-1 text-xs font-medium text-blue-700'>TallyPrime source</span></div>
    <div className='grid gap-3 sm:grid-cols-2 xl:grid-cols-4'>
      <div className='rounded-xl bg-white p-4'><p className='text-xs text-slate-500'>Sales amount imported</p><p className='mt-1 text-xl font-semibold text-slate-900'>{money(summary.totalSales)}</p><p className='text-xs text-slate-500'>{summary.salesRows} rows</p></div>
      <div className='rounded-xl bg-white p-4'><p className='text-xs text-slate-500'>Receivables represented</p><p className='mt-1 text-xl font-semibold text-slate-900'>{money(summary.outstanding)}</p><p className='text-xs text-slate-500'>{summary.receivableRows} rows</p></div>
      <div className='rounded-xl bg-white p-4'><p className='text-xs text-slate-500'>Stock item rows</p><p className='mt-1 text-xl font-semibold text-slate-900'>{summary.inventoryRows.toLocaleString('en-IN')}</p><p className='text-xs text-slate-500'>Stock Summary import</p></div>
      <div className='rounded-xl bg-white p-4'><p className='text-xs text-slate-500'>Customer / party rows</p><p className='mt-1 text-xl font-semibold text-slate-900'>{summary.customerRows.toLocaleString('en-IN')}</p><p className='text-xs text-slate-500'>Party export import</p></div>
    </div>
    <div className='grid gap-2 sm:grid-cols-2 xl:grid-cols-4'>{sources.map(([label, item]) => <div key={label} className='flex items-center justify-between rounded-lg bg-white px-3 py-2 text-xs'><span className='font-medium text-slate-700'>{label}</span><span className={item ? 'text-emerald-700' : 'text-slate-400'}>{item ? 'Imported' : 'Not imported'}</span></div>)}</div>
    <p className='text-xs text-slate-500'>This is an initial browser-local import phase, not a live Tally sync or shared company database. Reconcile all totals against Tally before decisions.</p>
  </section>;
}
