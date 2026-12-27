import { useCallback, useEffect, useState } from "react";
import { createCustomer, listCustomers, updateCustomer } from "./lib/lifecareApi.js";

export default function LifeCareCustomerMaster({ identity }) {
  const [customers, setCustomers] = useState([]);
  const [query, setQuery] = useState("");
  const [form, setForm] = useState({ customer_code: "", name: "", phone: "" });
  const [editing, setEditing] = useState(null);
  const [editForm, setEditForm] = useState({ name: "", phone: "", is_active: true });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const canEdit = ["owner", "admin", "reviewer"].includes(identity?.role);

  const load = useCallback(async (search = query) => {
    setLoading(true);
    try {
      const rows = await listCustomers(search);
      setCustomers(rows);
      setError("");
    } catch (err) {
      setError(err.message || "Could not load the customer directory.");
    } finally {
      setLoading(false);
    }
  }, [query]);

  useEffect(() => {
    const timer = setTimeout(() => { load(query); }, 250);
    return () => clearTimeout(timer);
  }, [load, query]);

  const submit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await createCustomer({
        customer_code: form.customer_code.trim(),
        name: form.name.trim(),
        phone: form.phone.trim() || null,
      });
      setForm({ customer_code: "", name: "", phone: "" });
      setNotice("Customer saved. Phone number is encrypted in the database.");
      await load(query);
    } catch (err) {
      setError(err.message || "Could not save this customer.");
    } finally {
      setSaving(false);
    }
  };

  const beginEdit = (customer) => {
    setEditing(customer.id);
    setEditForm({ name: customer.name, phone: customer.phone || "", is_active: customer.is_active });
    setError("");
    setNotice("");
  };

  const saveEdit = async (customerId) => {
    setSaving(true);
    setError("");
    try {
      await updateCustomer(customerId, {
        name: editForm.name.trim(),
        phone: editForm.phone.trim() || null,
        is_active: editForm.is_active,
      });
      setEditing(null);
      setNotice("Customer details updated. Phone encryption is preserved.");
      await load(query);
    } catch (err) {
      setError(err.message || "Could not update this customer.");
    } finally {
      setSaving(false);
    }
  };

  const input = "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 outline-none focus:border-blue-500";
  return (
    <div className="space-y-5">
      <header>
        <h2 className="text-xl font-semibold text-slate-900">Customer directory</h2>
        <p className="mt-1 text-sm text-slate-500">Company-scoped customer master. Phone numbers are encrypted at rest and visible only through authenticated staff access.</p>
      </header>

      <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
        Customer phone encryption uses a versioned AES-256-GCM keyring. Production keys must be supplied through the approved secrets manager; never place real keys in GitHub or source code.
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <label className="block text-sm font-medium text-slate-700">Search by customer name or code</label>
        <input className={input + " mt-2 max-w-lg"} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search customer directory…" />
        <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-500">
          <span>{customers.length} visible customer(s)</span>
          <span>Role: {identity?.role || "—"}</span>
        </div>
      </section>

      {canEdit && (
        <section className="rounded-xl border border-slate-200 bg-white p-4">
          <h3 className="font-semibold text-slate-900">Add customer</h3>
          <form onSubmit={submit} className="mt-3 grid gap-3 md:grid-cols-3">
            <input className={input} required maxLength={80} placeholder="Customer code" value={form.customer_code} onChange={(e) => setForm({ ...form, customer_code: e.target.value })} />
            <input className={input} required minLength={2} maxLength={200} placeholder="Hospital / customer name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <input className={input} type="tel" placeholder="Phone (optional)" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            <div className="md:col-span-3"><button disabled={saving} className="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{saving ? "Saving…" : "Save customer"}</button></div>
          </form>
        </section>
      )}

      {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-800">{notice}</p>}

      <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <div className="border-b border-slate-100 px-4 py-3"><h3 className="font-semibold text-slate-900">Customer records</h3></div>
        {loading ? <p className="p-5 text-sm text-slate-500">Loading customer records…</p> : customers.length === 0 ? (
          <p className="p-5 text-sm text-slate-500">No customer records found. Add customers here or wait for an approved customer-master import.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs text-slate-500">
                <tr><th className="px-4 py-3">Code</th><th className="px-4 py-3">Customer</th><th className="px-4 py-3">Phone</th><th className="px-4 py-3">Status</th>{canEdit && <th className="px-4 py-3">Action</th>}</tr>
              </thead>
              <tbody>
                {customers.map((customer) => (
                  <tr key={customer.id} className="border-t border-slate-100 align-top">
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{customer.customer_code}</td>
                    <td className="px-4 py-3 font-medium text-slate-900">{editing === customer.id ? <input className={input} value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} /> : customer.name}</td>
                    <td className="px-4 py-3 text-slate-700">{editing === customer.id ? <input className={input} type="tel" value={editForm.phone} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} /> : customer.phone || "Not recorded"}</td>
                    <td className="px-4 py-3"><span className={customer.is_active ? "rounded-full bg-green-50 px-2 py-1 text-xs text-green-700" : "rounded-full bg-slate-100 px-2 py-1 text-xs text-slate-500"}>{customer.is_active ? "Active" : "Inactive"}</span></td>
                    {canEdit && <td className="px-4 py-3">
                      {editing === customer.id ? (
                        <div className="flex flex-wrap gap-2">
                          <label className="flex items-center gap-1 text-xs text-slate-600"><input type="checkbox" checked={editForm.is_active} onChange={(e) => setEditForm({ ...editForm, is_active: e.target.checked })} /> Active</label>
                          <button disabled={saving} onClick={() => saveEdit(customer.id)} className="rounded-md bg-blue-600 px-2.5 py-1.5 text-xs font-semibold text-white">Save</button>
                          <button disabled={saving} onClick={() => setEditing(null)} className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs">Cancel</button>
                        </div>
                      ) : <button onClick={() => beginEdit(customer)} className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-700">Edit</button>}
                    </td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
