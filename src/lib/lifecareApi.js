const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/+$/, "");

function readCookie(name) {
  if (typeof document === "undefined") return "";
  const prefix = `${name}=`;
  const item = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : "";
}

async function request(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  let body = options.body;

  if (body !== undefined && typeof body !== "string" && !(body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(body);
  }

  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = readCookie("lifecare_csrf");
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      method,
      headers,
      body,
      credentials: "include",
    });
  } catch {
    throw new Error("LifeCare API is unavailable. Check the backend connection and try again.");
  }

  const payload = response.status === 204
    ? null
    : await response.json().catch(() => ({}));

  if (!response.ok) {
    const error = new Error(payload?.detail || `Request failed (${response.status}).`);
    error.status = response.status;
    throw error;
  }
  return payload;
}

export function bootstrapOwner(payload, token) {
  return request("/auth/bootstrap-owner", {
    method: "POST",
    headers: { "X-LifeCare-Bootstrap-Token": token },
    body: payload,
  });
}

export function loginWithPassword(email, password) {
  return request("/auth/login", {
    method: "POST",
    body: { email, password },
  });
}

export async function getCurrentUser() {
  try {
    return await request("/auth/me");
  } catch (initialError) {
    if (initialError.status !== 401) throw initialError;
    try {
      await request("/auth/refresh", { method: "POST" });
      return await request("/auth/me");
    } catch (refreshError) {
      if (refreshError.status === 401 || refreshError.status === 403) {
        throw initialError;
      }
      throw refreshError;
    }
  }
}

export function logoutSession() {
  return request("/auth/logout", { method: "POST" });
}

export function listOfficeStaff(includeInactive = false) {
  return request(`/office/staff${includeInactive ? "?include_inactive=true" : ""}`);
}

export function updateStaffAccountStatus(userId, isActive) {
  return request(`/auth/users/${userId}/status`, {
    method: "PATCH",
    body: { is_active: isActive },
  });
}

export function listOfficeTasks() {
  return request("/office/tasks");
}

export function createOfficeTask(payload) {
  return request("/office/tasks", { method: "POST", body: payload });
}

export function updateOfficeTask(taskId, payload) {
  return request(`/office/tasks/${taskId}`, { method: "PATCH", body: payload });
}

export function provisionOfficeStaff(payload) {
  return request("/auth/users", { method: "POST", body: payload });
}

export function getOfficeSummary() {
  return request("/office/summary");
}

export function getOfficeActivity() {
  return request("/office/activity");
}

export function changeOwnPassword(currentPassword, newPassword) {
  return request("/auth/change-password", {
    method: "POST",
    body: { current_password: currentPassword, new_password: newPassword },
  });
}

export function listOfficeExpenses() {
  return request("/office/expenses");
}

export function createOfficeExpense(payload) {
  return request("/office/expenses", { method: "POST", body: payload });
}

export function decideOfficeExpense(expenseId, decision, note) {
  return request(`/office/expenses/${expenseId}/decision`, {
    method: "POST",
    body: { decision, note: note || null },
  });
}

export function listFinancialYears() {
  return request("/imports/financial-years");
}

export function createFinancialYear(label) {
  return request("/imports/financial-years", { method: "POST", body: { label } });
}

export function listImportBatches() {
  return request("/imports");
}

export function uploadImportBatch(formData) {
  return request("/imports/upload", { method: "POST", body: formData });
}

export function getImportBatch(batchId) {
  return request(`/imports/${batchId}`);
}

export function acceptImportBatch(batchId) {
  return request(`/imports/${batchId}/accept`, { method: "POST" });
}

export function rejectImportBatch(batchId) {
  return request(`/imports/${batchId}/reject`, { method: "POST" });
}

export function listCustomers(query = "") {
  const params = new URLSearchParams();
  if (query) params.set("q", query);
  return request(`/customers${params.size ? `?${params.toString()}` : ""}`);
}

export function createCustomer(payload) {
  return request("/customers", { method: "POST", body: payload });
}

export function updateCustomer(customerId, payload) {
  return request(`/customers/${customerId}`, { method: "PATCH", body: payload });
}

export function getReportsOverview(financialYearId) {
  const query = financialYearId ? `?financial_year_id=${encodeURIComponent(financialYearId)}` : "";
  return request(`/reports/overview${query}`);
}

export function getSalesReport(financialYearId) {
  const query = financialYearId ? `?financial_year_id=${encodeURIComponent(financialYearId)}` : "";
  return request(`/reports/sales${query}`);
}

export function getReceivablesReport(financialYearId) {
  const query = financialYearId ? `?financial_year_id=${encodeURIComponent(financialYearId)}` : "";
  return request(`/reports/receivables${query}`);
}

export function getInventoryReport(financialYearId) {
  const query = financialYearId ? `?financial_year_id=${encodeURIComponent(financialYearId)}` : "";
  return request(`/reports/inventory${query}`);
}

export function reconcileImportBatch(batchId, controlRowCount, controlTotal, note) {
  return request(`/imports/${batchId}/reconcile`, {
    method: "POST",
    body: {
      control_row_count: Number(controlRowCount),
      control_total: controlTotal,
      note: note || null,
    },
  });
}
