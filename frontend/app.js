const token = localStorage.getItem("token");
const username = localStorage.getItem("username") || "User";
const userRole = localStorage.getItem("role") || "Caller";

if (!token) {
  window.location.href = "/";
}

let currentIncidentId = null;

document.getElementById("user-badge").textContent = `${username} • ${userRole}`;
document.getElementById("inc-caller").value = username;

// Role-based UI visibility
if (userRole === "Admin") {
  document.getElementById("nav-users-btn").classList.remove("hidden");
  document.getElementById("role-info-text").textContent =
    "Role: Admin — Full access to create, edit, delete records, resolve incidents, and manage user roles.";
} else if (userRole === "ITIL") {
  document.getElementById("btn-toggle-new-inc").classList.add("hidden");
  document.getElementById("create-incident-card").classList.add("hidden");
  document.getElementById("create-problem-card").classList.add("hidden");
  document.getElementById("create-change-card").classList.add("hidden");
  document.getElementById("role-info-text").textContent =
    "Role: ITIL — You can view tickets and post Work Notes/Comments. Editing fields or deleting records is restricted.";
} else {
  document.getElementById("role-info-text").textContent =
    "Role: Caller — You can submit Incidents/Problems/Changes and post comments on your tickets.";
}

function showToast(msg, type = "") {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.className = `toast ${type}`;
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => {
    t.classList.add("hidden");
  }, 3000);
}

function authHeaders(isJson = true) {
  const headers = { Authorization: `Bearer ${token}` };
  if (isJson) headers["Content-Type"] = "application/json";
  return headers;
}

function logout() {
  localStorage.removeItem("token");
  localStorage.removeItem("username");
  localStorage.removeItem("role");
  window.location.href = "/";
}

const SECTION_TITLES = {
  dashboard: "Dashboard",
  incidents: "My Incidents",
  problems: "My Problems",
  changes: "My Change Requests",
  ai: "ServiceHub Copilot",
  users: "User Role Management",
};

function showSection(name, btn) {
  document.querySelectorAll(".page-section").forEach((s) => s.classList.add("hidden"));
  document.getElementById(`section-${name}`).classList.remove("hidden");
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  document.getElementById("topbar-title").textContent = SECTION_TITLES[name] || "Answerson ServiceHub";

  if (name === "dashboard") loadStats();
  if (name === "incidents") {
    closeIncidentDetail();
    loadIncidents("All");
  }
  if (name === "problems") loadProblems();
  if (name === "changes") loadChanges();
  if (name === "users") loadUsers();
}

function toggleCreateIncident(forceState = null) {
  const card = document.getElementById("create-incident-card");
  if (forceState === false) {
    card.classList.add("hidden");
  } else {
    card.classList.toggle("hidden");
  }
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, options);
  if (res.status === 401) {
    logout();
    return null;
  }
  return res;
}

function statusBadge(status) {
  const map = {
    Open: "badge-open",
    "In Progress": "badge-progress",
    Resolved: "badge-resolved",
    Closed: "badge-closed",
  };
  return `<span class="badge ${map[status] || "badge-open"}">${escapeHtml(status)}</span>`;
}

function priorityBadge(priority) {
  const map = {
    Critical: "badge-critical",
    High: "badge-high",
    Medium: "badge-medium",
    Low: "badge-low",
  };
  return `<span class="badge ${map[priority] || "badge-low"}">${escapeHtml(priority)}</span>`;
}

// ========================
// 1. DASHBOARD STATS
// ========================
async function loadStats() {
  const res = await apiFetch("/api/dashboard/stats", { headers: authHeaders() });
  if (!res) return;
  const data = await res.json();

  document.getElementById("stat-inc-total").textContent = data.incidents.total;
  document.getElementById("stat-inc-detail").textContent =
    `Open: ${data.incidents.open} | In Progress: ${data.incidents.in_progress} | Resolved: ${data.incidents.resolved}`;

  document.getElementById("stat-prob-total").textContent = data.problems.total;
  document.getElementById("stat-prob-detail").textContent =
    `Investigating: ${data.problems.investigating} | Resolved: ${data.problems.resolved}`;

  document.getElementById("stat-chg-total").textContent = data.changes.total;
  document.getElementById("stat-chg-detail").textContent =
    `Pending: ${data.changes.pending} | Approved: ${data.changes.approved}`;
}

