(() => {
  "use strict";

  const ROLE_INFO = [
    { role: "ADMIN", title: "Admin", desc: "Manages all user accounts, roles, passwords, and system oversight" },
    { role: "COORDINATOR", title: "1. Coordinator", desc: "Creates proformas and edits all operational fields & Coordinator remarks" },
    { role: "AIRLINE", title: "2. Airline Representative", desc: "Views top & Coordinator section; adds Airline/Feedback remarks" },
    { role: "DSM", title: "3. DSM (Duty Station Manager)", desc: "Views up to Airline; verifies Paper Closing Form & adds DSM remarks" },
    { role: "DGM", title: "4. DGM (Deputy General Manager)", desc: "Views up to DSM; adds DGM remarks & approval" },
    { role: "GM", title: "5. GM (General Manager)", desc: "Full oversight across all proformas & sections; optional GM remarks" },
  ];

  // All flight, operational, and sign-off fields start completely blank when creating a proforma.
  const EMPTY_PROFORMA = {
    station: "ISLAMABAD",
    rec_no: "SAPS/ISB/OPS/TFC/F/006",
    rev_no: "00",
    rev_date: "",
    page_no: "01 OF 01",
    flight_no: "",
    flight_date: "",
    ac_type: "",
    ac_reg: "",
    sta: "",
    std: "",
    ata: "",
    atd: "",
    bay: "",
    routing: "",
    flt_plan_submitted_at: "",
    flt_plan_by_mr: "",
    ramp_equip_positioned_at: "",
    joining_cargo_positioned_at: "",
    cargo_in: "",
    mail_in: "",
    cargo_out: "",
    mail_out: "",
    counters_allocated: "",
    counters_open_time: "",
    counters_close_time: "",
    dis_pax_started_at: "",
    dis_pax_completed_at: "",
    cabin_cleaning_started_at: "",
    cabin_cleaning_completed_at: "",
    uld_in: "",
    uld_out: "",
    item_found_during_cleaning: "",
    offloading_started_at: "",
    offloading_finished_at: "",
    first_bag_on_belt_at: "",
    last_bag_on_belt_at: "",
    loading_started_at: "",
    loading_finished_at: "",
    boarding_started_at: "",
    boarding_completed_at: "",
    pax_in: "",
    pax_out: "",
    load_summary_presented_at: "",
    flt_docs_presented_at: "",
    door_closed_at: "",
    push_back_at: "",
    airborne_at: "",
    wchr_provided: "",
    wchr_used_arrival: "",
    wchr_used_departure: "",
    ahl: "",
    ohd: "",
    rush_tag_arr: "",
    dpr: "",
    total_baggage_bags: "",
    rush_tag_dep: "",
    crew_bag: "",
    inad_depu_depa_arr: "",
    inad_depu_depa_dep: "",
    post_flight_closing_by_mr: "",
    coordinator_officer_name: "",
    flight_in_charge_mr: "",
    coordinator_name: "",
    coordinator_signature: "",
    coordinator_remarks: "",
  };

  const state = {
    user: null,
    view: "loading", // loading | login | dashboard | detail | create | admin
    proformas: [],
    adminUsers: [],
    selected: null,
    auditLogs: [],
    search: "",
    statusFilter: "",
    flash: null,
    busy: false,
  };

  const root = document.getElementById("app");

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  async function api(path, options = {}) {
    const config = {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    };
    const res = await fetch(path, config);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function setFlash(type, text) {
    state.flash = { type, text };
  }

  function clearFlash() {
    state.flash = null;
  }

  function statusBadge(status, label) {
    let cls = "badge-pending";
    if (status === "DRAFT") cls = "badge-draft";
    else if (status === "AWAITING_GM") cls = "badge-awaiting";
    else if (status === "CLOSED") cls = "badge-closed";
    return `<span class="badge ${cls}">${esc(label || status)}</span>`;
  }

  function delayBadge(delay) {
    if (!delay) return "";
    const parts = [];
    if (delay.arrival_delay_mins && delay.arrival_delay_mins > 0) {
      parts.push(`ARR +${delay.arrival_delay_mins}m`);
    }
    if (delay.departure_delay_mins && delay.departure_delay_mins > 0) {
      parts.push(`DEP +${delay.departure_delay_mins}m`);
    }
    if (parts.length === 0) {
      return `<span class="badge badge-ontime">ON TIME</span>`;
    }
    return `<span class="badge badge-delay">DELAY: ${esc(parts.join(" | "))}</span>`;
  }

  function needsMyAction(p, role) {
    if (!role) return false;
    if (role === "COORDINATOR") return p.status === "DRAFT";
    if (role === "AIRLINE") return p.status === "PENDING_AIRLINE";
    if (role === "DSM") return p.status === "PENDING_DSM";
    if (role === "DGM") return p.status === "PENDING_DGM";
    if (role === "GM") return p.status === "AWAITING_GM";
    return false;
  }

  async function bootstrap() {
    try {
      const res = await api("/api/auth/me");
      state.user = res.user;
      if (state.user.role === "ADMIN") {
        await loadAdminUsers();
      } else {
        await loadDashboard();
      }
    } catch {
      state.user = null;
      state.view = "login";
      render();
    }
  }

  async function loadDashboard() {
    const params = new URLSearchParams();
    if (state.search) params.set("search", state.search);
    if (state.statusFilter) params.set("status", state.statusFilter);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const data = await api(`/api/proformas${qs}`);
    state.proformas = data.proformas || [];
    state.selected = null;
    state.auditLogs = [];
    state.view = "dashboard";
    render();
  }

  async function loadAdminUsers() {
    const data = await api("/api/admin/users");
    state.adminUsers = data.users || [];
    state.selected = null;
    state.view = "admin";
    render();
  }

  async function openProforma(id) {
    clearFlash();
    const data = await api(`/api/proformas/${id}`);
    state.selected = data.proforma;
    state.auditLogs = data.audit_logs || [];
    state.view = "detail";
    render();
  }

  function openNewProforma() {
    clearFlash();
    state.selected = { ...EMPTY_PROFORMA };
    state.auditLogs = [];
    state.view = "create";
    render();
  }

  async function handleLogin(username, password) {
    clearFlash();
    state.busy = true;
    render();
    try {
      const res = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      state.user = res.user;
      setFlash("success", `Signed in as ${res.user.full_name} (${res.user.role}).`);
      if (res.user.role === "ADMIN") {
        await loadAdminUsers();
      } else {
        await loadDashboard();
      }
    } catch (err) {
      setFlash("error", err.message);
      state.view = "login";
      render();
    } finally {
      state.busy = false;
    }
  }

  async function handleLogout() {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    state.user = null;
    state.proformas = [];
    state.adminUsers = [];
    state.selected = null;
    clearFlash();
    state.view = "login";
    render();
  }

  function renderTopbar() {
    if (!state.user) return "";
    const isAdmin = state.user.role === "ADMIN";
    return `
      <header class="topbar no-print">
        <div class="topbar-brand">
          <div class="brand-mark">SAPS</div>
          <div>
            <div class="topbar-title">Flight Coordination Proforma Portal</div>
            <div class="topbar-sub">REC # SAPS/ISB/OPS/TFC/F/006 &bull; Station: ISLAMABAD</div>
          </div>
        </div>
        <div class="topbar-user">
          <span class="role-pill">${esc(state.user.role)}</span>
          <span style="font-size:13px;">${esc(state.user.full_name)} <span style="color:#94a3b8;">(${esc(state.user.username)})</span></span>
          ${isAdmin && state.view !== "admin" ? `<button class="btn btn-ghost-light" id="btn-open-admin">User Management</button>` : ""}
          ${state.view !== "dashboard" ? `<button class="btn btn-ghost-light" id="btn-back-dashboard">Proformas</button>` : ""}
          <button class="btn btn-ghost-light" id="btn-logout">Logout</button>
        </div>
      </header>
    `;
  }

  function renderFlash() {
    if (!state.flash) return "";
    return `<div class="alert alert-${esc(state.flash.type)} no-print">${esc(state.flash.text)}</div>`;
  }

  function renderLoginView() {
    const rolesHtml = ROLE_INFO.map(info => `
      <div class="role-card" style="cursor:default;">
        <div>
          <div class="role-card-title">${esc(info.title)}</div>
          <div class="role-card-desc">${esc(info.desc)}</div>
        </div>
        <div class="role-card-creds">${esc(info.role)}</div>
      </div>
    `).join("");

    return `
      <div class="login-shell">
        <div class="login-card">
          <div class="login-left">
            <div class="login-logo">
              <span class="login-logo-badge">SAPS</span>
              <span style="font-weight:700;color:var(--navy);">Shaheen Airport Services</span>
            </div>
            <h1 style="margin:0 0 6px;font-size:22px;color:var(--navy);">Flight Coordination Proforma</h1>
            <p style="margin:0 0 20px;font-size:13px;color:var(--muted);">
              Sign in with your assigned SAPS operational credentials.
            </p>
            ${renderFlash()}
            <form id="login-form">
              <div class="form-group">
                <label for="login-username">Username</label>
                <input id="login-username" class="form-control" type="text" autocomplete="username" placeholder="Enter username" required />
              </div>
              <div class="form-group">
                <label for="login-password">Password</label>
                <input id="login-password" class="form-control" type="password" autocomplete="current-password" placeholder="Enter password" required />
              </div>
              <button type="submit" class="btn btn-primary" style="width:100%;padding:11px;" ${state.busy ? "disabled" : ""}>
                ${state.busy ? "Signing in..." : "Sign In"}
              </button>
            </form>
          </div>
          <div class="login-right">
            <h3 style="margin:0 0 4px;font-size:15px;color:var(--navy);">Authorized Portal Roles</h3>
            <p style="margin:0 0 12px;font-size:12px;color:var(--muted);">
              Each role sees and signs only its designated sections. Contact your Admin for account creation or password resets.
            </p>
            <div class="role-grid">${rolesHtml}</div>
          </div>
        </div>
      </div>
    `;
  }

  function renderAdminView() {
    const rowsHtml = state.adminUsers.map(u => `
      <tr>
        <td><strong>${esc(u.username)}</strong></td>
        <td>${esc(u.full_name)}</td>
        <td><span class="badge badge-awaiting">${esc(u.role)}</span></td>
        <td>${esc(u.designation)}</td>
        <td>
          ${u.is_active
            ? `<span class="badge badge-closed">Active</span>`
            : `<span class="badge badge-delay">Disabled</span>`}
        </td>
        <td style="font-size:12px;color:var(--muted);">${esc(u.created_at)}</td>
        <td>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button class="btn btn-outline btn-reset-pw" data-uid="${u.id}" data-uname="${esc(u.username)}">Reset Password</button>
            ${u.id !== state.user.id ? `
              <button class="btn btn-outline btn-toggle-active" data-uid="${u.id}" data-active="${u.is_active ? "1" : "0"}">
                ${u.is_active ? "Disable" : "Enable"}
              </button>
            ` : ""}
          </div>
        </td>
      </tr>
    `).join("");

    return `
      ${renderTopbar()}
      <main class="container">
        ${renderFlash()}
        <section class="panel" style="margin-bottom:20px;">
          <div class="panel-header">
            <div>
              <h2 style="margin:0;font-size:17px;color:var(--navy);">Admin &mdash; Create User Account</h2>
              <div style="font-size:12px;color:var(--muted);">Create operational logins for Coordinator, Airline, DSM, DGM, GM, or Admin</div>
            </div>
          </div>
          <form id="admin-create-user-form" style="padding:18px 20px;">
            <div class="admin-form-grid">
              <div class="form-group">
                <label for="new-username">Username</label>
                <input id="new-username" class="form-control" type="text" placeholder="e.g. coord_ali" required />
              </div>
              <div class="form-group">
                <label for="new-password">Password (min 6 chars)</label>
                <input id="new-password" class="form-control" type="password" placeholder="Strong password" required />
              </div>
              <div class="form-group">
                <label for="new-fullname">Full Name</label>
                <input id="new-fullname" class="form-control" type="text" placeholder="e.g. Ali Raza" required />
              </div>
              <div class="form-group">
                <label for="new-role">Role</label>
                <select id="new-role" class="form-control">
                  <option value="COORDINATOR">COORDINATOR</option>
                  <option value="AIRLINE">AIRLINE</option>
                  <option value="DSM">DSM</option>
                  <option value="DGM">DGM</option>
                  <option value="GM">GM</option>
                  <option value="ADMIN">ADMIN</option>
                </select>
              </div>
              <div class="form-group">
                <label for="new-designation">Designation</label>
                <input id="new-designation" class="form-control" type="text" placeholder="e.g. Flight Coordinator" />
              </div>
              <div class="form-group" style="display:flex;align-items:flex-end;">
                <button type="submit" class="btn btn-primary" style="width:100%;padding:10px;">+ Create Account</button>
              </div>
            </div>
          </form>
        </section>

        <section class="panel">
          <div class="panel-header">
            <h2 style="margin:0;font-size:17px;color:var(--navy);">All Registered Accounts (${state.adminUsers.length})</h2>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Username</th>
                  <th>Full Name</th>
                  <th>Role</th>
                  <th>Designation</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
        </section>
      </main>
    `;
  }

  function renderDashboardView() {
    const role = state.user.role;
    const total = state.proformas.length;
    const pendingMine = state.proformas.filter(p => needsMyAction(p, role)).length;
    const delayed = state.proformas.filter(p => p.delay_summary?.is_delayed).length;
    const closed = state.proformas.filter(p => p.status === "CLOSED").length;

    const rowsHtml = state.proformas.length === 0
      ? `<tr><td colspan="8" style="text-align:center;padding:28px;color:var(--muted);">No flight coordination proformas yet.${role === "COORDINATOR" ? " Click \"+ New Proforma\" to create one." : ""}</td></tr>`
      : state.proformas.map(p => {
          const actionNeeded = needsMyAction(p, role);
          return `
            <tr>
              <td><strong>${esc(p.flight_no)}</strong></td>
              <td>${esc(p.flight_date)}</td>
              <td>${esc(p.ac_type || "-")} / ${esc(p.ac_reg || "-")}</td>
              <td>${esc(p.routing || "-")}</td>
              <td>
                <div>STA ${esc(p.sta || "-")} / ATA ${esc(p.ata || "-")}</div>
                <div style="color:var(--muted);font-size:12px;">STD ${esc(p.std || "-")} / ATD ${esc(p.atd || "-")}</div>
              </td>
              <td>${delayBadge(p.delay_summary)}</td>
              <td>
                ${statusBadge(p.status, p.status_label)}
                ${actionNeeded ? `<div style="margin-top:4px;"><span class="badge" style="background:#dbeafe;color:#1d4ed8;">Action Required</span></div>` : ""}
              </td>
              <td>
                <div style="display:flex;gap:6px;flex-wrap:wrap;">
                  <button class="btn ${actionNeeded ? "btn-primary" : "btn-outline"} btn-open-proforma" data-id="${p.id}">
                    ${actionNeeded ? "Review / Sign" : (role === "COORDINATOR" ? "View / Edit" : "View Proforma")}
                  </button>
                  ${role === "ADMIN" ? `<button class="btn btn-outline btn-delete-proforma" data-id="${p.id}" data-flight="${esc(p.flight_no)}" style="color:var(--danger);border-color:#fecaca;">Delete</button>` : ""}
                </div>
              </td>
            </tr>
          `;
        }).join("");

    return `
      ${renderTopbar()}
      <main class="container">
        ${renderFlash()}
        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-label">Visible Proformas</div>
            <div class="kpi-value">${total}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Pending Your Action</div>
            <div class="kpi-value" style="color:var(--accent);">${pendingMine}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Delayed Flights</div>
            <div class="kpi-value" style="color:var(--danger);">${delayed}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Finalized / Closed</div>
            <div class="kpi-value" style="color:var(--success);">${closed}</div>
          </div>
        </div>

        <section class="panel">
          <div class="panel-header">
            <div>
              <h2 style="margin:0;font-size:17px;color:var(--navy);">Flight Coordination Proformas</h2>
              <div style="font-size:12px;color:var(--muted);">Logged in as <strong>${esc(state.user.designation)}</strong></div>
            </div>
            <div class="toolbar">
              <input id="filter-search" class="form-control" style="width:220px;padding:7px 10px;" type="text" placeholder="Search Flight, Reg, Routing..." value="${esc(state.search)}" />
              <select id="filter-status" class="form-control" style="width:200px;padding:7px 10px;">
                <option value="">All Statuses</option>
                ${role === "COORDINATOR" || role === "GM" || role === "ADMIN" ? `<option value="DRAFT" ${state.statusFilter === "DRAFT" ? "selected" : ""}>Draft (Coordinator)</option>` : ""}
                <option value="PENDING_AIRLINE" ${state.statusFilter === "PENDING_AIRLINE" ? "selected" : ""}>Pending Airline Remarks</option>
                <option value="PENDING_DSM" ${state.statusFilter === "PENDING_DSM" ? "selected" : ""}>Pending DSM Review</option>
                <option value="PENDING_DGM" ${state.statusFilter === "PENDING_DGM" ? "selected" : ""}>Pending DGM Review</option>
                <option value="AWAITING_GM" ${state.statusFilter === "AWAITING_GM" ? "selected" : ""}>Awaiting GM Review</option>
                <option value="CLOSED" ${state.statusFilter === "CLOSED" ? "selected" : ""}>Finalized / Closed</option>
              </select>
              <button class="btn btn-outline" id="btn-apply-filter">Filter</button>
              ${role === "COORDINATOR" ? `<button class="btn btn-primary" id="btn-new-proforma">+ New Proforma</button>` : ""}
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Flight No</th>
                  <th>Date</th>
                  <th>A/C Type &amp; Reg</th>
                  <th>Routing</th>
                  <th>Timings (STA/ATA &bull; STD/ATD)</th>
                  <th>Schedule</th>
                  <th>Workflow Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
        </section>
      </main>
    `;
  }

  function renderFieldCell(name, val, editable, placeholder = "") {
    if (!editable) {
      return `<span class="cell-value">${esc(val || "")}</span>`;
    }
    return `<input class="cell-input" data-field="${esc(name)}" value="${esc(val || "")}" placeholder="${esc(placeholder)}" />`;
  }

  function renderStepper(p) {
    const status = p.status || "DRAFT";
    const steps = [
      { title: "1. Coordinator", done: status !== "DRAFT", active: status === "DRAFT" },
      { title: "2. Airline", done: ["PENDING_DSM", "PENDING_DGM", "AWAITING_GM", "CLOSED"].includes(status), active: status === "PENDING_AIRLINE" },
      { title: "3. DSM", done: ["PENDING_DGM", "AWAITING_GM", "CLOSED"].includes(status), active: status === "PENDING_DSM" },
      { title: "4. DGM", done: ["AWAITING_GM", "CLOSED"].includes(status), active: status === "PENDING_DGM" },
      { title: "5. General Manager", done: status === "CLOSED", active: status === "AWAITING_GM" },
    ];
    return `
      <div class="stepper no-print">
        ${steps.map(s => `
          <div class="step-item ${s.done ? "done" : ""} ${s.active ? "active" : ""}">
            <div class="step-num">${esc(s.title)}</div>
            <div class="step-state">${s.done ? "Completed" : (s.active ? "Current Stage" : "Pending")}</div>
          </div>
        `).join("")}
      </div>
    `;
  }

  function renderSignoffSection({
    title,
    sectionKey,
    visibleSections,
    canEdit,
    prefix,
    p,
    remarksLabel,
    extraHtml = "",
    hideNameSig = false,
    submitBtnId = "",
    submitBtnText = "",
  }) {
    const isVisible = visibleSections.includes(sectionKey);
    if (!isVisible) {
      return `
        <div class="signoff-section masked no-print">
          <div class="signoff-header">
            <span class="signoff-title">${esc(title)}</span>
            <span class="badge badge-draft">Restricted / Not Visible to ${esc(state.user.role)}</span>
          </div>
          <div style="font-size:12.5px;">This section is only visible from the ${esc(sectionKey.toUpperCase())} stage onward (and GM/Coordinator/Admin).</div>
        </div>
      `;
    }

    const nameVal = p[`${prefix}_name`] || "";
    const sigVal = p[`${prefix}_signature`] || "";
    const remVal = p[`${prefix}_remarks`] || "";
    const signedAt = p[`${prefix}_signed_at`] || "";

    return `
      <div class="signoff-section ${canEdit ? "editable" : ""}">
        <div class="signoff-header">
          <span class="signoff-title">${esc(title)}</span>
          <span style="font-size:11.5px;color:var(--muted);">
            ${signedAt ? `Signed: ${esc(signedAt)}` : (canEdit ? "Your input required" : "Awaiting sign-off")}
          </span>
        </div>
        ${extraHtml}
        ${hideNameSig ? "" : `
          <div class="signoff-grid">
            <div>
              <label style="font-size:12px;font-weight:700;color:var(--muted);display:block;margin-bottom:4px;">Name</label>
              ${canEdit
                ? `<input class="form-control" data-field="${prefix}_name" value="${esc(nameVal)}" placeholder="Full Name" />`
                : `<div class="cell-value" style="border-bottom:1px solid #94a3b8;padding:4px 2px;">${esc(nameVal || "—")}</div>`}
            </div>
            <div>
              <label style="font-size:12px;font-weight:700;color:var(--muted);display:block;margin-bottom:4px;">Signature</label>
              ${canEdit
                ? `<input class="form-control" data-field="${prefix}_signature" value="${esc(sigVal)}" placeholder="Digital Signature" />`
                : `<div class="cell-value" style="border-bottom:1px solid #94a3b8;padding:4px 2px;">${esc(sigVal || "—")}</div>`}
            </div>
          </div>
        `}
        <div>
          <label style="font-size:12px;font-weight:700;color:var(--muted);display:block;margin-bottom:4px;">${esc(remarksLabel)}</label>
          ${canEdit
            ? `<textarea class="textarea-control" data-field="${prefix}_remarks" placeholder="Enter remarks (if flight was delayed, mention delay duration & reason)...">${esc(remVal)}</textarea>`
            : `<div style="min-height:36px;padding:6px 8px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:4px;font-size:13px;white-space:pre-wrap;">${esc(remVal || "—")}</div>`}
        </div>
        ${canEdit && submitBtnId ? `
          <div style="margin-top:12px;display:flex;justify-content:flex-end;gap:10px;" class="no-print">
            <button type="button" class="btn btn-success" id="${esc(submitBtnId)}">${esc(submitBtnText)}</button>
          </div>
        ` : ""}
      </div>
    `;
  }

  function renderProformaView() {
    const p = state.selected;
    const role = state.user.role;
    const isCreate = state.view === "create";
    const isCoordEdit = role === "COORDINATOR";
    const visibleSections = isCreate ? ["top", "coordinator"] : (p.visible_sections || []);

    const canAirlineEdit = !isCreate && role === "AIRLINE" && p.status === "PENDING_AIRLINE";
    const canDsmEdit = !isCreate && role === "DSM" && p.status === "PENDING_DSM";
    const canDgmEdit = !isCreate && role === "DGM" && p.status === "PENDING_DGM";
    const canGmEdit = !isCreate && role === "GM" && p.status !== "DRAFT";

    const delay = p.delay_summary;
    const delayWarning = delay && delay.is_delayed ? `
      <div class="alert alert-warning no-print">
        Flight Delay Detected:
        ${delay.arrival_delay_mins > 0 ? `Arrival delayed by <strong>+${delay.arrival_delay_mins} mins</strong> (STA ${esc(p.sta)} vs ATA ${esc(p.ata)}). ` : ""}
        ${delay.departure_delay_mins > 0 ? `Departure delayed by <strong>+${delay.departure_delay_mins} mins</strong> (STD ${esc(p.std)} vs ATD ${esc(p.atd)}). ` : ""}
        Please mention delay reason(s) in the Remarks section below.
      </div>
    ` : "";

    const dsmExtra = `
      <div class="dsm-attestation">
        ${canDsmEdit
          ? `<input type="checkbox" id="dsm-docs-check" data-field="dsm_docs_checked_satisfactory" ${p.dsm_docs_checked_satisfactory ? "checked" : ""} />`
          : `<span>${p.dsm_docs_checked_satisfactory ? "&#9745;" : "&#9744;"}</span>`}
        <label for="dsm-docs-check">All flight documents including Paper Closing Form checked and found satisfactory.</label>
      </div>
    `;

    const auditHtml = !isCreate && state.auditLogs.length > 0 ? `
      <section class="panel no-print" style="margin-top:18px;">
        <div class="panel-header">
          <h3 style="margin:0;font-size:15px;color:var(--navy);">Audit &amp; Review History</h3>
        </div>
        <div style="padding:12px 18px;">
          <ul class="audit-list">
            ${state.auditLogs.map(log => `
              <li>
                <span><strong>${esc(log.actor_role)}</strong> (${esc(log.actor_username)}) &mdash; ${esc(log.details)}</span>
                <span style="color:var(--muted);white-space:nowrap;">${esc(log.created_at)}</span>
              </li>
            `).join("")}
          </ul>
        </div>
      </section>
    ` : "";

    return `
      ${renderTopbar()}
      <main class="container">
        ${renderFlash()}
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:14px;flex-wrap:wrap;" class="no-print">
          <div style="display:flex;align-items:center;gap:10px;">
            <button class="btn btn-outline" id="btn-back-list">&larr; Back to List</button>
            <h2 style="margin:0;font-size:18px;color:var(--navy);">
              ${isCreate ? "New Flight Coordination Proforma" : `Flight ${esc(p.flight_no)} (${esc(p.flight_date)})`}
            </h2>
            ${!isCreate ? statusBadge(p.status, p.status_label) : ""}
            ${!isCreate ? delayBadge(delay) : ""}
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            ${!isCreate ? `<button class="btn btn-outline" id="btn-print-proforma">Print / Save PDF</button>` : ""}
            ${isCoordEdit ? `
              ${isCreate || p.status === "DRAFT" ? `
                <button class="btn btn-outline" id="btn-coord-save-draft">Save Draft</button>
                <button class="btn btn-primary" id="btn-coord-submit">Save &amp; Submit to Airline</button>
              ` : `
                <button class="btn btn-primary" id="btn-coord-update">Save Coordinator Edits</button>
              `}
            ` : ""}
          </div>
        </div>

        ${!isCreate ? renderStepper(p) : ""}
        ${delayWarning}

        <div class="proforma-sheet" id="proforma-form-root">
          <table class="saps-table">
            <tr>
              <td style="width:14%;text-align:center;font-weight:800;color:var(--navy);">
                <div style="font-size:17px;letter-spacing:0.06em;">SAPS</div>
                <div style="font-size:9px;color:var(--muted);">SHAHEEN AIRPORT SERVICES</div>
              </td>
              <td style="width:16%;text-align:center;font-weight:800;">OPERATION</td>
              <td class="saps-banner-title" style="width:50%;">FLIGHT COORDINATION PROFORMA</td>
              <td class="saps-station" style="width:20%;">${renderFieldCell("station", p.station, isCoordEdit)}</td>
            </tr>
          </table>

          <table class="saps-table">
            <tr>
              <td class="saps-label">REC #</td>
              <td>${renderFieldCell("rec_no", p.rec_no, isCoordEdit)}</td>
              <td class="saps-label">REV #</td>
              <td>${renderFieldCell("rev_no", p.rev_no, isCoordEdit)}</td>
              <td class="saps-label">REV DATE</td>
              <td>${renderFieldCell("rev_date", p.rev_date, isCoordEdit)}</td>
              <td class="saps-label">PAGE</td>
              <td>${renderFieldCell("page_no", p.page_no, isCoordEdit)}</td>
            </tr>
          </table>

          <table class="saps-table">
            <tr>
              <td class="saps-label">Flight No</td>
              <td>${renderFieldCell("flight_no", p.flight_no, isCoordEdit)}</td>
              <td class="saps-label">Date</td>
              <td>${renderFieldCell("flight_date", p.flight_date, isCoordEdit)}</td>
              <td class="saps-label">A/C Type</td>
              <td>${renderFieldCell("ac_type", p.ac_type, isCoordEdit)}</td>
              <td class="saps-label">A/C Reg.</td>
              <td>${renderFieldCell("ac_reg", p.ac_reg, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label">STA</td>
              <td>${renderFieldCell("sta", p.sta, isCoordEdit)}</td>
              <td class="saps-label">STD</td>
              <td>${renderFieldCell("std", p.std, isCoordEdit)}</td>
              <td class="saps-label">ATA</td>
              <td>${renderFieldCell("ata", p.ata, isCoordEdit)}</td>
              <td class="saps-label">ATD</td>
              <td>${renderFieldCell("atd", p.atd, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label">BAY</td>
              <td>${renderFieldCell("bay", p.bay, isCoordEdit)}</td>
              <td class="saps-label">Routing</td>
              <td colspan="5">${renderFieldCell("routing", p.routing, isCoordEdit)}</td>
            </tr>
          </table>

          <table class="saps-table">
            <tr>
              <td class="saps-label" colspan="2">Flight Plan submitted to pre Flt at:</td>
              <td colspan="2">${renderFieldCell("flt_plan_submitted_at", p.flt_plan_submitted_at, isCoordEdit)}</td>
              <td class="saps-label">By Mr.</td>
              <td colspan="3">${renderFieldCell("flt_plan_by_mr", p.flt_plan_by_mr, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">Ramp equipment positioned at</td>
              <td colspan="2">${renderFieldCell("ramp_equip_positioned_at", p.ramp_equip_positioned_at, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">Joining Cargo positioned at</td>
              <td colspan="2">${renderFieldCell("joining_cargo_positioned_at", p.joining_cargo_positioned_at, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label">Cargo In</td>
              <td>${renderFieldCell("cargo_in", p.cargo_in, isCoordEdit)}</td>
              <td class="saps-label">Mail In</td>
              <td>${renderFieldCell("mail_in", p.mail_in, isCoordEdit)}</td>
              <td class="saps-label">Cargo Out</td>
              <td>${renderFieldCell("cargo_out", p.cargo_out, isCoordEdit)}</td>
              <td class="saps-label">Mail Out</td>
              <td>${renderFieldCell("mail_out", p.mail_out, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">No of Counters allocated</td>
              <td colspan="2">${renderFieldCell("counters_allocated", p.counters_allocated, isCoordEdit)}</td>
              <td class="saps-label">Open Time</td>
              <td>${renderFieldCell("counters_open_time", p.counters_open_time, isCoordEdit)}</td>
              <td class="saps-label">Close Time</td>
              <td>${renderFieldCell("counters_close_time", p.counters_close_time, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">Dis Pax started at</td>
              <td colspan="2">${renderFieldCell("dis_pax_started_at", p.dis_pax_started_at, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">Dis Pax Completed at</td>
              <td colspan="2">${renderFieldCell("dis_pax_completed_at", p.dis_pax_completed_at, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">Cabin cleaning started at</td>
              <td colspan="2">${renderFieldCell("cabin_cleaning_started_at", p.cabin_cleaning_started_at, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">Cabin Cleaning Completed at</td>
              <td colspan="2">${renderFieldCell("cabin_cleaning_completed_at", p.cabin_cleaning_completed_at, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label">ULD In</td>
              <td>${renderFieldCell("uld_in", p.uld_in, isCoordEdit)}</td>
              <td class="saps-label">ULD Out</td>
              <td>${renderFieldCell("uld_out", p.uld_out, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">Item found during cleaning</td>
              <td colspan="2">${renderFieldCell("item_found_during_cleaning", p.item_found_during_cleaning, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">Offloading started at</td>
              <td colspan="2">${renderFieldCell("offloading_started_at", p.offloading_started_at, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">Offloading finished at</td>
              <td colspan="2">${renderFieldCell("offloading_finished_at", p.offloading_finished_at, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">First bag on belt in Arrival</td>
              <td colspan="2">${renderFieldCell("first_bag_on_belt_at", p.first_bag_on_belt_at, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">Last bag on belt in Arrival</td>
              <td colspan="2">${renderFieldCell("last_bag_on_belt_at", p.last_bag_on_belt_at, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">Loading Started at</td>
              <td colspan="2">${renderFieldCell("loading_started_at", p.loading_started_at, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">Loading finished at</td>
              <td colspan="2">${renderFieldCell("loading_finished_at", p.loading_finished_at, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label">Boarding Started</td>
              <td>${renderFieldCell("boarding_started_at", p.boarding_started_at, isCoordEdit)}</td>
              <td class="saps-label">Completed</td>
              <td>${renderFieldCell("boarding_completed_at", p.boarding_completed_at, isCoordEdit)}</td>
              <td class="saps-label">Pax In</td>
              <td>${renderFieldCell("pax_in", p.pax_in, isCoordEdit)}</td>
              <td class="saps-label">Pax Out</td>
              <td>${renderFieldCell("pax_out", p.pax_out, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">Load Summary presented to Capt at</td>
              <td colspan="2">${renderFieldCell("load_summary_presented_at", p.load_summary_presented_at, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">FLT Docs presented to Purser at</td>
              <td colspan="2">${renderFieldCell("flt_docs_presented_at", p.flt_docs_presented_at, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label">Door Closed</td>
              <td>${renderFieldCell("door_closed_at", p.door_closed_at, isCoordEdit)}</td>
              <td class="saps-label">Push back</td>
              <td colspan="2">${renderFieldCell("push_back_at", p.push_back_at, isCoordEdit)}</td>
              <td class="saps-label">Airborne</td>
              <td colspan="2">${renderFieldCell("airborne_at", p.airborne_at, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label">WCHR Provided</td>
              <td>${renderFieldCell("wchr_provided", p.wchr_provided, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">Used on arrival</td>
              <td>${renderFieldCell("wchr_used_arrival", p.wchr_used_arrival, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">Used at departure</td>
              <td>${renderFieldCell("wchr_used_departure", p.wchr_used_departure, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label">AHL</td>
              <td>${renderFieldCell("ahl", p.ahl, isCoordEdit)}</td>
              <td class="saps-label">OHD</td>
              <td>${renderFieldCell("ohd", p.ohd, isCoordEdit)}</td>
              <td class="saps-label">Rush TAG -ARR</td>
              <td>${renderFieldCell("rush_tag_arr", p.rush_tag_arr, isCoordEdit)}</td>
              <td class="saps-label">DPR</td>
              <td>${renderFieldCell("dpr", p.dpr, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">Total No of Baggage Pcs Loaded</td>
              <td class="saps-label">BAGS</td>
              <td>${renderFieldCell("total_baggage_bags", p.total_baggage_bags, isCoordEdit)}</td>
              <td class="saps-label">RUSH TAG -DEP</td>
              <td>${renderFieldCell("rush_tag_dep", p.rush_tag_dep, isCoordEdit)}</td>
              <td class="saps-label">CREW BAG</td>
              <td>${renderFieldCell("crew_bag", p.crew_bag, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">Detail of INAD / DEPU / DEPA</td>
              <td class="saps-label">ARR</td>
              <td colspan="2">${renderFieldCell("inad_depu_depa_arr", p.inad_depu_depa_arr, isCoordEdit)}</td>
              <td class="saps-label">DEP</td>
              <td colspan="2">${renderFieldCell("inad_depu_depa_dep", p.inad_depu_depa_dep, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">Post Flight Closing By Mr.</td>
              <td colspan="2">${renderFieldCell("post_flight_closing_by_mr", p.post_flight_closing_by_mr, isCoordEdit)}</td>
              <td class="saps-label" colspan="2">Coordinator</td>
              <td colspan="2">${renderFieldCell("coordinator_officer_name", p.coordinator_officer_name, isCoordEdit)}</td>
            </tr>
            <tr>
              <td class="saps-label" colspan="2">Flight In Charge Mr.</td>
              <td colspan="6">${renderFieldCell("flight_in_charge_mr", p.flight_in_charge_mr, isCoordEdit)}</td>
            </tr>
          </table>

          ${renderSignoffSection({
            title: "1. Coordinator Sign-off & Remarks",
            sectionKey: "coordinator",
            visibleSections,
            canEdit: isCoordEdit,
            prefix: "coordinator",
            p,
            remarksLabel: "Remarks of Coordinator:",
          })}

          ${isCreate ? "" : renderSignoffSection({
            title: "2. Airline Representative Review",
            sectionKey: "airline",
            visibleSections,
            canEdit: canAirlineEdit,
            prefix: "airline",
            p,
            remarksLabel: "Remarks of Airline/Feedback:",
            submitBtnId: "btn-submit-airline",
            submitBtnText: "Submit Airline Remarks & Forward to DSM",
          })}

          ${isCreate ? "" : renderSignoffSection({
            title: "3. Duty Station Manager (DSM) Review",
            sectionKey: "dsm",
            visibleSections,
            canEdit: canDsmEdit,
            prefix: "dsm",
            p,
            remarksLabel: "Remarks of DSM:",
            extraHtml: dsmExtra,
            submitBtnId: "btn-submit-dsm",
            submitBtnText: "Confirm Docs & Submit DSM Remarks to DGM",
          })}

          ${isCreate ? "" : renderSignoffSection({
            title: "4. Deputy General Manager (DGM) Review",
            sectionKey: "dgm",
            visibleSections,
            canEdit: canDgmEdit,
            prefix: "dgm",
            p,
            remarksLabel: "Remarks of DGM:",
            submitBtnId: "btn-submit-dgm",
            submitBtnText: "Submit DGM Remarks & Forward to GM",
          })}

          ${isCreate ? "" : renderSignoffSection({
            title: "5. General Manager (GM) Oversight & Remarks",
            sectionKey: "gm",
            visibleSections,
            canEdit: canGmEdit,
            prefix: "gm",
            p,
            remarksLabel: "Remarks of General Manager:",
            hideNameSig: false,
            submitBtnId: "btn-submit-gm",
            submitBtnText: p.status === "AWAITING_GM" ? "Save GM Remarks & Finalize Proforma" : "Save GM Remarks",
          })}
        </div>

        ${auditHtml}
      </main>
    `;
  }

  function collectFields(selectorPrefix = "#proforma-form-root") {
    const data = {};
    const container = document.querySelector(selectorPrefix);
    if (!container) return data;
    container.querySelectorAll("[data-field]").forEach(el => {
      const key = el.getAttribute("data-field");
      if (el.type === "checkbox") {
        data[key] = el.checked;
      } else {
        data[key] = el.value;
      }
    });
    return data;
  }

  async function saveCoordinator(submit) {
    clearFlash();
    const payload = collectFields();
    payload.submit = submit;
    try {
      let res;
      if (state.view === "create") {
        res = await api("/api/proformas", { method: "POST", body: JSON.stringify(payload) });
        setFlash("success", submit ? "Proforma created and submitted to Airline." : "Draft proforma saved.");
      } else {
        res = await api(`/api/proformas/${state.selected.id}`, { method: "PATCH", body: JSON.stringify(payload) });
        setFlash("success", submit && state.selected.status === "DRAFT" ? "Proforma submitted to Airline." : "Coordinator edits saved.");
      }
      await openProforma(res.proforma.id);
    } catch (err) {
      setFlash("error", err.message);
      render();
    }
  }

  async function submitRoleReview(endpoint, fields, successMsg) {
    clearFlash();
    const allFields = collectFields();
    const payload = {};
    fields.forEach(f => {
      if (Object.prototype.hasOwnProperty.call(allFields, f)) {
        payload[f] = allFields[f];
      }
    });
    try {
      await api(`/api/proformas/${state.selected.id}/${endpoint}`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setFlash("success", successMsg);
      await openProforma(state.selected.id);
    } catch (err) {
      setFlash("error", err.message);
      render();
    }
  }

  function bindEvents() {
    const loginForm = document.getElementById("login-form");
    if (loginForm) {
      loginForm.addEventListener("submit", e => {
        e.preventDefault();
        const u = document.getElementById("login-username").value;
        const p = document.getElementById("login-password").value;
        handleLogin(u, p);
      });
    }

    const logoutBtn = document.getElementById("btn-logout");
    if (logoutBtn) logoutBtn.addEventListener("click", handleLogout);

    const openAdminBtn = document.getElementById("btn-open-admin");
    if (openAdminBtn) openAdminBtn.addEventListener("click", () => { clearFlash(); loadAdminUsers(); });

    const backDash = document.getElementById("btn-back-dashboard");
    if (backDash) backDash.addEventListener("click", () => { clearFlash(); loadDashboard(); });

    const backList = document.getElementById("btn-back-list");
    if (backList) backList.addEventListener("click", () => { clearFlash(); loadDashboard(); });

    const createUserForm = document.getElementById("admin-create-user-form");
    if (createUserForm) {
      createUserForm.addEventListener("submit", async e => {
        e.preventDefault();
        clearFlash();
        try {
          await api("/api/admin/users", {
            method: "POST",
            body: JSON.stringify({
              username: document.getElementById("new-username").value,
              password: document.getElementById("new-password").value,
              full_name: document.getElementById("new-fullname").value,
              role: document.getElementById("new-role").value,
              designation: document.getElementById("new-designation").value,
            }),
          });
          setFlash("success", "New user account created successfully.");
          await loadAdminUsers();
        } catch (err) {
          setFlash("error", err.message);
          render();
        }
      });
    }

    document.querySelectorAll(".btn-reset-pw").forEach(btn => {
      btn.addEventListener("click", async () => {
        const uid = btn.getAttribute("data-uid");
        const uname = btn.getAttribute("data-uname");
        const newPw = window.prompt(`Enter new password for "${uname}" (minimum 6 characters):`);
        if (!newPw) return;
        clearFlash();
        try {
          await api(`/api/admin/users/${uid}`, {
            method: "PATCH",
            body: JSON.stringify({ password: newPw }),
          });
          setFlash("success", `Password updated for "${uname}".`);
          await loadAdminUsers();
        } catch (err) {
          setFlash("error", err.message);
          render();
        }
      });
    });

    document.querySelectorAll(".btn-toggle-active").forEach(btn => {
      btn.addEventListener("click", async () => {
        const uid = btn.getAttribute("data-uid");
        const isActive = btn.getAttribute("data-active") === "1";
        clearFlash();
        try {
          await api(`/api/admin/users/${uid}`, {
            method: "PATCH",
            body: JSON.stringify({ is_active: !isActive }),
          });
          setFlash("success", `User account ${isActive ? "disabled" : "enabled"}.`);
          await loadAdminUsers();
        } catch (err) {
          setFlash("error", err.message);
          render();
        }
      });
    });

    document.querySelectorAll(".btn-delete-proforma").forEach(btn => {
      btn.addEventListener("click", async () => {
        const pid = btn.getAttribute("data-id");
        const flight = btn.getAttribute("data-flight");
        if (!window.confirm(`Delete proforma "${flight}" permanently?`)) return;
        clearFlash();
        try {
          await api(`/api/proformas/${pid}`, { method: "DELETE" });
          setFlash("success", `Proforma "${flight}" deleted.`);
          await loadDashboard();
        } catch (err) {
          setFlash("error", err.message);
          render();
        }
      });
    });

    const applyFilter = document.getElementById("btn-apply-filter");
    if (applyFilter) {
      applyFilter.addEventListener("click", () => {
        state.search = document.getElementById("filter-search").value.trim();
        state.statusFilter = document.getElementById("filter-status").value;
        loadDashboard();
      });
    }

    const searchInput = document.getElementById("filter-search");
    if (searchInput) {
      searchInput.addEventListener("keydown", e => {
        if (e.key === "Enter") {
          state.search = searchInput.value.trim();
          state.statusFilter = document.getElementById("filter-status").value;
          loadDashboard();
        }
      });
    }

    const newBtn = document.getElementById("btn-new-proforma");
    if (newBtn) newBtn.addEventListener("click", openNewProforma);

    document.querySelectorAll(".btn-open-proforma").forEach(btn => {
      btn.addEventListener("click", () => openProforma(Number(btn.getAttribute("data-id"))));
    });

    const printBtn = document.getElementById("btn-print-proforma");
    if (printBtn) printBtn.addEventListener("click", () => window.print());

    const draftBtn = document.getElementById("btn-coord-save-draft");
    if (draftBtn) draftBtn.addEventListener("click", () => saveCoordinator(false));

    const submitCoordBtn = document.getElementById("btn-coord-submit");
    if (submitCoordBtn) submitCoordBtn.addEventListener("click", () => saveCoordinator(true));

    const updateCoordBtn = document.getElementById("btn-coord-update");
    if (updateCoordBtn) updateCoordBtn.addEventListener("click", () => saveCoordinator(false));

    const airlineBtn = document.getElementById("btn-submit-airline");
    if (airlineBtn) {
      airlineBtn.addEventListener("click", () => submitRoleReview(
        "airline-review",
        ["airline_name", "airline_signature", "airline_remarks"],
        "Airline remarks submitted and forwarded to DSM."
      ));
    }

    const dsmBtn = document.getElementById("btn-submit-dsm");
    if (dsmBtn) {
      dsmBtn.addEventListener("click", () => submitRoleReview(
        "dsm-review",
        ["dsm_name", "dsm_signature", "dsm_remarks", "dsm_docs_checked_satisfactory"],
        "DSM review submitted and forwarded to DGM."
      ));
    }

    const dgmBtn = document.getElementById("btn-submit-dgm");
    if (dgmBtn) {
      dgmBtn.addEventListener("click", () => submitRoleReview(
        "dgm-review",
        ["dgm_name", "dgm_signature", "dgm_remarks"],
        "DGM review submitted and forwarded to GM."
      ));
    }

    const gmBtn = document.getElementById("btn-submit-gm");
    if (gmBtn) {
      gmBtn.addEventListener("click", () => submitRoleReview(
        "gm-review",
        ["gm_name", "gm_signature", "gm_remarks"],
        "General Manager remarks saved."
      ));
    }
  }

  function render() {
    if (state.view === "loading") {
      root.innerHTML = `<div style="padding:40px;text-align:center;color:var(--muted);">Loading SAPS Proforma Portal...</div>`;
      return;
    }
    if (state.view === "login") {
      root.innerHTML = renderLoginView();
    } else if (state.view === "admin") {
      root.innerHTML = renderAdminView();
    } else if (state.view === "dashboard") {
      root.innerHTML = renderDashboardView();
    } else {
      root.innerHTML = renderProformaView();
    }
    bindEvents();
  }

  bootstrap();
})();
