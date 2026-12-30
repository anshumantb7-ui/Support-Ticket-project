(() => {
  "use strict";

  const TOKEN_KEY = "ticket_sla_token";
  const state = {
    token: localStorage.getItem(TOKEN_KEY) || null,
    user: null,
    activeTab: "dashboard",
    agents: [],
    currentTicket: null,
  };

  /* ---------------- Helpers ---------------- */
  const $ = (id) => document.getElementById(id);

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function formatRemaining(minutes, slaStatus) {
    if (slaStatus === "Completed") return "Done";
    const abs = Math.abs(minutes);
    const hrs = Math.floor(abs / 60);
    const mins = abs % 60;
    const text = hrs > 0 ? `${hrs}h ${mins}m` : `${mins}m`;
    return minutes < 0 ? `${text} overdue` : `${text} left`;
  }

  function badgeClass(value) {
    return "badge badge-" + String(value).toLowerCase().replace(/\s+/g, "-");
  }

  function showToast(message, type = "success") {
    const container = $("toast-container");
    const el = document.createElement("div");
    el.className = `toast toast-${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => el.remove(), 3500);
  }

  async function apiFetch(path, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if (state.token) {
      headers["Authorization"] = `Bearer ${state.token}`;
    }

    const resp = await fetch(path, { ...options, headers });

    if (resp.status === 401 && path !== "/api/auth/login") {
      clearSession();
      showLogin("Session expired or revoked. Please sign in again.");
      throw new Error("Unauthorized");
    }

    if (resp.status === 204) return null;

    let data = null;
    try {
      data = await resp.json();
    } catch {
      data = null;
    }

    if (!resp.ok) {
      let msg = data?.detail || `Request failed (${resp.status})`;
      if (data?.errors?.length) {
        msg = data.errors.map((e) => `${e.field}: ${e.message}`).join(" | ");
      }
      throw new Error(msg);
    }

    return data;
  }

  function openModal(id) {
    $(id).classList.remove("hidden");
  }

  function closeModal(id) {
    $(id).classList.add("hidden");
  }

  function clearSession() {
    state.token = null;
    state.user = null;
    state.agents = [];
    state.currentTicket = null;
    localStorage.removeItem(TOKEN_KEY);
  }

  /* ---------------- Views & Navigation ---------------- */
  function showLogin(errorMsg = "") {
    $("login-view").classList.remove("hidden");
    $("app-view").classList.add("hidden");
    const err = $("login-error");
    if (errorMsg) {
      err.textContent = errorMsg;
      err.classList.remove("hidden");
    } else {
      err.classList.add("hidden");
    }
  }

  function showApp() {
    $("login-view").classList.add("hidden");
    $("app-view").classList.remove("hidden");

    const isAdmin = state.user.role === "Administrator";
    const isEmployee = state.user.role === "Employee";

    $("topbar-user-name").textContent = state.user.name;
    $("topbar-user-role").textContent = state.user.role;
    $("nav-tab-users").classList.toggle("hidden", !isAdmin);
    $("open-create-ticket-btn").classList.toggle("hidden", !isEmployee);
    $("filter-unassigned-wrap").classList.toggle("hidden", !isAdmin);

    switchTab(state.activeTab === "users" && !isAdmin ? "dashboard" : state.activeTab);
    loadNotifications();
  }

  function switchTab(tabName) {
    state.activeTab = tabName;
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    ["dashboard", "tickets", "users"].forEach((t) => {
      $(`tab-${t}`).classList.toggle("hidden", t !== tabName);
    });

    if (tabName === "dashboard") loadDashboard();
    if (tabName === "tickets") loadTickets();
    if (tabName === "users") loadUsers();
  }

  /* ---------------- Auth ---------------- */
  function setAuthMode(mode) {
    document.querySelectorAll(".auth-tab").forEach((t) => {
      t.classList.toggle("active", t.dataset.authMode === mode);
    });
    $("login-form").classList.toggle("hidden", mode !== "login");
    $("signup-form").classList.toggle("hidden", mode !== "signup");
    $("login-error").classList.add("hidden");
  }

  async function handleSignup(event) {
    event.preventDefault();
    const name = $("signup-name").value.trim();
    const email = $("signup-email").value.trim();
    const password = $("signup-password").value;
    const btn = $("signup-submit");
    btn.disabled = true;
    $("login-error").classList.add("hidden");

    try {
      const data = await apiFetch("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({ name, email, password }),
      });
      state.token = data.access_token;
      state.user = data.user;
      localStorage.setItem(TOKEN_KEY, state.token);
      $("signup-form").reset();
      showApp();
      showToast(`Account created! Welcome, ${state.user.name}.`);
    } catch (err) {
      $("login-error").textContent = err.message;
      $("login-error").classList.remove("hidden");
    } finally {
      btn.disabled = false;
    }
  }

  async function handleLogin(event) {
    event.preventDefault();
    const email = $("login-email").value.trim();
    const password = $("login-password").value;
    const btn = $("login-submit");
    btn.disabled = true;
    $("login-error").classList.add("hidden");

    try {
      const data = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      state.token = data.access_token;
      state.user = data.user;
      localStorage.setItem(TOKEN_KEY, state.token);
      if (state.user.role === "Administrator") {
        await loadActiveAgents();
      }
      showApp();
      showToast(`Welcome back, ${state.user.name}!`);
    } catch (err) {
      $("login-error").textContent = err.message;
      $("login-error").classList.remove("hidden");
    } finally {
      btn.disabled = false;
    }
  }

  async function handleLogout() {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // Ignore errors if already invalid
    }
    clearSession();
    $("notif-dropdown").classList.add("hidden");
    showLogin();
  }

  async function bootstrap() {
    if (!state.token) {
      showLogin();
      return;
    }
    try {
      state.user = await apiFetch("/api/auth/me");
      if (state.user.role === "Administrator") {
        await loadActiveAgents();
      }
      showApp();
    } catch {
      clearSession();
      showLogin();
    }
  }

  async function loadActiveAgents() {
    try {
      state.agents = await apiFetch("/api/users?role=Support+Agent&is_active=true");
    } catch {
      state.agents = [];
    }
  }

  /* ---------------- Dashboard ---------------- */
  async function loadDashboard() {
    try {
      const d = await apiFetch("/api/dashboard/summary");
      $("dashboard-subtitle").textContent =
        d.role === "Administrator"
          ? "Organization-wide ticket volume, unassigned queue, and SLA alerts."
          : d.role === "Support Agent"
            ? "Your assigned queue, priority split, and overdue alerts."
            : "Your submitted tickets and live SLA status.";

      const kpis = [
        { label: "Total Tickets", value: d.total_tickets, cls: "kpi-primary" },
        { label: "Overdue SLA", value: d.overdue_count, cls: "kpi-overdue" },
        { label: "Due Soon (<=25%)", value: d.due_soon_count, cls: "kpi-due-soon" },
      ];
      if (d.unassigned_count !== null) {
        kpis.push({ label: "Unassigned", value: d.unassigned_count, cls: "" });
      }
      kpis.push({ label: "Unread Alerts", value: d.unread_notifications_count, cls: "" });

      $("kpi-grid").innerHTML = kpis
        .map(
          (k) => `
          <div class="kpi-card ${k.cls}">
            <div class="kpi-label">${escapeHtml(k.label)}</div>
            <div class="kpi-value">${escapeHtml(k.value)}</div>
          </div>`
        )
        .join("");

      const maxTotal = Math.max(d.total_tickets, 1);
      $("status-bars").innerHTML = Object.entries(d.by_status)
        .map(([label, count]) => {
          const pct = Math.round((count / maxTotal) * 100);
          const color = label === "Resolved" || label === "Closed" ? "success" : label === "Reopened" ? "warning" : "";
          return `
            <div class="bar-row">
              <span>${escapeHtml(label)}</span>
              <div class="bar-track"><div class="bar-fill ${color}" style="width:${pct}%"></div></div>
              <strong style="text-align:right;">${count}</strong>
            </div>`;
        })
        .join("");

      $("priority-bars").innerHTML = Object.entries(d.by_priority)
        .map(([label, count]) => {
          const pct = Math.round((count / maxTotal) * 100);
          const color = label === "Critical" ? "danger" : label === "High" ? "warning" : "";
          return `
            <div class="bar-row">
              <span>${escapeHtml(label)}</span>
              <div class="bar-track"><div class="bar-fill ${color}" style="width:${pct}%"></div></div>
              <strong style="text-align:right;">${count}</strong>
            </div>`;
        })
        .join("");

      const alertsBody = $("overdue-alerts-body");
      if (!d.overdue_alerts.length) {
        alertsBody.innerHTML = `<tr><td colspan="6" class="empty-state">No overdue SLA tickets right now.</td></tr>`;
      } else {
        alertsBody.innerHTML = d.overdue_alerts
          .map(
            (a) => `
            <tr class="clickable" data-ticket-id="${a.id}">
              <td><strong>${escapeHtml(a.ticket_number)}</strong></td>
              <td>${escapeHtml(a.title)}</td>
              <td><span class="${badgeClass(a.priority)}">${escapeHtml(a.priority)}</span></td>
              <td><span class="${badgeClass(a.status)}">${escapeHtml(a.status)}</span></td>
              <td><span class="${badgeClass(a.sla_status)}">${escapeHtml(a.sla_status)}</span></td>
              <td style="color:var(--danger);font-weight:600;">${escapeHtml(formatRemaining(a.sla_remaining_minutes, a.sla_status))}</td>
            </tr>`
          )
          .join("");
      }

      updateNotificationBadge(d.unread_notifications_count);
    } catch (err) {
      if (err.message !== "Unauthorized") showToast(err.message, "error");
    }
  }

  /* ---------------- Tickets List & Create ---------------- */
  async function loadTickets() {
    const params = new URLSearchParams();
    const search = $("filter-search").value.trim();
    const statusVal = $("filter-status").value;
    const priorityVal = $("filter-priority").value;
    const categoryVal = $("filter-category").value;
    const unassigned = $("filter-unassigned").checked;

    if (search) params.set("search", search);
    if (statusVal) params.set("status", statusVal);
    if (priorityVal) params.set("priority", priorityVal);
    if (categoryVal) params.set("category", categoryVal);
    if (unassigned && state.user.role === "Administrator") params.set("unassigned_only", "true");

    try {
      const tickets = await apiFetch(`/api/tickets?${params.toString()}`);
      const tbody = $("tickets-table-body");
      if (!tickets.length) {
        tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No tickets match your current filters.</td></tr>`;
        return;
      }

      tbody.innerHTML = tickets
        .map(
          (t) => `
          <tr class="clickable" data-ticket-id="${t.id}">
            <td><strong>${escapeHtml(t.ticket_number)}</strong></td>
            <td>${escapeHtml(t.title)}</td>
            <td>${escapeHtml(t.category)}</td>
            <td><span class="${badgeClass(t.priority)}">${escapeHtml(t.priority)}</span></td>
            <td><span class="${badgeClass(t.status)}">${escapeHtml(t.status)}</span></td>
            <td>
              <span class="${badgeClass(t.sla_status)}">${escapeHtml(t.sla_status)}</span>
              <div class="muted">${escapeHtml(formatRemaining(t.sla_remaining_minutes, t.sla_status))}</div>
            </td>
            <td>${t.assignee_name ? escapeHtml(t.assignee_name) : '<span class="muted">Unassigned</span>'}</td>
            <td class="muted">${escapeHtml(formatDate(t.updated_at))}</td>
          </tr>`
        )
        .join("");
    } catch (err) {
      if (err.message !== "Unauthorized") showToast(err.message, "error");
    }
  }

  async function handleCreateTicket(event) {
    event.preventDefault();
    const payload = {
      title: $("ticket-title").value.trim(),
      category: $("ticket-category").value,
      priority: $("ticket-priority").value,
      description: $("ticket-description").value.trim(),
    };
    try {
      const created = await apiFetch("/api/tickets", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      closeModal("create-ticket-modal");
      $("create-ticket-form").reset();
      showToast(`Created ${created.ticket_number}`);
      loadTickets();
      loadDashboard();
      openTicketDetail(created.id);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* ---------------- Ticket Detail, Workflow & Comments ---------------- */
  function allowedNextStatuses(ticket, role) {
    const s = ticket.status;
    if (s === "Assigned") {
      return role === "Support Agent" || role === "Administrator" ? ["In Progress"] : [];
    }
    if (s === "In Progress") {
      return role === "Support Agent" || role === "Administrator" ? ["Resolved"] : [];
    }
    if (s === "Resolved") {
      return role === "Employee" || role === "Administrator" ? ["Closed", "Reopened"] : [];
    }
    if (s === "Closed") {
      return role === "Employee" || role === "Administrator" ? ["Reopened"] : [];
    }
    if (s === "Reopened") {
      const out = [];
      if (role === "Support Agent" || role === "Administrator") out.push("In Progress");
      return out;
    }
    return [];
  }

  async function openTicketDetail(ticketId) {
    try {
      const ticket = await apiFetch(`/api/tickets/${ticketId}`);
      if (state.user.role === "Administrator" && !state.agents.length) {
        await loadActiveAgents();
      }
      state.currentTicket = ticket;
      renderTicketDetail(ticket);
      openModal("ticket-detail-modal");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function renderTicketDetail(t) {
    const isAdmin = state.user.role === "Administrator";
    const isClosed = t.status === "Closed";
    const nextStatuses = allowedNextStatuses(t, state.user.role);

    $("detail-eyebrow").textContent = `${t.ticket_number} · Created ${formatDate(t.created_at)}`;
    $("detail-title").textContent = t.title;

    const statusBtns = nextStatuses
      .map((ns) => {
        const cls = ns === "Closed" ? "btn-success" : ns === "Reopened" ? "btn-warning" : "btn-primary";
        return `<button type="button" class="btn btn-sm ${cls}" data-status-action="${escapeHtml(ns)}">Move to ${escapeHtml(ns)}</button>`;
      })
      .join("");

    const agentOptions = state.agents
      .map(
        (a) =>
          `<option value="${a.id}" ${t.assignee_id === a.id ? "selected" : ""}>${escapeHtml(a.name)}</option>`
      )
      .join("");

    const priorityOptions = ["Low", "Medium", "High", "Critical"]
      .map(
        (p) =>
          `<option value="${p}" ${t.priority === p ? "selected" : ""}>${p}</option>`
      )
      .join("");

    const adminControls =
      isAdmin && !isClosed
        ? `
        <div class="inline-control">
          <label for="detail-assign-select">Assign / Reassign Agent</label>
          <div style="display:flex;gap:6px;">
            <select id="detail-assign-select">
              <option value="">Select active agent...</option>
              ${agentOptions}
            </select>
            <button type="button" id="detail-assign-btn" class="btn btn-sm btn-primary">Assign</button>
          </div>
        </div>
        <div class="inline-control">
          <label for="detail-priority-select">Priority (Recomputes SLA)</label>
          <div style="display:flex;gap:6px;">
            <select id="detail-priority-select">${priorityOptions}</select>
            <button type="button" id="detail-priority-btn" class="btn btn-sm">Update</button>
          </div>
        </div>`
        : "";

    const commentsHtml = t.comments.length
      ? t.comments
          .map(
            (c) => `
          <div class="comment-item">
            <div class="comment-head">
              <strong>${escapeHtml(c.author_name)} <span class="muted">(${escapeHtml(c.author_role)})</span></strong>
              <span>${escapeHtml(formatDate(c.created_at))}</span>
            </div>
            <div>${escapeHtml(c.body)}</div>
          </div>`
          )
          .join("")
      : `<div class="muted">No comments yet.</div>`;

    const eventsHtml = t.events.length
      ? t.events
          .map(
            (e) => `
          <div class="event-item">
            <div><strong>${escapeHtml(e.event_type)}</strong> by ${escapeHtml(e.actor_name)}</div>
            <div class="muted">${e.old_value ? `${escapeHtml(e.old_value)} → ` : ""}${escapeHtml(e.new_value || "")}</div>
            <div class="muted">${escapeHtml(formatDate(e.created_at))}</div>
          </div>`
          )
          .join("")
      : `<div class="muted">No audit events recorded.</div>`;

    $("ticket-detail-body").innerHTML = `
      <div class="detail-meta">
        <div><span class="muted">Status</span><div><span class="${badgeClass(t.status)}">${escapeHtml(t.status)}</span></div></div>
        <div><span class="muted">Priority</span><div><span class="${badgeClass(t.priority)}">${escapeHtml(t.priority)}</span></div></div>
        <div><span class="muted">Category</span><div><strong>${escapeHtml(t.category)}</strong></div></div>
        <div><span class="muted">SLA Status</span><div><span class="${badgeClass(t.sla_status)}">${escapeHtml(t.sla_status)}</span> <span class="muted">${escapeHtml(formatRemaining(t.sla_remaining_minutes, t.sla_status))}</span></div></div>
        <div><span class="muted">Requester</span><div><strong>${escapeHtml(t.requester_name)}</strong></div></div>
        <div><span class="muted">Assignee</span><div><strong>${t.assignee_name ? escapeHtml(t.assignee_name) : "Unassigned"}</strong></div></div>
        <div><span class="muted">Due At</span><div>${escapeHtml(formatDate(t.due_at))}</div></div>
      </div>

      <div style="margin-bottom:16px;">
        <label>Description</label>
        <div style="white-space:pre-wrap;background:var(--surface-subtle);border:1px solid var(--border);border-radius:var(--radius-sm);padding:10px 12px;">${escapeHtml(t.description)}</div>
      </div>

      ${isClosed ? `<div class="lock-banner">&#128274; This ticket is <strong>Closed</strong> and locked. Reopen it to add comments or make changes.</div>` : ""}

      <div class="detail-controls">
        ${statusBtns ? `<div><label>Workflow Actions</label><div style="display:flex;gap:6px;flex-wrap:wrap;">${statusBtns}</div></div>` : ""}
        ${adminControls}
      </div>

      <div class="detail-columns">
        <div>
          <h3 style="margin:0 0 8px;">Comments (${t.comments.length})</h3>
          <div class="comment-list">${commentsHtml}</div>
          ${
            !isClosed
              ? `
            <form id="detail-comment-form">
              <textarea id="detail-comment-input" rows="2" required placeholder="Write a comment..."></textarea>
              <div style="margin-top:6px;text-align:right;">
                <button type="submit" class="btn btn-sm btn-primary">Post Comment</button>
              </div>
            </form>`
              : ""
          }
        </div>
        <div>
          <h3 style="margin:0 0 8px;">Audit Timeline (${t.events.length})</h3>
          <div class="event-list">${eventsHtml}</div>
        </div>
      </div>
    `;

    $("ticket-detail-body").querySelectorAll("[data-status-action]").forEach((btn) => {
      btn.addEventListener("click", () => handleStatusChange(t.id, btn.dataset.statusAction));
    });

    const assignBtn = $("detail-assign-btn");
    if (assignBtn) assignBtn.addEventListener("click", () => handleAssign(t.id));

    const priorityBtn = $("detail-priority-btn");
    if (priorityBtn) priorityBtn.addEventListener("click", () => handlePriorityUpdate(t.id));

    const commentForm = $("detail-comment-form");
    if (commentForm) commentForm.addEventListener("submit", (e) => handleAddComment(e, t.id));
  }

  async function refreshAfterMutation(ticketId, toastMsg) {
    showToast(toastMsg);
    await openTicketDetail(ticketId);
    if (state.activeTab === "tickets") loadTickets();
    if (state.activeTab === "dashboard") loadDashboard();
    loadNotifications();
  }

  async function handleStatusChange(ticketId, targetStatus) {
    try {
      await apiFetch(`/api/tickets/${ticketId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: targetStatus }),
      });
      await refreshAfterMutation(ticketId, `Status updated to ${targetStatus}`);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleAssign(ticketId) {
    const assigneeId = Number($("detail-assign-select").value);
    if (!assigneeId) {
      showToast("Please select an active Support Agent.", "error");
      return;
    }
    try {
      await apiFetch(`/api/tickets/${ticketId}/assign`, {
        method: "POST",
        body: JSON.stringify({ assignee_id: assigneeId }),
      });
      await refreshAfterMutation(ticketId, "Ticket assigned successfully");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handlePriorityUpdate(ticketId) {
    const newPriority = $("detail-priority-select").value;
    try {
      await apiFetch(`/api/tickets/${ticketId}/priority`, {
        method: "PATCH",
        body: JSON.stringify({ priority: newPriority }),
      });
      await refreshAfterMutation(ticketId, `Priority updated to ${newPriority}`);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleAddComment(event, ticketId) {
    event.preventDefault();
    const body = $("detail-comment-input").value.trim();
    if (!body) return;
    try {
      await apiFetch(`/api/tickets/${ticketId}/comments`, {
        method: "POST",
        body: JSON.stringify({ body }),
      });
      await refreshAfterMutation(ticketId, "Comment posted");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* ---------------- Notifications (FR-14) ---------------- */
  function updateNotificationBadge(count) {
    const badge = $("notif-badge");
    badge.textContent = String(count);
    badge.classList.toggle("hidden", !count);
  }

  async function loadNotifications() {
    try {
      const data = await apiFetch("/api/notifications");
      updateNotificationBadge(data.unread_count);
      const list = $("notif-list");
      if (!data.items.length) {
        list.innerHTML = `<div class="empty-state" style="padding:18px;">No notifications yet.</div>`;
        return;
      }
      list.innerHTML = data.items
        .map(
          (n) => `
          <div class="notif-item ${n.is_read ? "" : "unread"}">
            <div style="cursor:pointer;" data-open-ticket="${n.ticket_id}">
              <div>${escapeHtml(n.message)}</div>
              <div class="notif-time">${escapeHtml(formatDate(n.created_at))}</div>
            </div>
            ${
              n.is_read
                ? ""
                : `<button type="button" class="btn-link" data-mark-read="${n.id}" style="white-space:nowrap;">Read</button>`
            }
          </div>`
        )
        .join("");

      list.querySelectorAll("[data-open-ticket]").forEach((el) => {
        el.addEventListener("click", () => {
          $("notif-dropdown").classList.add("hidden");
          openTicketDetail(Number(el.dataset.openTicket));
        });
      });

      list.querySelectorAll("[data-mark-read]").forEach((btn) => {
        btn.addEventListener("click", async (e) => {
          e.stopPropagation();
          try {
            await apiFetch(`/api/notifications/${btn.dataset.markRead}/read`, { method: "PATCH" });
            loadNotifications();
            if (state.activeTab === "dashboard") loadDashboard();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    } catch {
      // Ignore silently during background refresh
    }
  }

  /* ---------------- Admin User Management ---------------- */
  async function loadUsers() {
    try {
      const users = await apiFetch("/api/users");
      const tbody = $("users-table-body");
      tbody.innerHTML = users
        .map((u) => {
          const isSelf = u.id === state.user.id;
          const roleOpts = ["Employee", "Support Agent", "Administrator"]
            .map((r) => `<option value="${r}" ${u.role === r ? "selected" : ""}>${r}</option>`)
            .join("");

          return `
            <tr>
              <td><strong>${escapeHtml(u.name)}</strong>${isSelf ? ' <span class="muted">(You)</span>' : ""}</td>
              <td>${escapeHtml(u.email)}</td>
              <td>
                <select class="user-role-select" data-user-id="${u.id}" ${isSelf ? "disabled" : ""} style="width:auto;">
                  ${roleOpts}
                </select>
              </td>
              <td>
                <span class="badge ${u.is_active ? "badge-on-track" : "badge-completed"}">${u.is_active ? "Active" : "Inactive"}</span>
              </td>
              <td class="muted">${escapeHtml(formatDate(u.created_at))}</td>
              <td>
                ${
                  isSelf
                    ? '<span class="muted">Protected</span>'
                    : `<button type="button" class="btn btn-sm ${u.is_active ? "btn-danger" : "btn-success"}" data-toggle-user="${u.id}" data-next-active="${!u.is_active}">${u.is_active ? "Deactivate" : "Activate"}</button>`
                }
              </td>
            </tr>`;
        })
        .join("");

      tbody.querySelectorAll(".user-role-select").forEach((sel) => {
        sel.addEventListener("change", async () => {
          try {
            await apiFetch(`/api/users/${sel.dataset.userId}`, {
              method: "PATCH",
              body: JSON.stringify({ role: sel.value }),
            });
            showToast("User role updated");
            await loadActiveAgents();
          } catch (err) {
            showToast(err.message, "error");
            loadUsers();
          }
        });
      });

      tbody.querySelectorAll("[data-toggle-user]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const nextActive = btn.dataset.nextActive === "true";
          try {
            await apiFetch(`/api/users/${btn.dataset.toggleUser}`, {
              method: "PATCH",
              body: JSON.stringify({ is_active: nextActive }),
            });
            showToast(nextActive ? "User activated" : "User deactivated");
            await loadActiveAgents();
            loadUsers();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      if (err.message !== "Unauthorized") showToast(err.message, "error");
    }
  }

  async function handleCreateUser(event) {
    event.preventDefault();
    const payload = {
      name: $("new-user-name").value.trim(),
      email: $("new-user-email").value.trim(),
      password: $("new-user-password").value,
      role: $("new-user-role").value,
    };
    try {
      await apiFetch("/api/users", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      closeModal("create-user-modal");
      $("create-user-form").reset();
      showToast("User created successfully");
      await loadActiveAgents();
      loadUsers();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* ---------------- Wire Event Listeners ---------------- */
  document.addEventListener("DOMContentLoaded", () => {
    $("login-form").addEventListener("submit", handleLogin);
    $("signup-form").addEventListener("submit", handleSignup);
    $("logout-btn").addEventListener("click", handleLogout);

    document.querySelectorAll(".auth-tab").forEach((tab) => {
      tab.addEventListener("click", () => setAuthMode(tab.dataset.authMode));
    });

    document.querySelectorAll(".demo-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        setAuthMode("login");
        $("login-email").value = chip.dataset.email;
        $("login-password").value = chip.dataset.pass || "Password123!";
      });
    });

    document.querySelectorAll(".nav-tab").forEach((tab) => {
      tab.addEventListener("click", () => switchTab(tab.dataset.tab));
    });

    $("refresh-dashboard-btn").addEventListener("click", loadDashboard);

    $("ticket-filter-form").addEventListener("submit", (e) => {
      e.preventDefault();
      loadTickets();
    });
    $("filter-unassigned").addEventListener("change", loadTickets);

    $("open-create-ticket-btn").addEventListener("click", () => openModal("create-ticket-modal"));
    $("create-ticket-form").addEventListener("submit", handleCreateTicket);

    $("open-create-user-btn").addEventListener("click", () => openModal("create-user-modal"));
    $("create-user-form").addEventListener("submit", handleCreateUser);

    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
    });

    document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
      backdrop.addEventListener("click", (e) => {
        if (e.target === backdrop) closeModal(backdrop.id);
      });
    });

    $("notif-toggle").addEventListener("click", (e) => {
      e.stopPropagation();
      const dd = $("notif-dropdown");
      dd.classList.toggle("hidden");
      if (!dd.classList.contains("hidden")) loadNotifications();
    });

    $("notif-read-all").addEventListener("click", async () => {
      try {
        await apiFetch("/api/notifications/read-all", { method: "PATCH" });
        loadNotifications();
        if (state.activeTab === "dashboard") loadDashboard();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    document.addEventListener("click", (e) => {
      if (!e.target.closest(".notif-wrapper")) {
        $("notif-dropdown").classList.add("hidden");
      }
    });

    // Event delegation for clicking ticket rows in both dashboard alerts and tickets list.
    $("overdue-alerts-body").addEventListener("click", (e) => {
      const row = e.target.closest("tr[data-ticket-id]");
      if (row) openTicketDetail(Number(row.dataset.ticketId));
    });
    $("tickets-table-body").addEventListener("click", (e) => {
      const row = e.target.closest("tr[data-ticket-id]");
      if (row) openTicketDetail(Number(row.dataset.ticketId));
    });

    bootstrap();
  });
})();