// ========================
// 2. MY INCIDENTS (LIST + RECORD DETAIL)
// ========================
async function loadIncidents(status = "All", btn = null) {
  if (btn) {
    document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
  }
  const res = await apiFetch(`/api/incidents?status=${encodeURIComponent(status)}`, {
    headers: authHeaders(),
  });
  if (!res) return;
  const json = await res.json();

  const tbody = document.getElementById("incidents-tbody");
  if (!json.data.length) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; color:#64748b; padding:1.5rem;">No incidents found. Click <strong>+ New Incident</strong> to create one.</td></tr>`;
    return;
  }

  tbody.innerHTML = json.data
    .map(
      (item) => `
    <tr class="clickable-row" onclick="openIncidentDetail(${item.id})">
      <td><strong>${escapeHtml(item.incident_number)}</strong></td>
      <td>${escapeHtml(item.short_description || item.title)}</td>
      <td>${escapeHtml(item.caller || "-")}</td>
      <td>${escapeHtml(item.assigned_to)}</td>
      <td>${escapeHtml(item.category)}</td>
      <td>${priorityBadge(item.priority)}</td>
      <td>${statusBadge(item.status)}</td>
      <td>
        <button class="btn-sm btn-primary" onclick="event.stopPropagation(); openIncidentDetail(${item.id})">Open</button>
      </td>
    </tr>
  `
    )
    .join("");
}

document.getElementById("incident-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    caller: document.getElementById("inc-caller").value.trim() || username,
    assigned_to: document.getElementById("inc-assigned").value.trim() || "Unassigned",
    category: document.getElementById("inc-category").value,
    priority: document.getElementById("inc-priority").value,
    short_description: document.getElementById("inc-short-desc").value.trim(),
    description: document.getElementById("inc-desc").value.trim(),
  };

  try {
    const res = await apiFetch("/api/incidents", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify(payload),
    });
    if (!res) return;
    const data = await res.json();
    if (!res.ok) {
      showToast(data.detail || "Could not create incident", "error");
      return;
    }
    e.target.reset();
    document.getElementById("inc-caller").value = username;
    toggleCreateIncident(false);
    showToast(`Created ${data.incident_number}`, "success");
    loadIncidents("All");
  } catch (err) {
    showToast("Error saving incident: " + err.message, "error");
  }
});

async function openIncidentDetail(id) {
  currentIncidentId = id;
  const res = await apiFetch(`/api/incidents/${id}`, { headers: authHeaders() });
  if (!res || !res.ok) return;
  const json = await res.json();
  const inc = json.data;

  document.getElementById("incidents-list-view").classList.add("hidden");
  document.getElementById("incident-detail-view").classList.remove("hidden");
  document.getElementById("detail-ai-summary-box").classList.add("hidden");

  document.getElementById("detail-inc-heading").textContent = `Incident ${inc.incident_number}`;
  document.getElementById("det-number").value = inc.incident_number;
  document.getElementById("det-status").value = inc.status;
  document.getElementById("det-caller").value = inc.caller || "";
  document.getElementById("det-assigned").value = inc.assigned_to || "";
  document.getElementById("det-category").value = inc.category;
  document.getElementById("det-priority").value = inc.priority;
  document.getElementById("det-short-desc").value = inc.short_description || inc.title;
  document.getElementById("det-desc").value = inc.description || "";

  const hasRes = Boolean(inc.resolution_code || inc.resolution_notes);
  document.getElementById("det-res-code-wrap").classList.toggle("hidden", !hasRes);
  document.getElementById("det-res-notes-wrap").classList.toggle("hidden", !hasRes);
  document.getElementById("det-res-code").value = inc.resolution_code || "";
  document.getElementById("det-res-notes").value = inc.resolution_notes || "";

  const isItil = userRole === "ITIL";
  const isAdmin = userRole === "Admin";
  ["det-status", "det-caller", "det-assigned", "det-category", "det-priority", "det-short-desc", "det-desc"].forEach(
    (fid) => {
      document.getElementById(fid).disabled = isItil;
    }
  );
  document.getElementById("btn-save-inc").classList.toggle("hidden", isItil);
  document.getElementById("btn-complete-inc").classList.toggle("hidden", isItil);
  document.getElementById("btn-delete-inc").classList.toggle("hidden", !isAdmin);
  document.getElementById("detail-role-notice").textContent = isItil
    ? "ITIL Read-Only Mode: You can view details and post Work Notes below."
    : `Editing as ${username} (${userRole})`;

  renderWorkNotes(json.notes || []);
}

