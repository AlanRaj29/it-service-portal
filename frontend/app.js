const token = localStorage.getItem("token");
const username = localStorage.getItem("username") || "User";

if (!token) {
  window.location.href = "/";
}

document.getElementById("user-badge").textContent = `Hi, ${username}`;

function authHeaders(isJson = true) {
  const headers = { Authorization: `Bearer ${token}` };
  if (isJson) headers["Content-Type"] = "application/json";
  return headers;
}

function logout() {
  localStorage.removeItem("token");
  localStorage.removeItem("username");
  window.location.href = "/";
}

function showSection(name, btn) {
  document.querySelectorAll(".page-section").forEach((s) => s.classList.add("hidden"));
  document.getElementById(`section-${name}`).classList.remove("hidden");
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
  if (btn) btn.classList.add("active");

  if (name === "dashboard") loadStats();
  if (name === "incidents") loadIncidents("All");
  if (name === "problems") loadProblems();
  if (name === "changes") loadChanges();
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, options);
  if (res.status === 401) {
    logout();
    return null;
  }
  return res;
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
// 2. MY INCIDENTS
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
  tbody.innerHTML = json.data
    .map(
      (item) => `
    <tr>
      <td>#${item.id}</td>
      <td>${escapeHtml(item.title)}</td>
      <td>${escapeHtml(item.category)}</td>
      <td>${escapeHtml(item.priority)}</td>
      <td>${escapeHtml(item.assigned_to)}</td>
      <td>
        <select onchange="updateIncidentStatus(${item.id}, this.value)">
          <option ${item.status === "Open" ? "selected" : ""}>Open</option>
          <option ${item.status === "In Progress" ? "selected" : ""}>In Progress</option>
          <option ${item.status === "Resolved" ? "selected" : ""}>Resolved</option>
        </select>
      </td>
      <td>
        <button class="btn-sm btn-danger" onclick="deleteIncident(${item.id})">Delete</button>
      </td>
    </tr>
  `
    )
    .join("");
}

document.getElementById("incident-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    title: document.getElementById("inc-title").value.trim(),
    category: document.getElementById("inc-category").value,
    priority: document.getElementById("inc-priority").value,
    assigned_to: document.getElementById("inc-assigned").value.trim() || "Unassigned",
    description: document.getElementById("inc-desc").value.trim(),
  };

  await apiFetch("/api/incidents", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify(payload),
  });
  e.target.reset();
  loadIncidents("All");
});

async function updateIncidentStatus(id, status) {
  await apiFetch(`/api/incidents/${id}`, {
    method: "PUT",
    headers: authHeaders(),
    body: JSON.stringify({ status }),
  });
}

async function deleteIncident(id) {
  await apiFetch(`/api/incidents/${id}`, { method: "DELETE", headers: authHeaders() });
  loadIncidents("All");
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
      <td>${escapeHtml(item.impact)}</td>
      <td>${escapeHtml(item.related_incident || "-")}</td>
      <td>${escapeHtml(item.root_cause || "-")}</td>
      <td>
        <select onchange="updateProblemStatus(${item.id}, this.value)">
          <option ${item.status === "Investigating" ? "selected" : ""}>Investigating</option>
          <option ${item.status === "Known Error" ? "selected" : ""}>Known Error</option>
          <option ${item.status === "Resolved" ? "selected" : ""}>Resolved</option>
        </select>
      </td>
      <td>
        <button class="btn-sm btn-danger" onclick="deleteProblem(${item.id})">Delete</button>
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
  loadProblems();
});

async function updateProblemStatus(id, status) {
  await apiFetch(`/api/problems/${id}`, {
    method: "PUT",
    headers: authHeaders(),
    body: JSON.stringify({ status }),
  });
}

async function deleteProblem(id) {
  await apiFetch(`/api/problems/${id}`, { method: "DELETE", headers: authHeaders() });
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
      <td>${escapeHtml(item.risk_level)}</td>
      <td>${escapeHtml(item.status)}</td>
      <td>
        ${
          item.file_name
            ? `<button class="btn-sm btn-link" onclick="downloadChangeFile(${item.id}, '${escapeHtml(item.file_name)}')">Download: ${escapeHtml(item.file_name)}</button>`
            : "No file"
        }
      </td>
      <td>
        <button class="btn-sm btn-danger" onclick="deleteChange(${item.id})">Delete</button>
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
  loadChanges();
}

// ========================
// 5. AI ASSISTANT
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
    btn.textContent = "Send Request to AI";
  }
});

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

// Load initial stats
loadStats();
