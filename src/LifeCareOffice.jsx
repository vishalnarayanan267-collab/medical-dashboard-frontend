import { useCallback, useEffect, useState } from "react";
import {
  changeOwnPassword,
  createOfficeTask,
  getOfficeActivity,
  getOfficeSummary,
  listOfficeStaff,
  listOfficeTasks,
  provisionOfficeStaff,
  updateOfficeTask,
} from "./lib/lifecareApi.js";

const fieldClass = "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100";
const buttonClass = "rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50";

function Panel({ title, subtitle, children }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4">
        <h2 className="font-semibold text-slate-900">{title}</h2>
        {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
      </div>
      {children}
    </section>
  );
}

export default function LifeCareOffice({ identity }) {
  const [staff, setStaff] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [summary, setSummary] = useState(null);
  const [activity, setActivity] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [taskForm, setTaskForm] = useState({ title: "", description: "", assigned_staff_profile_id: "", due_date: "" });
  const [staffForm, setStaffForm] = useState({ email: "", display_name: "", initial_password: "", employee_code: "", designation: "" });
  const [passwordForm, setPasswordForm] = useState({ current_password: "", new_password: "", confirm_password: "" });

  const role = identity?.role || "staff";
  const canAssign = ["owner", "admin", "reviewer"].includes(role);
  const canProvision = ["owner", "admin"].includes(role);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [staffRows, taskRows, summaryData, activityRows] = await Promise.all([
        listOfficeStaff(),
        listOfficeTasks(),
        getOfficeSummary(),
        canAssign ? getOfficeActivity() : Promise.resolve([]),
      ]);
      setStaff(staffRows);
      setTasks(taskRows);
      setSummary(summaryData);
      setActivity(activityRows);
    } catch (err) {
      setError(err.message || "Unable to load the office workspace.");
    } finally {
      setLoading(false);
    }
  }, [canAssign]);

  useEffect(() => { load(); }, [load]);

  const submitPassword = async (event) => {
    event.preventDefault();
    setError("");
    setNotice("");
    if (passwordForm.new_password !== passwordForm.confirm_password) {
      setError("The new password and confirmation do not match.");
      return;
    }
    setSaving(true);
    try {
      const result = await changeOwnPassword(passwordForm.current_password, passwordForm.new_password);
      setPasswordForm({ current_password: "", new_password: "", confirm_password: "" });
      setNotice(`Password changed. ${result.other_sessions_revoked} other session(s) signed out.`);
    } catch (err) {
      setError(err.message || "Could not change password.");
    } finally {
      setSaving(false);
    }
  };

  const submitTask = async (event) => {
    event.preventDefault();
    setError("");
    setNotice("");
    setSaving(true);
    try {
      await createOfficeTask({
        title: taskForm.title,
        description: taskForm.description || null,
        assigned_staff_profile_id: taskForm.assigned_staff_profile_id || null,
        due_date: taskForm.due_date || null,
      });
      setTaskForm({ title: "", description: "", assigned_staff_profile_id: "", due_date: "" });
      setNotice("Task created and assigned.");
      await load();
    } catch (err) {
      setError(err.message || "Could not create this task.");
    } finally {
      setSaving(false);
    }
  };

  const submitStaff = async (event) => {
    event.preventDefault();
    setError("");
    setNotice("");
    setSaving(true);
    try {
      await provisionOfficeStaff({ ...staffForm, role: "staff" });
      setStaffForm({ email: "", display_name: "", initial_password: "", employee_code: "", designation: "" });
      setNotice("Staff account created. Share the initial password through a secure channel and ask the employee to sign in and change it in Account security.");
      await load();
    } catch (err) {
      setError(err.message || "Could not create this staff account.");
    } finally {
      setSaving(false);
    }
  };

  const setStatus = async (taskId, nextStatus) => {
    setError("");
    setNotice("");
    try {
      await updateOfficeTask(taskId, { status: nextStatus });
      setTasks((current) => current.map((task) => task.id === taskId ? { ...task, status: nextStatus } : task));
    } catch (err) {
      setError(err.message || "Could not update task status.");
      await load();
    }
  };

  const dueLabel = (value) => value
    ? new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })
    : "No due date";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Team & Tasks</h1>
          <p className="mt-1 text-sm text-slate-500">Office assignments, accountability and team access.</p>
        </div>
        <button type="button" onClick={load} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
          Refresh workspace
        </button>
      </div>

      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-800">{notice}</div>}

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Visible staff</p><p className="mt-1 text-2xl font-bold text-slate-900">{summary?.visible_staff ?? staff.length}</p></div>
        <div className="rounded-xl border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Open tasks</p><p className="mt-1 text-2xl font-bold text-slate-900">{summary?.open_tasks ?? tasks.filter((task) => task.status === "open").length}</p></div>
        <div className="rounded-xl border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Overdue tasks</p><p className="mt-1 text-2xl font-bold text-slate-900">{summary?.overdue_tasks ?? 0}</p></div>
      </div>

      <Panel title="Account security" subtitle="Change your own password. Other active sessions will be signed out automatically.">
        <form onSubmit={submitPassword} className="grid gap-3 sm:grid-cols-2">
          <input className={fieldClass} required type="password" autoComplete="current-password" placeholder="Current password" value={passwordForm.current_password} onChange={(e) => setPasswordForm({ ...passwordForm, current_password: e.target.value })} />
          <input className={fieldClass} required type="password" minLength={12} autoComplete="new-password" placeholder="New password (minimum 12 characters)" value={passwordForm.new_password} onChange={(e) => setPasswordForm({ ...passwordForm, new_password: e.target.value })} />
          <input className={fieldClass} required type="password" minLength={12} autoComplete="new-password" placeholder="Confirm new password" value={passwordForm.confirm_password} onChange={(e) => setPasswordForm({ ...passwordForm, confirm_password: e.target.value })} />
          <div><button disabled={saving} className={buttonClass}>{saving ? "Saving…" : "Change password"}</button></div>
        </form>
      </Panel>

      {canProvision && (
        <Panel title="Create staff account" subtitle="Owner/admin only. The initial password is sent once in this form and is never displayed again by the workspace.">
          <form onSubmit={submitStaff} className="grid gap-3 sm:grid-cols-2">
            <input className={fieldClass} required type="text" minLength={2} maxLength={160} placeholder="Full name" value={staffForm.display_name} onChange={(e) => setStaffForm({ ...staffForm, display_name: e.target.value })} />
            <input className={fieldClass} required type="email" placeholder="Work email" value={staffForm.email} onChange={(e) => setStaffForm({ ...staffForm, email: e.target.value })} />
            <input className={fieldClass} required type="text" maxLength={40} placeholder="Employee code" value={staffForm.employee_code} onChange={(e) => setStaffForm({ ...staffForm, employee_code: e.target.value })} />
            <input className={fieldClass} required type="text" maxLength={120} placeholder="Designation" value={staffForm.designation} onChange={(e) => setStaffForm({ ...staffForm, designation: e.target.value })} />
            <input className={fieldClass + " sm:col-span-2"} required type="password" minLength={12} autoComplete="new-password" placeholder="Temporary password (minimum 12 characters)" value={staffForm.initial_password} onChange={(e) => setStaffForm({ ...staffForm, initial_password: e.target.value })} />
            <div className="sm:col-span-2"><button disabled={saving} className={buttonClass}>{saving ? "Saving…" : "Create staff account"}</button></div>
          </form>
        </Panel>
      )}

      {canAssign && (
        <Panel title="Assign a task" subtitle="Tasks are restricted to this company. Select an active staff member or leave it unassigned.">
          <form onSubmit={submitTask} className="grid gap-3 sm:grid-cols-2">
            <input className={fieldClass + " sm:col-span-2"} required minLength={3} maxLength={200} placeholder="Task title" value={taskForm.title} onChange={(e) => setTaskForm({ ...taskForm, title: e.target.value })} />
            <textarea className={fieldClass + " sm:col-span-2"} rows={2} maxLength={4000} placeholder="Instructions or expected outcome" value={taskForm.description} onChange={(e) => setTaskForm({ ...taskForm, description: e.target.value })} />
            <select className={fieldClass} value={taskForm.assigned_staff_profile_id} onChange={(e) => setTaskForm({ ...taskForm, assigned_staff_profile_id: e.target.value })}>
              <option value="">Leave unassigned</option>
              {staff.map((person) => <option key={person.id} value={person.id}>{person.full_name} · {person.designation}</option>)}
            </select>
            <input className={fieldClass} type="date" value={taskForm.due_date} onChange={(e) => setTaskForm({ ...taskForm, due_date: e.target.value })} />
            <div className="sm:col-span-2"><button disabled={saving} className={buttonClass}>{saving ? "Saving…" : "Create task"}</button></div>
          </form>
        </Panel>
      )}

      <Panel title="Task board" subtitle={role === "staff" ? "You see tasks assigned to your staff profile." : "Tasks are ordered by due date and creation time."}>
        {loading ? (
          <p className="py-6 text-sm text-slate-500">Loading your workspace…</p>
        ) : tasks.length === 0 ? (
          <div className="rounded-xl bg-slate-50 px-4 py-8 text-center text-sm text-slate-500">No tasks are available yet.</div>
        ) : (
          <div className="space-y-3">
            {tasks.map((task) => (
              <article key={task.id} className="rounded-xl border border-slate-200 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="font-semibold text-slate-900">{task.title}</h3>
                    {task.description && <p className="mt-1 text-sm text-slate-600">{task.description}</p>}
                    <p className="mt-2 text-xs text-slate-500">{task.assigned_staff_name || "Unassigned"} · {dueLabel(task.due_date)}</p>
                  </div>
                  <select aria-label={`Status for ${task.title}`} className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm" value={task.status} onChange={(e) => setStatus(task.id, e.target.value)}>
                    <option value="open">Open</option>
                    <option value="in_progress">In progress</option>
                    <option value="done">Done</option>
                    <option value="cancelled">Cancelled</option>
                  </select>
                </div>
              </article>
            ))}
          </div>
        )}
      </Panel>

      {canAssign && (
        <Panel title="Recent task activity" subtitle="Audit entries generated by task creation and updates.">
          {activity.length === 0 ? (
            <p className="py-4 text-sm text-slate-500">No task activity recorded yet.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {activity.map((item) => (
                <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <div>
                    <p className="text-sm font-medium text-slate-800">{item.actor_name} · {item.action.replace("task.", "")}</p>
                    <p className="text-xs text-slate-500">Task {item.resource_id?.slice(0, 8) || "record"}</p>
                  </div>
                  <span className="text-xs text-slate-500">{item.created_at ? new Date(item.created_at).toLocaleString("en-IN") : "Just now"}</span>
                </div>
              ))}
            </div>
          )}
        </Panel>
      )}

      <Panel title="Staff directory" subtitle="Only active profiles within your company are shown. Staff accounts see their own profile only.">
        {loading ? <p className="py-4 text-sm text-slate-500">Loading staff…</p> : staff.length === 0 ? (
          <p className="py-4 text-sm text-slate-500">No active staff profiles are available.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {staff.map((person) => (
              <div key={person.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <div><p className="text-sm font-medium text-slate-800">{person.full_name}</p><p className="text-xs text-slate-500">{person.employee_code} · {person.designation}</p></div>
                <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600">Active</span>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