function closeIncidentDetail() {
  currentIncidentId = null;
  document.getElementById("incident-detail-view").classList.add("hidden");
  document.getElementById("incidents-list-view").classList.remove("hidden");
}

function renderWorkNotes(notes) {
  const list = document.getElementById("worknotes-list");
  if (!notes.length) {
    list.innerHTML = `<p class="muted-text">No work notes posted yet.</p>`;
    return;
  }
  list.innerHTML = notes
    .map(
      (n) => `
    <div class="worknote-item">
      <div class="worknote-meta">
        <strong>${escapeHtml(n.author)}</strong> (${escapeHtml(n.author_role)}) • ${escapeHtml(n.created_at || "")}
      </div>
      <div>${escapeHtml(n.note)}</div>
    </div>
  `
    )
    .join("");
}

async function postWorkNote() {
  if (!currentIncidentId) return;
  const textarea = document.getElementById("worknote-text");
  const note = textarea.value.trim();
  if (!note) return;

  const res = await apiFetch(`/api/incidents/${currentIncidentId}/notes`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ note }),
  });
  if (res && res.ok) {
    textarea.value = "";
    showToast("Work note posted", "success");
    openIncidentDetail(currentIncidentId);
  }
}

async function saveIncidentDetail() {
  if (!currentIncidentId) return;
  const payload = {
    status: document.getElementById("det-status").value,
    caller: document.getElementById("det-caller").value.trim(),
    assigned_to: document.getElementById("det-assigned").value.trim() || "Unassigned",
    category: document.getElementById("det-category").value,
    priority: document.getElementById("det-priority").value,
    short_description: document.getElementById("det-short-desc").value.trim(),
    description: document.getElementById("det-desc").value.trim(),
  };

  const res = await apiFetch(`/api/incidents/${currentIncidentId}`, {
    method: "PUT",
    headers: authHeaders(),
    body: JSON.stringify(payload),
  });
  if (res && res.ok) {
    showToast("Incident updated!", "success");
    openIncidentDetail(currentIncidentId);
  } else if (res) {
    const err = await res.json();
    showToast(err.detail || "Update failed", "error");
  }
}

async function deleteCurrentIncident() {
  if (!currentIncidentId || !confirm("Delete this incident permanently?")) return;
  const res = await apiFetch(`/api/incidents/${currentIncidentId}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (res && res.ok) {
    showToast("Incident deleted", "success");
    closeIncidentDetail();
    loadIncidents("All");
  }
}

async function summarizeIncidentAI() {
  if (!currentIncidentId) return;
  const btn = document.getElementById("btn-ai-summarize");
  btn.disabled = true;
  btn.textContent = "Summarizing...";

  try {
    const res = await apiFetch(`/api/incidents/${currentIncidentId}/ai-summarize`, {
      method: "POST",
      headers: authHeaders(),
    });
    if (!res) return;
    const data = await res.json();
    document.getElementById("detail-ai-summary-box").classList.remove("hidden");
    document.getElementById("detail-ai-summary-text").textContent = data.summary;
    document.getElementById("detail-ai-summary-json").textContent = JSON.stringify(data, null, 2);
  } finally {
    btn.disabled = false;
    btn.textContent = "✨ AI Summarize";
  }
}

// ========================
// COMPLETE / RESOLUTION MODAL
// ========================
function openCompleteModal() {
  document.getElementById("modal-res-code").value =
    document.getElementById("det-res-code").value || "Human Error";
  document.getElementById("modal-res-notes").value =
    document.getElementById("det-res-notes").value || "";
  document.getElementById("complete-modal").classList.remove("hidden");
}

function closeCompleteModal() {
  document.getElementById("complete-modal").classList.add("hidden");
}

async function aiFillResolution() {
  if (!currentIncidentId) return;
  const btn = document.getElementById("btn-ai-resolve");
  btn.disabled = true;
  btn.textContent = "Thinking...";

  try {
    const res = await apiFetch(`/api/incidents/${currentIncidentId}/ai-resolve`, {
      method: "POST",
      headers: authHeaders(),
    });
    if (!res) return;
    const data = await res.json();
    document.getElementById("modal-res-code").value = data.resolution_code || "Other";
    document.getElementById("modal-res-notes").value = data.resolution_notes || "";
    showToast("AI filled resolution preview — click Save Resolution to confirm");
  } finally {
    btn.disabled = false;
    btn.textContent = "✨ AI Resolve (Fill Only)";
  }
}

async function saveResolution() {
  if (!currentIncidentId) return;
  const payload = {
    status: "Resolved",
    resolution_code: document.getElementById("modal-res-code").value,
    resolution_notes: document.getElementById("modal-res-notes").value.trim(),
  };

  const res = await apiFetch(`/api/incidents/${currentIncidentId}`, {
    method: "PUT",
    headers: authHeaders(),
    body: JSON.stringify(payload),
  });
  if (res && res.ok) {
    closeCompleteModal();
    showToast("Incident marked Resolved!", "success");
    openIncidentDetail(currentIncidentId);
  }
}

// ========================
// 3. MY PROBLEMS
// ========================
async function loadProblems() {
  const res = await apiFetch("/api/problems", { headers: authHeaders() });
  if (!res) return;
  const json = await res.json();

  document.getElementById("problems-tbody").innerHTML = json.data
    .map(
      (item) => `
    <tr>
      <td>#${item.id}</td>
      <td>${escapeHtml(item.title)}</td>
      <td>${priorityBadge(item.impact)}</td>
      <td>${escapeHtml(item.related_incident || "-")}</td>
      <td>${escapeHtml(item.root_cause || "-")}</td>
      <td>
        <select ${userRole === "ITIL" ? "disabled" : ""} onchange="updateProblemStatus(${item.id}, this.value)">
          <option ${item.status === "Investigating" ? "selected" : ""}>Investigating</option>
          <option ${item.status === "Known Error" ? "selected" : ""}>Known Error</option>
          <option ${item.status === "Resolved" ? "selected" : ""}>Resolved</option>
        </select>
      </td>
      <td>
        ${userRole === "Admin" ? `<button class="btn-sm btn-danger" onclick="deleteProblem(${item.id})">Delete</button>` : "-"}
      </td>
    </tr>
  `
    )
    .join("");
}

document.getElementById("problem-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    title: document.getElementById("prob-title").value.trim(),
    impact: document.getElementById("prob-impact").value,
    related_incident: document.getElementById("prob-incident").value.trim(),
    root_cause: document.getElementById("prob-root-cause").value.trim(),
  };

  await apiFetch("/api/problems", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify(payload),
  });
  e.target.reset();
  showToast("Problem logged", "success");
  loadProblems();
});

async function updateProblemStatus(id, status) {
  await apiFetch(`/api/problems/${id}`, {
    method: "PUT",
    headers: authHeaders(),
    body: JSON.stringify({ status }),
  });
  showToast("Problem updated", "success");
}

async function deleteProblem(id) {
  await apiFetch(`/api/problems/${id}`, { method: "DELETE", headers: authHeaders() });
  showToast("Problem deleted", "success");
  loadProblems();
}

// ========================
// 4. MY CHANGE (WITH FILE UPLOAD)
// ========================
async function loadChanges() {
  const res = await apiFetch("/api/changes", { headers: authHeaders() });
  if (!res) return;
  const json = await res.json();

  document.getElementById("changes-tbody").innerHTML = json.data
    .map(
      (item) => `
    <tr>
      <td>#${item.id}</td>
      <td>${escapeHtml(item.title)}</td>
      <td>${escapeHtml(item.change_type)}</td>
      <td>${priorityBadge(item.risk_level)}</td>
      <td>${escapeHtml(item.status)}</td>
      <td>
        ${
          item.file_name
            ? `<button class="btn-sm btn-link" onclick="downloadChangeFile(${item.id}, '${escapeHtml(item.file_name)}')">Download: ${escapeHtml(item.file_name)}</button>`
            : "No file"
        }
      </td>
      <td>
        ${userRole === "Admin" ? `<button class="btn-sm btn-danger" onclick="deleteChange(${item.id})">Delete</button>` : "-"}
      </td>
    </tr>
  `
    )
    .join("");
}

document.getElementById("change-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = new FormData();
  formData.append("title", document.getElementById("chg-title").value.trim());
  formData.append("change_type", document.getElementById("chg-type").value);
  formData.append("risk_level", document.getElementById("chg-risk").value);
  formData.append("implementation_plan", document.getElementById("chg-plan").value.trim());

  const fileInput = document.getElementById("chg-file");
  if (fileInput.files.length > 0) {
    formData.append("file", fileInput.files[0]);
  }

  await apiFetch("/api/changes", {
    method: "POST",
    headers: authHeaders(false),
    body: formData,
  });
  e.target.reset();
  showToast("Change request submitted", "success");
  loadChanges();
});

async function downloadChangeFile(id, fileName) {
  const res = await apiFetch(`/api/changes/${id}/download`, { headers: authHeaders(false) });
  if (!res || !res.ok) return;
  const blob = await res.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  a.click();
  window.URL.revokeObjectURL(url);
}

async function deleteChange(id) {
  await apiFetch(`/api/changes/${id}`, { method: "DELETE", headers: authHeaders() });
  showToast("Change request deleted", "success");
  loadChanges();
}

// ========================
// 5. SERVICEHUB COPILOT
// ========================
document.getElementById("ai-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("ai-submit-btn");
  const prompt = document.getElementById("ai-prompt").value.trim();
  btn.disabled = true;
  btn.textContent = "Thinking...";

  try {
    const res = await apiFetch("/api/ai/ask", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ prompt }),
    });
    if (!res) return;
    const data = await res.json();

    document.getElementById("ai-result-card").classList.remove("hidden");
    document.getElementById("ai-answer-text").textContent = data.response;
    document.getElementById("ai-json-output").textContent = JSON.stringify(data, null, 2);
  } finally {
    btn.disabled = false;
    btn.textContent = "✨ Send Request to Copilot";
  }
});

// ========================
// 6. USER ROLES (ADMIN ONLY)
// ========================
async function loadUsers() {
  if (userRole !== "Admin") return;
  const res = await apiFetch("/api/users", { headers: authHeaders() });
  if (!res || !res.ok) return;
  const json = await res.json();

  document.getElementById("users-tbody").innerHTML = json.data
    .map(
      (u) => `
    <tr>
      <td>#${u.id}</td>
      <td><strong>${escapeHtml(u.username)}</strong></td>
      <td>${escapeHtml(u.role)}</td>
      <td>
        <select onchange="changeUserRole('${escapeHtml(u.username)}', this.value)">
          <option value="Admin" ${u.role === "Admin" ? "selected" : ""}>Admin</option>
          <option value="ITIL" ${u.role === "ITIL" ? "selected" : ""}>ITIL (Work Notes Only)</option>
          <option value="Caller" ${u.role === "Caller" ? "selected" : ""}>Caller</option>
        </select>
      </td>
    </tr>
  `
    )
    .join("");
}

async function changeUserRole(targetUsername, newRole) {
  const res = await apiFetch(`/api/users/${encodeURIComponent(targetUsername)}/role`, {
    method: "PUT",
    headers: authHeaders(),
    body: JSON.stringify({ role: newRole }),
  });
  if (res && res.ok) {
    showToast(`Updated ${targetUsername}'s role to ${newRole}`, "success");
    loadUsers();
  }
}

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

loadStats();
