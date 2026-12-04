"use strict";

const state = {
  user: null,
  meta: null,
  authView: "login",
  patientTab: "book",
  adminTab: "appointments",
  selectedClinicId: null,
  clinics: [],
  packages: [],
  appointments: [],
  adminData: {},
};

const appEl = document.getElementById("app");
const modalRoot = document.getElementById("modal-root");
const toastContainer = document.getElementById("toast-container");

function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(msg, type = "info") {
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.textContent = msg;
  toastContainer.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4200);
}

function closeModal() {
  modalRoot.innerHTML = "";
}

function openModal(title, bodyHtml, { wide = false, onMount = null } = {}) {
  modalRoot.innerHTML = `
    <div class="modal-backdrop" id="modal-backdrop">
      <div class="modal ${wide ? "modal-wide" : ""}" role="dialog" aria-modal="true">
        <div class="modal-header">
          <h3>${esc(title)}</h3>
          <button class="modal-close" id="modal-close-btn" aria-label="Close">&times;</button>
        </div>
        <div class="modal-body" id="modal-body">${bodyHtml}</div>
      </div>
    </div>
  `;
  document.getElementById("modal-close-btn").onclick = closeModal;
  document.getElementById("modal-backdrop").onclick = (e) => {
    if (e.target.id === "modal-backdrop") closeModal();
  };
  if (onMount) onMount(document.getElementById("modal-body"));
}

async function api(url, options = {}) {
  const opts = {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  };
  if (opts.body && typeof opts.body !== "string") {
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function formatDateNice(dateStr) {
  if (!dateStr) return "--";
  const d = new Date(dateStr + "T00:00:00");
  if (Number.isNaN(d.getTime())) return dateStr;
  return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
}

function todayFormatted() {
  return new Date().toLocaleDateString("en-US", {
    weekday: "long",
    day: "2-digit",
    month: "long",
    year: "numeric",
  });
}

function statusBadge(status) {
  const s = (status || "").toLowerCase();
  if (s === "booked") return `<span class="badge badge-booked">Booked</span>`;
  if (s === "confirmed") return `<span class="badge badge-confirmed">Confirmed</span>`;
  if (s === "completed") return `<span class="badge badge-completed">Completed</span>`;
  if (s === "cancelled") return `<span class="badge badge-cancelled">Cancelled</span>`;
  if (s === "paid") return `<span class="badge badge-paid">Paid</span>`;
  if (s === "unpaid") return `<span class="badge badge-unpaid">Unpaid</span>`;
  if (s === "normal") return `<span class="badge badge-normal">Normal</span>`;
  if (s === "high") return `<span class="badge badge-high">High</span>`;
  if (s === "low") return `<span class="badge badge-low">Low</span>`;
  if (s === "new") return `<span class="badge badge-new">NEW</span>`;
  if (s === "available") return `<span class="badge badge-available">AVAILABLE</span>`;
  if (s === "full") return `<span class="badge badge-full">FULL</span>`;
  return `<span class="badge badge-unavailable">${esc(status)}</span>`;
}

// =========================================================================
// SVG Charts
// =========================================================================
function renderGaugeSvg(score) {
  const r = 92;
  const cx = 140;
  const cy = 128;
  const circ = Math.PI * r;
  if (score === null || score === undefined) {
    return `
      <svg width="280" height="168" viewBox="0 0 280 168">
        <path d="M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="#e5edf2" stroke-width="20" stroke-linecap="round"/>
        <text x="${cx}" y="${cy - 24}" text-anchor="middle" font-size="32" font-weight="800" fill="#64748b">--</text>
        <text x="${cx}" y="${cy + 6}" text-anchor="middle" font-size="13" fill="#64748b">No report yet</text>
      </svg>`;
  }
  const color = score >= 80 ? "#16845b" : score >= 60 ? "#d97706" : "#dc2626";
  const label = score >= 80 ? "Excellent" : score >= 60 ? "Fair" : "Needs attention";
  const filled = (Math.max(0, Math.min(100, score)) / 100) * circ;
  return `
    <svg width="280" height="168" viewBox="0 0 280 168">
      <path d="M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="#e5edf2" stroke-width="20" stroke-linecap="round"/>
      <path d="M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="${color}" stroke-width="20" stroke-linecap="round"
            stroke-dasharray="${filled} ${circ}"/>
      <text x="${cx}" y="${cy - 26}" text-anchor="middle" font-size="34" font-weight="800" fill="${color}">${score}</text>
      <text x="${cx}" y="${cy - 2}" text-anchor="middle" font-size="12" fill="#64748b">health score / 100</text>
      <text x="${cx}" y="${cy + 24}" text-anchor="middle" font-size="13" font-weight="700" fill="${color}">${label}</text>
    </svg>`;
}

function renderLineChartSvg(points, title, { unit = "", low = null, high = null, color = "#0f766e" } = {}) {
  const width = 760;
  const height = 270;
  if (!points || points.length === 0) {
    return `<svg viewBox="0 0 ${width} ${height}" width="100%" height="260">
      <text x="20" y="26" font-size="15" font-weight="700" fill="#123b4a">${esc(title)}</text>
      <text x="${width / 2}" y="${height / 2}" text-anchor="middle" font-size="14" fill="#64748b">No data available yet</text>
    </svg>`;
  }
  const left = 64, right = width - 30, top = 54, bottom = height - 42;
  const values = points.map((p) => Number(p.value));
  let loV = Math.min(...values);
  let hiV = Math.max(...values);
  if (low !== null && low !== undefined) loV = Math.min(loV, low);
  if (high !== null && high !== undefined) hiV = Math.max(hiV, high);
  if (hiV === loV) hiV = loV + 1;
  const pad = (hiV - loV) * 0.15;
  loV -= pad;
  hiV += pad;
  if (Math.min(...values) >= 0 && loV < 0) loV = 0;

  const yOf = (v) => bottom - ((v - loV) / (hiV - loV)) * (bottom - top);
  const xOf = (i) => (points.length === 1 ? (left + right) / 2 : left + (i * (right - left)) / (points.length - 1));

  let band = "";
  if (low !== null && high !== null && low !== undefined && high !== undefined) {
    const yTop = yOf(Math.min(high, hiV));
    const yBot = yOf(Math.max(low, loV));
    band = `<rect x="${left}" y="${yTop}" width="${right - left}" height="${Math.max(0, yBot - yTop)}" fill="#e3f6ec"/>
            <text x="${right - 6}" y="${yTop + 13}" text-anchor="end" font-size="10" fill="#16845b" font-weight="600">normal range</text>`;
  }

  let grid = "";
  for (let g = 0; g < 5; g++) {
    const val = loV + ((hiV - loV) * g) / 4;
    const y = yOf(val);
    const lbl = hiV - loV >= 5 ? val.toFixed(0) : val.toFixed(1);
    grid += `<line x1="${left}" y1="${y}" x2="${right}" y2="${y}" stroke="#e7eef3" stroke-dasharray="3 3"/>
             <text x="${left - 8}" y="${y + 4}" text-anchor="end" font-size="10" fill="#64748b">${lbl}</text>`;
  }

  let poly = "";
  if (points.length > 1) {
    const pts = points.map((p, i) => `${xOf(i)},${yOf(Number(p.value))}`).join(" ");
    poly = `<polyline fill="none" stroke="${color}" stroke-width="3" points="${pts}"/>`;
  }

  const dots = points
    .map((p, i) => {
      const x = xOf(i);
      const y = yOf(Number(p.value));
      return `<circle cx="${x}" cy="${y}" r="5.5" fill="#fff" stroke="${color}" stroke-width="3"/>
              <text x="${x}" y="${y - 12}" text-anchor="middle" font-size="11" font-weight="700" fill="#123b4a">${Number(p.value)}</text>
              <text x="${x}" y="${bottom + 18}" text-anchor="middle" font-size="10" fill="#64748b">${esc(p.label)}</text>`;
    })
    .join("");

  return `<svg viewBox="0 0 ${width} ${height}" width="100%" height="260">
    <text x="20" y="26" font-size="15" font-weight="700" fill="#123b4a">${esc(title)}</text>
    ${unit ? `<text x="${left - 8}" y="${top - 16}" text-anchor="end" font-size="10" font-weight="700" fill="#64748b">${esc(unit)}</text>` : ""}
    ${band}${grid}${poly}${dots}
  </svg>`;
}

function renderBarChartSvg(items, title) {
  const width = 620;
  const height = 260;
  if (!items || items.length === 0) {
    return `<svg viewBox="0 0 ${width} ${height}" width="100%" height="250">
      <text x="16" y="26" font-size="15" font-weight="700" fill="#123b4a">${esc(title)}</text>
      <text x="${width / 2}" y="${height / 2}" text-anchor="middle" font-size="14" fill="#64748b">No bookings yet</text>
    </svg>`;
  }
  const palette = ["#0f766e", "#14b8a6", "#2563eb", "#d97706", "#7c3aed", "#0891b2", "#db2777"];
  const left = 30, right = width - 20, top = 50, bottom = height - 45;
  const maxVal = Math.max(...items.map((d) => d.count), 1);
  const step = (right - left) / items.length;
  const barW = Math.max(16, Math.min(40, step * 0.62));

  let grid = "";
  for (let g = 0; g < 5; g++) {
    const y = bottom - (g * (bottom - top)) / 4;
    grid += `<line x1="${left}" y1="${y}" x2="${right}" y2="${y}" stroke="#e7eef3" stroke-dasharray="3 3"/>`;
  }

  const bars = items
    .map((d, i) => {
      const x = left + i * step + (step - barW) / 2;
      const barH = (d.count / maxVal) * (bottom - top - 10);
      const y = bottom - barH;
      const col = palette[i % palette.length];
      const lbl = d.package.length > 10 ? d.package.slice(0, 9) + "…" : d.package;
      return `<rect x="${x}" y="${y}" width="${barW}" height="${barH}" rx="4" fill="${col}"/>
              <text x="${x + barW / 2}" y="${y - 6}" text-anchor="middle" font-size="11" font-weight="700" fill="#123b4a">${d.count}</text>
              <text x="${x + barW / 2}" y="${bottom + 18}" text-anchor="middle" font-size="10" fill="#64748b">${esc(lbl)}</text>`;
    })
    .join("");

  return `<svg viewBox="0 0 ${width} ${height}" width="100%" height="250">
    <text x="16" y="26" font-size="15" font-weight="700" fill="#123b4a">${esc(title)}</text>
    ${grid}${bars}
  </svg>`;
}

// =========================================================================
// Auth Screens
// =========================================================================
function renderAuth() {
  let formHtml = "";
  if (state.authView === "login") {
    formHtml = `
      <h2>Welcome back</h2>
      <p class="muted">Sign in to continue to your dashboard</p>
      <form id="login-form">
        <div class="field">
          <label for="login-username">Username</label>
          <input class="input" id="login-username" required autocomplete="username" />
        </div>
        <div class="field">
          <label for="login-password">Password</label>
          <input class="input" id="login-password" type="password" required autocomplete="current-password" />
        </div>
        <label style="display:flex;align-items:center;gap:8px;font-size:13px;color:var(--grey);margin-bottom:16px;cursor:pointer;">
          <input type="checkbox" id="toggle-login-pw" /> Show password
        </label>
        <button class="btn btn-primary btn-block" type="submit">➜ Login</button>
      </form>
      <div style="display:flex;flex-direction:column;gap:8px;margin-top:10px;">
        <button class="btn btn-orange btn-block" id="goto-forgot">? Forgot Password?</button>
        <button class="btn btn-accent btn-block" id="goto-register">✎ New patient? Register here</button>
      </div>
    `;
  } else if (state.authView === "register") {
    formHtml = `
      <h2>Create account</h2>
      <p class="muted">Register as a new patient</p>
      <form id="register-form">
        <div class="field"><label>Name</label><input class="input" id="reg-name" required /></div>
        <div class="field"><label>Username</label><input class="input" id="reg-username" required /></div>
        <div class="field"><label>Password (min 8 chars)</label><input class="input" id="reg-password" type="password" minlength="8" required /></div>
        <div class="form-grid">
          <div class="field"><label>Age</label><input class="input" id="reg-age" type="number" min="1" max="119" required /></div>
          <div class="field"><label>Phone (10 digits)</label><input class="input" id="reg-phone" maxlength="10" required /></div>
        </div>
        <button class="btn btn-primary btn-block" type="submit">✎ Register</button>
      </form>
      <button class="btn btn-slate btn-block" style="margin-top:10px;" id="goto-login">Back to login</button>
    `;
  } else {
    formHtml = `
      <h2>Reset password</h2>
      <p class="muted">Verify your registered phone number to reset password</p>
      <form id="forgot-form">
        <div class="field"><label>Username</label><input class="input" id="fp-username" required /></div>
        <div class="field"><label>Registered phone (10 digits)</label><input class="input" id="fp-phone" maxlength="10" required /></div>
        <div class="field"><label>New password (min 8 chars)</label><input class="input" id="fp-new" type="password" minlength="8" required /></div>
        <div class="field"><label>Confirm password</label><input class="input" id="fp-confirm" type="password" minlength="8" required /></div>
        <button class="btn btn-primary btn-block" type="submit">✔ Reset Password</button>
      </form>
      <button class="btn btn-slate btn-block" style="margin-top:10px;" id="goto-login">Back to login</button>
    `;
  }

  appEl.innerHTML = `
    <div class="auth-wrapper">
      <aside class="auth-hero">
        <div class="auth-hero-main">
          <div class="hero-badge">✚</div>
          <h1>Health Check-Up<br/>System</h1>
          <p class="subtitle">Your health journey, organized.</p>
          <ul class="hero-features">
            <li><span class="check">✓</span> Easy appointment booking</li>
            <li><span class="check">✓</span> Home sample collection</li>
            <li><span class="check">✓</span> Reports, trends and health score</li>
            <li><span class="check">✓</span> Wellness tracker and reminders</li>
          </ul>
        </div>
        <div class="hero-footer">HEALTH CHECK-UP SYSTEM • PATIENT CARE PORTAL</div>
      </aside>
      <main class="auth-form-area">
        <div class="auth-card">${formHtml}</div>
      </main>
    </div>
  `;

  if (state.authView === "login") {
    document.getElementById("toggle-login-pw").onchange = (e) => {
      document.getElementById("login-password").type = e.target.checked ? "text" : "password";
    };
    document.getElementById("goto-forgot").onclick = () => { state.authView = "forgot"; renderAuth(); };
    document.getElementById("goto-register").onclick = () => { state.authView = "register"; renderAuth(); };
    document.getElementById("login-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await api("/api/login", {
          method: "POST",
          body: {
            username: document.getElementById("login-username").value.trim(),
            password: document.getElementById("login-password").value,
          },
        });
        state.user = res.user;
        await loadAppAfterAuth();
      } catch (err) {
        showToast(err.message, "error");
      }
    };
  } else if (state.authView === "register") {
    document.getElementById("goto-login").onclick = () => { state.authView = "login"; renderAuth(); };
    document.getElementById("register-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await api("/api/register", {
          method: "POST",
          body: {
            name: document.getElementById("reg-name").value,
            username: document.getElementById("reg-username").value,
            password: document.getElementById("reg-password").value,
            age: document.getElementById("reg-age").value,
            phone: document.getElementById("reg-phone").value,
          },
        });
        showToast(res.message, "success");
        state.authView = "login";
        renderAuth();
      } catch (err) {
        showToast(err.message, "error");
      }
    };
  } else {
    document.getElementById("goto-login").onclick = () => { state.authView = "login"; renderAuth(); };
    document.getElementById("forgot-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await api("/api/forgot-password", {
          method: "POST",
          body: {
            username: document.getElementById("fp-username").value,
            phone: document.getElementById("fp-phone").value,
            new_password: document.getElementById("fp-new").value,
            confirm: document.getElementById("fp-confirm").value,
          },
        });
        showToast(res.message, "success");
        state.authView = "login";
        renderAuth();
      } catch (err) {
        showToast(err.message, "error");
      }
    };
  }
}

async function logout() {
  await api("/api/logout", { method: "POST" }).catch(() => {});
  state.user = null;
  state.authView = "login";
  state.patientTab = "book";
  state.adminTab = "appointments";
  state.selectedClinicId = null;
  renderAuth();
}

function renderTopbar(title, subtitle) {
  return `
    <header class="topbar">
      <div class="topbar-left">
        <div class="topbar-logo">✚</div>
        <div>
          <h1 class="topbar-title">${esc(title)}</h1>
          <p class="topbar-sub">${esc(subtitle)}</p>
        </div>
      </div>
      <div class="topbar-right">
        <span class="topbar-date">${esc(todayFormatted())}</span>
        <button class="btn btn-red" id="logout-btn">↪ Logout</button>
      </div>
    </header>
  `;
}

// =========================================================================
// Shared Modals (FAQ, Support, Doctors, Report, QR, Results, Change Password)
// =========================================================================
function openFaqModal() {
  const items = state.meta.faq
    .map((f) => `<div style="margin-bottom:12px;"><strong style="color:var(--dark);">${esc(f.q)}</strong><div class="muted-text">${esc(f.a)}</div></div>`)
    .join("");
  openModal("Help / FAQ", items + `<button class="btn btn-slate" onclick="closeModal()">Close</button>`);
}

function openSupportModal() {
  openModal("Support / Feedback", `
    <p class="muted-text">Describe a question, issue, or suggestion for our care team.</p>
    <form id="support-form">
      <div class="field"><label>Subject</label><input class="input" id="sup-subj" required /></div>
      <div class="field"><label>Message</label><textarea class="textarea" id="sup-body" rows="5" required></textarea></div>
      <button class="btn btn-primary" type="submit">Submit</button>
    </form>
  `, {
    onMount: (root) => {
      root.querySelector("#support-form").onsubmit = async (e) => {
        e.preventDefault();
        try {
          const res = await api("/api/support", {
            method: "POST",
            body: {
              subject: root.querySelector("#sup-subj").value,
              body: root.querySelector("#sup-body").value,
            },
          });
          showToast(res.message, "success");
          closeModal();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    },
  });
}

function openChangePasswordModal() {
  openModal("Change Password", `
    <form id="modal-cp-form">
      <div class="field"><label>Old password</label><input class="input" id="mcp-old" type="password" required /></div>
      <div class="field"><label>New password (min 8)</label><input class="input" id="mcp-new" type="password" minlength="8" required /></div>
      <div class="field"><label>Confirm password</label><input class="input" id="mcp-confirm" type="password" minlength="8" required /></div>
      <button class="btn btn-primary" type="submit">✔ Save Password</button>
    </form>
  `, {
    onMount: (root) => {
      root.querySelector("#modal-cp-form").onsubmit = async (e) => {
        e.preventDefault();
        try {
          const res = await api("/api/change-password", {
            method: "POST",
            body: {
              old_password: root.querySelector("#mcp-old").value,
              new_password: root.querySelector("#mcp-new").value,
              confirm: root.querySelector("#mcp-confirm").value,
            },
          });
          showToast(res.message, "success");
          closeModal();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    },
  });
}

function doctorInitials(name) {
  const parts = String(name || "")
    .replace(/^Dr\.?\s*/i, "")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (!parts.length) return "DR";
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

async function openDoctorsModal() {
  try {
    const [{ doctors }, clinicsRes] = await Promise.all([api("/api/doctors"), api("/api/clinics")]);
    if (!doctors.length) {
      openModal("Doctors / Consultation Information", `<p class="muted-text">No doctor information has been added yet.</p>`);
      return;
    }
    const clinics = clinicsRes.clinics || [];
    const clinicOpts = clinics
      .map((c) => `<option value="${c.id}">${esc(c.name)} (${esc(c.area)})</option>`)
      .join("");

    openModal("Doctors & Consultation Directory", `
      <div class="inline-bar" style="justify-content:space-between;">
        <div class="muted-text">Showing <strong id="doc-count">${doctors.length}</strong> specialist(s) across our clinics.</div>
        <select class="select" id="doc-clinic-filter">
          <option value="all">All Clinics (${doctors.length} doctors)</option>
          ${clinicOpts}
        </select>
      </div>
      <div class="doctor-grid" id="doc-cards-grid"></div>
    `, {
      wide: true,
      onMount: (root) => {
        const filter = root.querySelector("#doc-clinic-filter");
        const grid = root.querySelector("#doc-cards-grid");
        const countEl = root.querySelector("#doc-count");
        function drawCards() {
          const val = filter.value;
          const list = val === "all" ? doctors : doctors.filter((d) => String(d.clinic_id) === val);
          countEl.textContent = String(list.length);
          grid.innerHTML = list.map((d) => `
            <div class="doctor-card">
              <div class="doctor-card-head">
                <div class="doc-avatar">${esc(doctorInitials(d.name))}</div>
                <div>
                  <div style="font-weight:700;font-size:15.5px;color:var(--dark);">${esc(d.name)}</div>
                  <div class="muted-text" style="font-size:12.5px;">${esc(d.qualification || "Medical Consultant")}</div>
                </div>
              </div>
              <div class="doc-meta-row">
                <span class="chip">${esc(d.specialization)}</span>
                <span class="chip chip-clinic">🏥 ${esc(d.clinic_name)}${d.clinic_area ? ` • ${esc(d.clinic_area)}` : ""}</span>
              </div>
              <div style="font-size:13px;color:#334155;">${esc(d.consultation_info || "General consultation available.")}</div>
              <div class="muted-text" style="font-size:12.5px;border-top:1px solid #eef4f8;padding-top:8px;">
                <strong>Hours:</strong> ${esc(d.availability || "By appointment")} &nbsp;|&nbsp; <strong>Phone:</strong> ${esc(d.phone || "—")}
              </div>
            </div>
          `).join("") || `<p class="muted-text">No doctors listed for this clinic yet.</p>`;
        }
        filter.onchange = drawCards;
        drawCards();
      },
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function openReportModal(apptId) {
  try {
    const rep = await api(`/api/appointments/${apptId}/report`);
    const a = rep.appointment;
    const rows = rep.items.map((it) => `
      <tr>
        <td><strong>${esc(it.test)}</strong></td>
        <td>${esc(it.value)}</td>
        <td>${esc(it.unit)}</td>
        <td>${esc(it.range)}</td>
        <td>${statusBadge(it.result)}</td>
      </tr>
    `).join("");
    openModal(`Health Check-Up Report (#${apptId})`, `
      <div class="helper-box">
        <strong>${esc(a.patient_name)}</strong> | ${esc(a.package)} | ${esc(a.date)} (${esc(a.slot)})<br/>
        Clinic: ${esc(a.clinic_name)} | Doctor: ${esc(a.doctor_name)} | Staff: ${esc(a.staff_name)}
      </div>
      <div class="table-wrap" style="margin-bottom:14px;">
        <table>
          <thead><tr><th>Test</th><th>Value</th><th>Unit</th><th>Normal Range</th><th>Result</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
      <p><strong>Doctor / Staff remarks:</strong> ${esc(a.remarks || "-")}</p>
      <p class="muted-text">Reference ranges are for informational review with your doctor.</p>
      <div class="inline-bar" style="margin-top:12px;">
        <a class="btn btn-primary" href="/api/appointments/${apptId}/export/report.pdf" download="report_${apptId}.pdf">⇩ Export PDF</a>
        <a class="btn btn-blue" href="/api/appointments/${apptId}/export/report.txt" download="report_${apptId}.txt">⇩ Export TXT</a>
        <button class="btn btn-accent" id="rep-qr-btn">◉ Show QR Ticket</button>
      </div>
    `, {
      wide: true,
      onMount: (root) => {
        root.querySelector("#rep-qr-btn").onclick = () => openQrTicketModal(apptId);
      },
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function openQrTicketModal(apptId) {
  const appts = state.appointments.length ? state.appointments : (await api("/api/appointments")).appointments;
  const a = appts.find((x) => x.id === apptId);
  if (!a) return;
  openModal("Appointment Ticket", `
    <div class="grid-2" style="align-items:center;">
      <div>
        <p><strong>Patient:</strong> ${esc(a.patient_name)}</p>
        <p><strong>Appointment:</strong> #${a.id} &nbsp; <strong>Token:</strong> ${esc(a.token)}</p>
        <p><strong>Clinic:</strong> ${esc(a.clinic_name)}</p>
        <p><strong>Package:</strong> ${esc(a.package)}</p>
        <p><strong>Date / Slot:</strong> ${esc(a.date)} / ${esc(a.slot)}</p>
        <p><strong>Status:</strong> ${statusBadge(a.status)}</p>
        <p><strong>Assigned Staff:</strong> ${esc(a.staff_name)}</p>
      </div>
      <div style="text-align:center;">
        <img src="/api/appointments/${apptId}/qr?t=${Date.now()}" alt="QR Ticket" style="max-width:210px;border:1px solid var(--border);border-radius:10px;padding:8px;background:#fff;" />
        <div class="muted-text" style="margin-top:6px;">Scan at clinic reception</div>
      </div>
    </div>
  `);
}

function openEnterResultsModal(appt, onSaved) {
  const pkg = state.packages.find((p) => p.name === appt.package);
  const tests = pkg ? pkg.tests : Object.keys(state.meta.normal_ranges);
  const fieldsHtml = tests.map((t) => {
    const r = state.meta.normal_ranges[t] || { unit: "", low: "", high: "" };
    return `
      <div class="field">
        <label>${esc(t)} (${esc(r.unit)}, normal ${r.low}–${r.high})</label>
        <input class="input res-test-input" data-test="${esc(t)}" type="number" step="any" min="0" required />
      </div>`;
  }).join("");

  openModal(`Enter Results - Appointment #${appt.id}`, `
    <div class="helper-box"><strong>${esc(appt.patient_name)}</strong> | ${esc(appt.package)} | ${esc(appt.date)} (${esc(appt.slot)})</div>
    <form id="results-form">
      <div class="form-grid">${fieldsHtml}</div>
      <div class="field"><label>Doctor's remarks</label><input class="input" id="res-remarks" /></div>
      <button class="btn btn-green" type="submit">✔ Save Report</button>
    </form>
  `, {
    wide: true,
    onMount: (root) => {
      root.querySelector("#results-form").onsubmit = async (e) => {
        e.preventDefault();
        const values = {};
        root.querySelectorAll(".res-test-input").forEach((inp) => {
          values[inp.dataset.test] = parseFloat(inp.value);
        });
        try {
          const res = await api(`/api/appointments/${appt.id}/results`, {
            method: "POST",
            body: { values, remarks: root.querySelector("#res-remarks").value },
          });
          if (res.abnormal && res.abnormal.length) {
            showToast(`${res.message} (${res.abnormal.length} out-of-range: ${res.abnormal.join(", ")})`, "warn");
          } else {
            showToast(res.message + " All values within illustrative ranges.", "success");
          }
          closeModal();
          onSaved();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    },
  });
}

// =========================================================================
// Patient Portal
// =========================================================================
async function loadPatientPortal() {
  const [dash, apptsRes, clinicsRes, pkgsRes] = await Promise.all([
    api("/api/patient/dashboard"),
    api("/api/appointments"),
    api("/api/clinics"),
    api("/api/packages"),
  ]);
  state.patientDash = dash;
  state.appointments = apptsRes.appointments;
  state.clinics = clinicsRes.clinics;
  state.packages = pkgsRes.packages;
  if (!state.selectedClinicId && state.clinics.length) {
    state.selectedClinicId = state.clinics[0].id;
  }
  renderPatientPortal();
}

function renderPatientPortal() {
  const u = state.user;
  const dash = state.patientDash;
  const stats = dash.stats;
  const tomorrow = state.meta.tomorrow;
  const tomorrowAppts = dash.upcoming.filter((a) => a.date === tomorrow);

  let reminderHtml = "";
  if (dash.upcoming.length) {
    const text = tomorrowAppts.length
      ? "Your check-up is tomorrow! " + tomorrowAppts.map((r) => `#${r.id} ${r.package} at ${r.slot}`).join(" | ")
      : "Upcoming reminder: " + dash.upcoming.slice(0, 2).map((r) => `#${r.id} ${r.package} on ${r.date} at ${r.slot}`).join(" | ");
    reminderHtml = `<div class="banner banner-reminder">⏰ ${esc(text)}</div>`;
  }

  const unread = dash.unread_notifications || 0;
  const tabs = [
    ["book", "Book Check-Up"],
    ["appointments", "My Appointments"],
    ["bmi", "BMI Calculator"],
    ["wellness", "Wellness Tracker"],
    ["insights", "Health Insights"],
    ["password", "Change Password"],
  ];

  appEl.innerHTML = `
    ${renderTopbar("Welcome, " + u.name, "Patient Dashboard")}
    <main class="container">
      <div class="banner banner-tip">♥ Health tip: ${esc(dash.tip)}</div>
      ${reminderHtml}
      <div class="toolbar">
        <button class="btn btn-sky" id="btn-faq">? Help / FAQ</button>
        <button class="btn btn-orange" id="btn-support">☎ Support</button>
        <button class="btn btn-indigo" id="btn-cmp-pkgs">⇄ Compare Packages</button>
        <button class="btn btn-cyan" id="btn-cmp-clinics">⇄ Compare Clinics</button>
        <button class="btn btn-purple" id="btn-cmp-reports">⇄ Compare Reports</button>
        <button class="btn btn-primary" id="btn-profile">☺ Profile / Emergency Contact</button>
        <button class="btn btn-orange" id="btn-history">⌛ Appointment History</button>
        <button class="btn btn-cyan" id="btn-med-hist">✚ Medical History</button>
        <button class="btn btn-blue" id="btn-doctors">⚕ View Doctors</button>
        <button class="btn btn-pink" id="btn-notifs">✉ Notifications${unread ? ` (${unread})` : ""}</button>
      </div>

      <div class="stats-grid">
        <div class="stat-card"><div class="stat-bar" style="background:var(--blue)"></div><div class="stat-body"><div><div class="stat-value" style="color:var(--blue)">${stats.total}</div><div class="stat-label">Total bookings</div></div><div class="stat-icon" style="background:#dbeafe;color:var(--blue)">▦</div></div></div>
        <div class="stat-card"><div class="stat-bar" style="background:var(--green)"></div><div class="stat-body"><div><div class="stat-value" style="color:var(--green)">${stats.completed}</div><div class="stat-label">Completed check-ups</div></div><div class="stat-icon" style="background:#dcfce7;color:var(--green)">✔</div></div></div>
        <div class="stat-card"><div class="stat-bar" style="background:var(--orange)"></div><div class="stat-body"><div><div class="stat-value" style="color:var(--orange)">${stats.unpaid}</div><div class="stat-label">Unpaid bills</div></div><div class="stat-icon" style="background:#ffedd5;color:var(--orange)">₹</div></div></div>
        <div class="stat-card"><div class="stat-bar" style="background:var(--purple)"></div><div class="stat-body"><div><div class="stat-value" style="color:var(--purple)">${stats.health_score === null ? "--" : stats.health_score + "/100"}</div><div class="stat-label">Health score</div></div><div class="stat-icon" style="background:#ede9fe;color:var(--purple)">♥</div></div></div>
        <div class="stat-card"><div class="stat-bar" style="background:var(--indigo)"></div><div class="stat-body"><div><div class="stat-value" style="color:var(--indigo)">${esc(formatDateNice(stats.next_date))}</div><div class="stat-label">Next check-up</div></div><div class="stat-icon" style="background:#e0e7ff;color:var(--indigo)">➜</div></div></div>
      </div>

      <div class="tabs">
        ${tabs.map(([id, lbl]) => `<button class="tab-btn ${state.patientTab === id ? "active" : ""}" data-tab="${id}">${esc(lbl)}</button>`).join("")}
      </div>

      <div id="patient-tab-content"></div>
    </main>
  `;

  document.getElementById("logout-btn").onclick = logout;
  document.getElementById("btn-faq").onclick = openFaqModal;
  document.getElementById("btn-support").onclick = openSupportModal;
  document.getElementById("btn-cmp-pkgs").onclick = openComparePackagesModal;
  document.getElementById("btn-cmp-clinics").onclick = openCompareClinicsModal;
  document.getElementById("btn-cmp-reports").onclick = openCompareReportsModal;
  document.getElementById("btn-profile").onclick = openProfileModal;
  document.getElementById("btn-history").onclick = openAppointmentHistoryModal;
  document.getElementById("btn-med-hist").onclick = openMedicalHistoryModal;
  document.getElementById("btn-doctors").onclick = openDoctorsModal;
  document.getElementById("btn-notifs").onclick = openNotificationsModal;

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.onclick = () => {
      state.patientTab = btn.dataset.tab;
      renderPatientPortal();
    };
  });

  renderPatientTab();
}

async function renderPatientTab() {
  const container = document.getElementById("patient-tab-content");
  if (!container) return;

  try {
    if (state.patientTab === "book") {
      await renderBookingTab(container);
    } else if (state.patientTab === "appointments") {
      renderMyAppointmentsTab(container);
    } else if (state.patientTab === "bmi") {
      renderBmiTab(container);
    } else if (state.patientTab === "wellness") {
      await renderWellnessTab(container);
    } else if (state.patientTab === "insights") {
      await renderInsightsTab(container);
    } else if (state.patientTab === "password") {
      renderChangePasswordTab(container);
    }
  } catch (err) {
    showToast(err.message, "error");
    container.innerHTML = `<div class="card"><p style="color:var(--red);">${esc(err.message)}</p></div>`;
  }
}

async function renderBookingTab(container) {
  const clinicOptions = state.clinics
    .map((c) => `<option value="${c.id}" ${c.id === state.selectedClinicId ? "selected" : ""}>${esc(c.name)} - ${esc(c.area)}</option>`)
    .join("");
  const interestOptions = Object.keys(state.meta.interest_map)
    .map((k) => `<option value="${esc(k)}">${esc(k)}</option>`)
    .join("");

  container.innerHTML = `
    <div class="grid-2">
      <div class="card">
        <h3>✚ Book Check-Up Appointment</h3>
        <div class="field">
          <label>Select Clinic</label>
          <div style="display:flex;gap:8px;">
            <select class="select" id="bk-clinic">${clinicOptions}</select>
            <button class="btn btn-cyan" type="button" id="bk-cmp-clinics">⇄ Compare</button>
          </div>
        </div>
        <div class="helper-box" id="bk-clinic-info"></div>

        <div class="field">
          <label>Package Helper (choose your interest)</label>
          <select class="select" id="bk-interest">
            <option value="">-- Optional: recommend a package --</option>
            ${interestOptions}
          </select>
        </div>

        <div class="field">
          <label>Select Package</label>
          <select class="select" id="bk-package"></select>
        </div>
        <div class="helper-box" id="bk-pkg-info">Choose a package to see price and tests.</div>

        <div class="field">
          <label>Check-up Location</label>
          <div class="radio-group">
            <label class="radio-pill"><input type="radio" name="bk-mode" value="Clinic" checked /> <span>Clinic / Hospital</span></label>
            <label class="radio-pill"><input type="radio" name="bk-mode" value="Home Collection" id="bk-mode-home" /> <span>Home Sample Collection</span></label>
          </div>
          <div class="muted-text" id="bk-price-note" style="margin-top:6px;"></div>
        </div>

        <div class="field">
          <label>Home Collection Address</label>
          <input class="input" id="bk-address" placeholder="Required for Home Sample Collection" disabled />
        </div>

        <div class="form-grid">
          <div class="field">
            <label>Discount Coupon (optional)</label>
            <input class="input" id="bk-coupon" placeholder="Try HEALTH10 for 10% off" />
          </div>
          <div class="field">
            <label>Date (YYYY-MM-DD)</label>
            <input class="input" id="bk-date" type="date" min="${esc(state.meta.today)}" value="${esc(state.meta.tomorrow)}" />
          </div>
        </div>

        <div class="field">
          <label>Time Slot</label>
          <select class="select" id="bk-slot"></select>
        </div>

        <div class="helper-box" id="bk-total-preview"></div>
        <button class="btn btn-primary btn-block" id="bk-submit">✚ Book Appointment</button>
        <p class="muted-text" style="margin-top:10px;">Appointments remain 'Booked' until the admin confirms them. Confirmed status appears in My Appointments.</p>
      </div>

      <div class="card">
        <h3>▦ Slot Availability for Selected Date</h3>
        <p class="muted-text">Each clinic accepts up to ${state.meta.max_per_slot} bookings per time slot.</p>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Time Slot</th><th>Booked</th><th>Available</th><th>Status</th></tr></thead>
            <tbody id="bk-slot-tbody"></tbody>
          </table>
        </div>
      </div>
    </div>
  `;

  const clinicSel = document.getElementById("bk-clinic");
  const pkgSel = document.getElementById("bk-package");
  const interestSel = document.getElementById("bk-interest");
  const addrInput = document.getElementById("bk-address");
  const couponInput = document.getElementById("bk-coupon");
  const dateInput = document.getElementById("bk-date");
  const slotSel = document.getElementById("bk-slot");
  let clinicPkgs = [];

  function getSelectedPkg() {
    return clinicPkgs.find((p) => p.name === pkgSel.value) || null;
  }

  function updateSummaryAndMode() {
    const pkg = getSelectedPkg();
    const mode = document.querySelector('input[name="bk-mode"]:checked').value;
    const homeRadio = document.getElementById("bk-mode-home");
    if (!pkg) {
      document.getElementById("bk-pkg-info").textContent = "Choose a package to see price and tests.";
      document.getElementById("bk-price-note").textContent = "";
      document.getElementById("bk-total-preview").textContent = "Select a package to see total.";
      return;
    }
    const cheapText = pkg.cheapest
      ? `<br/><span style="color:var(--green);font-weight:600;">Lowest price: Rs. ${pkg.cheapest.price.toFixed(0)} at ${esc(pkg.cheapest.clinic)} (${esc(pkg.cheapest.area)})</span>`
      : "";
    document.getElementById("bk-pkg-info").innerHTML = `
      <strong>Price at this clinic:</strong> Rs. ${pkg.price.toFixed(0)}<br/>
      <strong>Tests:</strong> ${esc(pkg.tests.join(", "))}${cheapText}
    `;

    if (!pkg.home_eligible) {
      homeRadio.disabled = true;
      if (mode === "Home Collection") {
        document.querySelector('input[name="bk-mode"][value="Clinic"]').checked = true;
      }
      document.getElementById("bk-price-note").innerHTML = `<span style="color:var(--orange);font-weight:600;">Clinic: Rs. ${pkg.price.toFixed(0)} | Home collection unavailable (includes clinic-only test: ${esc(pkg.clinic_only_tests.join(", "))}).</span>`;
    } else {
      homeRadio.disabled = false;
      document.getElementById("bk-price-note").innerHTML = `<span style="color:var(--primary);font-weight:600;">Clinic: Rs. ${pkg.price.toFixed(0)} | Home collection: Rs. ${(pkg.price + state.meta.home_collection_fee).toFixed(0)} (includes Rs. ${state.meta.home_collection_fee} fee)</span>`;
    }

    const activeMode = document.querySelector('input[name="bk-mode"]:checked').value;
    addrInput.disabled = activeMode !== "Home Collection";

    const couponCode = couponInput.value.trim().toUpperCase();
    const discount = couponCode === "HEALTH10" ? Math.round(pkg.price * 0.1 * 100) / 100 : 0;
    const homeFee = activeMode === "Home Collection" ? state.meta.home_collection_fee : 0;
    const total = pkg.price - discount + homeFee;
    document.getElementById("bk-total-preview").innerHTML = `
      <strong>Estimated Total:</strong> Rs. ${total.toFixed(2)}
      ${discount ? ` (includes 10% HEALTH10 discount: -Rs. ${discount.toFixed(2)})` : ""}
      ${homeFee ? ` (+ Rs. ${homeFee} home collection fee)` : ""}
    `;
  }

  async function refreshClinic() {
    state.selectedClinicId = parseInt(clinicSel.value, 10);
    const c = state.clinics.find((x) => x.id === state.selectedClinicId);
    const [res, docRes] = await Promise.all([
      api(`/api/clinics/${state.selectedClinicId}/packages`),
      api(`/api/doctors?clinic_id=${state.selectedClinicId}`),
    ]);
    const clinicDocs = docRes.doctors || [];
    const docsHtml = clinicDocs.length
      ? `<div class="clinic-mini-doctors">
           <div style="font-size:12px;font-weight:700;color:var(--primary-dark);">Doctors at this clinic:</div>
           ${clinicDocs.map((d) => `
             <div class="clinic-mini-doc">
               <strong>${esc(d.name)}</strong> (${esc(d.qualification)}) — <span style="color:var(--primary);font-weight:600;">${esc(d.specialization)}</span><br/>
               <span class="muted-text" style="font-size:12px;">${esc(d.availability)} | Ph: ${esc(d.phone)}</span>
             </div>
           `).join("")}
         </div>`
      : "";
    document.getElementById("bk-clinic-info").innerHTML = c
      ? `<strong>Address:</strong> ${esc(c.address)}<br/><strong>Phone:</strong> ${esc(c.phone)} &nbsp;|&nbsp; <strong>Hours:</strong> ${esc(c.timings)} &nbsp;|&nbsp; <strong>Rating:</strong> ${c.rating.toFixed(1)} / 5${docsHtml}`
      : "";
    clinicPkgs = res.packages;
    const prev = pkgSel.value;
    pkgSel.innerHTML = clinicPkgs.map((p) => `<option value="${esc(p.name)}">${esc(p.name)} (Rs. ${p.price.toFixed(0)})</option>`).join("");
    if (clinicPkgs.some((p) => p.name === prev)) pkgSel.value = prev;
    updateSummaryAndMode();
    await refreshSlots();
  }

  async function refreshSlots() {
    const d = dateInput.value;
    const res = await api(`/api/slots?date=${encodeURIComponent(d)}&clinic_id=${state.selectedClinicId}`);
    const tbody = document.getElementById("bk-slot-tbody");
    tbody.innerHTML = res.slots
      .map((s) => `<tr><td>${esc(s.slot)}</td><td>${s.booked}/${s.max}</td><td>${s.remaining}</td><td>${statusBadge(s.state)}</td></tr>`)
      .join("");
    const available = res.slots.filter((s) => s.state === "AVAILABLE");
    slotSel.innerHTML = available.length
      ? available.map((s) => `<option value="${esc(s.slot)}">${esc(s.slot)}</option>`).join("")
      : `<option value="">No slots available</option>`;
  }

  clinicSel.onchange = refreshClinic;
  pkgSel.onchange = updateSummaryAndMode;
  document.querySelectorAll('input[name="bk-mode"]').forEach((r) => (r.onchange = updateSummaryAndMode));
  couponInput.oninput = updateSummaryAndMode;
  dateInput.onchange = refreshSlots;
  dateInput.oninput = refreshSlots;
  document.getElementById("bk-cmp-clinics").onclick = openCompareClinicsModal;

  interestSel.onchange = () => {
    const wanted = state.meta.interest_map[interestSel.value];
    if (!wanted) return;
    if (clinicPkgs.some((p) => p.name === wanted)) {
      pkgSel.value = wanted;
      updateSummaryAndMode();
    } else {
      showToast(`${wanted} is not offered at the selected clinic. Try another clinic or Compare Clinics.`, "warn");
    }
  };

  document.getElementById("bk-submit").onclick = async () => {
    try {
      const mode = document.querySelector('input[name="bk-mode"]:checked').value;
      const res = await api("/api/appointments", {
        method: "POST",
        body: {
          clinic_id: state.selectedClinicId,
          package: pkgSel.value,
          date: dateInput.value,
          slot: slotSel.value,
          coupon: couponInput.value.trim(),
          service_mode: mode,
          service_address: addrInput.value.trim(),
        },
      });
      showToast(res.message, "success");
      state.patientTab = "appointments";
      await loadPatientPortal();
    } catch (err) {
      showToast(err.message, "error");
    }
  };

  await refreshClinic();
}

function renderMyAppointmentsTab(container) {
  const rows = state.appointments.map((a) => {
    const canModify = a.status === "Booked" || a.status === "Confirmed";
    const canPay = !a.paid && a.status !== "Cancelled";
    const canFeedback = a.status === "Completed" && a.rating === null;
    return `
      <tr>
        <td>#${a.id}<br/><span class="muted-text">${esc(a.token)}</span></td>
        <td><strong>${esc(a.package)}</strong></td>
        <td>${esc(a.date)}<br/><span class="muted-text">${esc(a.slot)}</span></td>
        <td>${statusBadge(a.status)}</td>
        <td>Rs. ${a.amount.toFixed(0)}</td>
        <td>${a.bill_status === "-" ? "—" : statusBadge(a.bill_status)}</td>
        <td>${esc(a.service_mode)}</td>
        <td>${esc(a.clinic_name)}</td>
        <td>
          <div class="actions-cell">
            ${a.status === "Completed" ? `<button class="btn btn-sm btn-primary" data-act="report" data-id="${a.id}">◉ Report</button>` : ""}
            <button class="btn btn-sm btn-accent" data-act="qr" data-id="${a.id}">QR</button>
            <a class="btn btn-sm btn-blue" href="/api/appointments/${a.id}/export/bill.pdf" download="bill_${a.id}.pdf">⇩ Bill PDF</a>
            <a class="btn btn-sm btn-slate" href="/api/appointments/${a.id}/export/bill.txt" download="bill_${a.id}.txt">⇩ Bill TXT</a>
            ${canPay ? `<button class="btn btn-sm btn-green" data-act="pay" data-id="${a.id}">₹ Pay</button>` : ""}
            ${canModify ? `<button class="btn btn-sm btn-blue" data-act="reschedule" data-id="${a.id}">⟳ Reschedule</button>` : ""}
            ${canModify ? `<button class="btn btn-sm btn-red" data-act="cancel" data-id="${a.id}">✖ Cancel</button>` : ""}
            ${canFeedback ? `<button class="btn btn-sm btn-orange" data-act="feedback" data-id="${a.id}">★ Feedback</button>` : ""}
          </div>
        </td>
      </tr>
    `;
  }).join("");

  container.innerHTML = `
    <div class="card">
      <h3>My Appointments</h3>
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID / Token</th><th>Package</th><th>Date / Slot</th><th>Status</th><th>Amount</th><th>Bill</th><th>Service</th><th>Clinic</th><th>Actions</th></tr></thead>
          <tbody>${rows || `<tr><td colspan="9" class="muted-text">No appointments yet. Book your first check-up!</td></tr>`}</tbody>
        </table>
      </div>
    </div>
  `;

  container.querySelectorAll("[data-act]").forEach((btn) => {
    const id = parseInt(btn.dataset.id, 10);
    const act = btn.dataset.act;
    const appt = state.appointments.find((x) => x.id === id);
    btn.onclick = async () => {
      if (act === "report") openReportModal(id);
      else if (act === "qr") openQrTicketModal(id);
      else if (act === "pay") openPaymentModal(appt);
      else if (act === "reschedule") openRescheduleModal(appt);
      else if (act === "feedback") openFeedbackModal(appt);
      else if (act === "cancel") {
        if (!confirm(`Cancel appointment #${id} (${appt.package})?`)) return;
        try {
          const res = await api(`/api/appointments/${id}/cancel`, { method: "POST" });
          showToast(res.message, "success");
          await loadPatientPortal();
        } catch (err) {
          showToast(err.message, "error");
        }
      }
    };
  });
}

function openPaymentModal(appt) {
  openModal("Appointment Payment", `
    <div class="helper-box">
      <strong>Appointment ID:</strong> #${appt.id} (${esc(appt.token)})<br/>
      <strong>Package:</strong> ${esc(appt.package)}<br/>
      <strong>Date / Slot:</strong> ${esc(appt.date)} / ${esc(appt.slot)}<br/>
      <strong>Amount due:</strong> ₹${appt.amount.toFixed(2)}
    </div>
    <form id="pay-form">
      <div class="field">
        <label>Choose payment method</label>
        <select class="select" id="pay-method">
          <option value="UPI">UPI</option>
          <option value="Card">Card</option>
          <option value="Cash at Clinic">Cash at Clinic</option>
        </select>
      </div>

      <div id="pay-upi-section" class="helper-box" style="margin-bottom:12px;">
        <div style="font-weight:700;color:var(--dark);margin-bottom:8px;">UPI Payment Details</div>
        <div class="field" style="margin-bottom:0;">
          <label for="pay-upi-id">UPI ID</label>
          <input class="input" id="pay-upi-id" placeholder="e.g. name@okaxis or mobile@upi" />
        </div>
      </div>

      <div id="pay-card-section" class="helper-box" style="display:none;margin-bottom:12px;">
        <div style="font-weight:700;color:var(--dark);margin-bottom:8px;">Card Payment Details</div>
        <div class="field">
          <label for="pay-card-name">Cardholder Name</label>
          <input class="input" id="pay-card-name" placeholder="Name on card" />
        </div>
        <div class="field">
          <label for="pay-card-num">Card Number (16 digits)</label>
          <input class="input" id="pay-card-num" maxlength="19" inputmode="numeric" placeholder="1234 5678 9012 3456" />
        </div>
        <div class="form-grid">
          <div class="field" style="margin-bottom:0;">
            <label for="pay-card-exp">Expiry (MM/YY)</label>
            <input class="input" id="pay-card-exp" maxlength="5" placeholder="MM/YY" />
          </div>
          <div class="field" style="margin-bottom:0;">
            <label for="pay-card-cvv">CVV</label>
            <input class="input" id="pay-card-cvv" type="password" maxlength="4" inputmode="numeric" placeholder="3 or 4 digits" />
          </div>
        </div>
      </div>

      <p class="muted-text" id="pay-info">Enter your UPI ID above to complete the payment.</p>
      <button class="btn btn-green" type="submit" id="pay-confirm">✔ Confirm Payment</button>
    </form>
  `, {
    onMount: (root) => {
      const sel = root.querySelector("#pay-method");
      const upiBox = root.querySelector("#pay-upi-section");
      const cardBox = root.querySelector("#pay-card-section");
      const info = root.querySelector("#pay-info");
      const cardNum = root.querySelector("#pay-card-num");
      const cardExp = root.querySelector("#pay-card-exp");

      cardNum.oninput = () => {
        const digits = cardNum.value.replace(/\D/g, "").slice(0, 16);
        cardNum.value = digits.replace(/(.{4})/g, "$1 ").trim();
      };
      cardExp.oninput = () => {
        const digits = cardExp.value.replace(/\D/g, "").slice(0, 4);
        cardExp.value = digits.length > 2 ? digits.slice(0, 2) + "/" + digits.slice(2) : digits;
      };

      function syncMethodUI() {
        const m = sel.value;
        upiBox.style.display = m === "UPI" ? "block" : "none";
        cardBox.style.display = m === "Card" ? "block" : "none";
        if (m === "Cash at Clinic") {
          info.textContent = "Cash is selected. Your bill will remain unpaid until clinic staff/admin records the cash payment.";
        } else if (m === "UPI") {
          info.textContent = "Enter your UPI ID above to complete the payment.";
        } else {
          info.textContent = "Enter your card details above to complete the payment.";
        }
      }
      sel.onchange = syncMethodUI;
      syncMethodUI();

      root.querySelector("#pay-form").onsubmit = async (e) => {
        e.preventDefault();
        const method = sel.value;
        const payload = { method };
        if (method === "UPI") {
          const upiId = root.querySelector("#pay-upi-id").value.trim();
          if (!/^[A-Za-z0-9._-]{2,}@[A-Za-z0-9.-]{2,}$/.test(upiId)) {
            showToast("Enter a valid UPI ID (e.g. name@upi).", "error");
            return;
          }
          payload.upi_id = upiId;
        } else if (method === "Card") {
          const holder = root.querySelector("#pay-card-name").value.trim();
          const num = cardNum.value.replace(/\D/g, "");
          const exp = cardExp.value.trim();
          const cvv = root.querySelector("#pay-card-cvv").value.trim();
          if (!holder) {
            showToast("Enter the cardholder name.", "error");
            return;
          }
          if (num.length !== 16) {
            showToast("Card number must be 16 digits.", "error");
            return;
          }
          if (!/^(0[1-9]|1[0-2])\/\d{2}$/.test(exp)) {
            showToast("Enter card expiry in MM/YY format.", "error");
            return;
          }
          if (!/^\d{3,4}$/.test(cvv)) {
            showToast("CVV must be 3 or 4 digits.", "error");
            return;
          }
          payload.card_holder = holder;
          payload.card_number = num;
          payload.card_expiry = exp;
          payload.card_cvv = cvv;
        }
        try {
          const res = await api(`/api/appointments/${appt.id}/pay`, {
            method: "POST",
            body: payload,
          });
          showToast(res.message, "success");
          closeModal();
          await loadPatientPortal();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    },
  });
}

function openRescheduleModal(appt) {
  openModal(`Reschedule Appointment #${appt.id}`, `
    <div class="field">
      <label>New date (YYYY-MM-DD)</label>
      <input class="input" id="rs-date" type="date" min="${esc(state.meta.today)}" value="${esc(appt.date >= state.meta.today ? appt.date : state.meta.tomorrow)}" />
    </div>
    <div class="table-wrap" style="margin-bottom:12px;">
      <table>
        <thead><tr><th>Time Slot</th><th>Booked</th><th>Available</th><th>Status</th></tr></thead>
        <tbody id="rs-slot-tbody"></tbody>
      </table>
    </div>
    <div class="field">
      <label>Choose available time slot</label>
      <select class="select" id="rs-slot"></select>
    </div>
    <button class="btn btn-primary" id="rs-save">✔ Save New Slot</button>
  `, {
    onMount: (root) => {
      const dateInp = root.querySelector("#rs-date");
      const slotSel = root.querySelector("#rs-slot");
      const tbody = root.querySelector("#rs-slot-tbody");
      async function loadSlots() {
        const qClinic = appt.clinic_id ? `&clinic_id=${appt.clinic_id}` : "";
        const res = await api(`/api/slots?date=${encodeURIComponent(dateInp.value)}&ignore_id=${appt.id}${qClinic}`);
        tbody.innerHTML = res.slots
          .map((s) => `<tr><td>${esc(s.slot)}</td><td>${s.booked}/${s.max}</td><td>${s.remaining}</td><td>${statusBadge(s.state)}</td></tr>`)
          .join("");
        const avail = res.slots.filter((s) => s.state === "AVAILABLE");
        slotSel.innerHTML = avail.length ? avail.map((s) => `<option value="${esc(s.slot)}">${esc(s.slot)}</option>`).join("") : `<option value="">No slots</option>`;
      }
      dateInp.onchange = loadSlots;
      dateInp.oninput = loadSlots;
      loadSlots();
      root.querySelector("#rs-save").onclick = async () => {
        try {
          const res = await api(`/api/appointments/${appt.id}/reschedule`, {
            method: "POST",
            body: { date: dateInp.value, slot: slotSel.value },
          });
          showToast(res.message, "success");
          closeModal();
          await loadPatientPortal();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    },
  });
}

function openFeedbackModal(appt) {
  openModal(`Give Feedback - #${appt.id}`, `
    <div class="field">
      <label>Rating (1 = poor, 5 = excellent)</label>
      <select class="select" id="fb-rating">
        <option value="5">5 ★ - Excellent</option>
        <option value="4">4 ★ - Good</option>
        <option value="3">3 ★ - Average</option>
        <option value="2">2 ★ - Fair</option>
        <option value="1">1 ★ - Poor</option>
      </select>
    </div>
    <div class="field">
      <label>Comment</label>
      <textarea class="textarea" id="fb-comment" rows="3"></textarea>
    </div>
    <button class="btn btn-primary" id="fb-submit">Submit Feedback</button>
  `, {
    onMount: (root) => {
      root.querySelector("#fb-submit").onclick = async () => {
        try {
          const res = await api(`/api/appointments/${appt.id}/feedback`, {
            method: "POST",
            body: {
              rating: root.querySelector("#fb-rating").value,
              comment: root.querySelector("#fb-comment").value,
            },
          });
          showToast(res.message, "success");
          closeModal();
          await loadPatientPortal();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    },
  });
}

function renderBmiTab(container) {
  container.innerHTML = `
    <div class="card" style="max-width:560px;">
      <h3>≈ BMI Calculator</h3>
      <p class="muted-text">Informational only; not a health assessment or diagnosis.</p>
      <div class="form-grid">
        <div class="field"><label>Weight (kg)</label><input class="input" id="bmi-w" type="number" step="0.1" min="1" /></div>
        <div class="field"><label>Height (cm)</label><input class="input" id="bmi-h" type="number" step="0.1" min="1" /></div>
      </div>
      <button class="btn btn-primary" id="bmi-calc">≈ Calculate BMI</button>
      <div id="bmi-out" style="margin-top:16px;font-size:18px;font-weight:700;"></div>
    </div>
  `;
  document.getElementById("bmi-calc").onclick = () => {
    const w = parseFloat(document.getElementById("bmi-w").value);
    const h = parseFloat(document.getElementById("bmi-h").value);
    if (!w || !h || w <= 0 || h <= 0) {
      showToast("Enter valid weight and height.", "error");
      return;
    }
    const bmi = Math.round((w / ((h / 100) ** 2)) * 10) / 10;
    const cat = bmi < 18.5 ? "Underweight" : bmi < 25 ? "Normal" : bmi < 30 ? "Overweight" : "Obese";
    const col = cat === "Normal" ? "var(--green)" : "var(--orange)";
    document.getElementById("bmi-out").innerHTML = `<span style="color:${col}">BMI = ${bmi} (${cat})</span><div class="muted-text" style="font-weight:400;margin-top:4px;">For adults only; BMI is not a diagnosis.</div>`;
  };
}

async function renderWellnessTab(container) {
  const w = await api("/api/patient/wellness");
  const glasses = Array.from({ length: w.water_goal }, (_, i) => `<div class="glass-box ${i < w.water ? "filled" : ""}" title="Glass ${i + 1}"></div>`).join("");
  const stepPct = Math.min(100, Math.round((w.steps / w.step_goal) * 100));
  const sleepPct = Math.min(100, Math.round((w.sleep / w.sleep_goal) * 100));

  container.innerHTML = `
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <div>
          <h3 style="margin-bottom:2px;">Today's Wellness Goals</h3>
          <div class="muted-text">Log water, steps and sleep. Meet all three goals to build a daily streak.</div>
        </div>
        <div class="badge ${w.goals_met ? "badge-confirmed" : "badge-unpaid"}" style="font-size:14px;padding:6px 12px;">
          ${w.goals_met ? "★ All goals complete today!" : "Keep going!"} &nbsp;|&nbsp; Streak: ${w.streak} day(s)
        </div>
      </div>

      <div style="margin-top:18px;">
        <div class="progress-header"><span style="color:var(--blue)">Water intake</span><span>${w.water} / ${w.water_goal} glasses</span></div>
        <div class="water-glasses">${glasses}</div>
        <div class="inline-bar">
          <button class="btn btn-blue" id="w-add-glass">+ Add Glass</button>
          <button class="btn btn-slate" id="w-rem-glass">− Remove Glass</button>
        </div>
      </div>

      <div class="progress-row">
        <div class="progress-header"><span style="color:var(--green)">Steps</span><span>${w.steps.toLocaleString()} / ${w.step_goal.toLocaleString()}</span></div>
        <div class="progress-track"><div class="progress-fill" style="width:${stepPct}%;background:var(--green)"></div></div>
      </div>

      <div class="progress-row">
        <div class="progress-header"><span style="color:var(--purple)">Sleep</span><span>${w.sleep} hrs (goal ${w.sleep_goal}+)</span></div>
        <div class="progress-track"><div class="progress-fill" style="width:${sleepPct}%;background:var(--purple)"></div></div>
      </div>

      <form id="w-form" class="inline-bar" style="margin-top:16px;">
        <label><strong>Steps today:</strong></label>
        <input class="input" id="w-steps" type="number" min="0" max="100000" value="${w.steps}" style="width:130px;" />
        <label><strong>Sleep (hours):</strong></label>
        <input class="input" id="w-sleep" type="number" step="0.5" min="0" max="24" value="${w.sleep}" style="width:110px;" />
        <button class="btn btn-green" type="submit">✔ Save Log</button>
      </form>
    </div>
  `;

  document.getElementById("w-add-glass").onclick = async () => {
    await api("/api/patient/wellness/water", { method: "POST", body: { delta: 1 } });
    renderWellnessTab(container);
  };
  document.getElementById("w-rem-glass").onclick = async () => {
    await api("/api/patient/wellness/water", { method: "POST", body: { delta: -1 } });
    renderWellnessTab(container);
  };
  document.getElementById("w-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/patient/wellness", {
        method: "POST",
        body: {
          steps: document.getElementById("w-steps").value || 0,
          sleep: document.getElementById("w-sleep").value || 0,
        },
      });
      showToast(res.message, "success");
      renderWellnessTab(container);
    } catch (err) {
      showToast(err.message, "error");
    }
  };
}

async function renderInsightsTab(container) {
  const ins = await api("/api/patient/insights");
  const scoreVal = ins.score ? ins.score.score : null;
  const tipsHtml = !ins.score
    ? `<p class="muted-text">Your health score will appear after your first completed report.</p>`
    : `
      <h4 style="margin:0 0 8px;color:var(--dark);">Latest report ${esc(ins.score.date)}: ${ins.score.normal} of ${ins.score.total} values in range</h4>
      <ul style="margin:0;padding-left:18px;">
        ${ins.tips.length
          ? ins.tips.map((t) => `<li style="margin-bottom:6px;">${esc(t)}</li>`).join("")
          : `<li>All values are within the illustrative ranges. Keep up your healthy routine!</li>`}
      </ul>
      <p class="muted-text" style="margin-top:10px;font-style:italic;">General wellness tips only - not medical advice.</p>
    `;

  const testOpts = ins.tests.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join("");

  container.innerHTML = `
    <div class="grid-2">
      <div class="card" style="display:flex;flex-direction:column;align-items:center;justify-content:center;">
        ${renderGaugeSvg(scoreVal)}
      </div>
      <div class="card">
        <h3>♥ Wellness Insights</h3>
        ${tipsHtml}
      </div>
    </div>
    <div class="card">
      <div class="inline-bar">
        <label><strong>Track a test over time:</strong></label>
        <select class="select" id="ins-test-sel">${testOpts || `<option value="">No tests yet</option>`}</select>
      </div>
      <div class="svg-box" id="ins-trend-box"></div>
    </div>
  `;

  const sel = document.getElementById("ins-test-sel");
  const box = document.getElementById("ins-trend-box");
  function drawTrend() {
    const t = sel.value;
    if (!t || !ins.trends[t]) {
      box.innerHTML = renderLineChartSvg([], "Your test trends will appear after a completed check-up");
      return;
    }
    const tr = ins.trends[t];
    const pts = tr.points.map((p) => ({ label: p.date, value: p.value }));
    box.innerHTML = renderLineChartSvg(pts, `${t} over time`, { unit: tr.unit, low: tr.low, high: tr.high, color: "#7c3aed" });
  }
  sel.onchange = drawTrend;
  drawTrend();
}

function renderChangePasswordTab(container) {
  container.innerHTML = `
    <div class="card" style="max-width:460px;">
      <h3>Change Password</h3>
      <form id="tab-cp-form">
        <div class="field"><label>Old password</label><input class="input" id="tcp-old" type="password" required /></div>
        <div class="field"><label>New password (min 8)</label><input class="input" id="tcp-new" type="password" minlength="8" required /></div>
        <div class="field"><label>Confirm new password</label><input class="input" id="tcp-confirm" type="password" minlength="8" required /></div>
        <button class="btn btn-primary" type="submit">✔ Change Password</button>
      </form>
    </div>
  `;
  document.getElementById("tab-cp-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/change-password", {
        method: "POST",
        body: {
          old_password: document.getElementById("tcp-old").value,
          new_password: document.getElementById("tcp-new").value,
          confirm: document.getElementById("tcp-confirm").value,
        },
      });
      showToast(res.message, "success");
      e.target.reset();
    } catch (err) {
      showToast(err.message, "error");
    }
  };
}

// Patient Toolbar Modals
async function openComparePackagesModal() {
  try {
    const { packages, tests } = await api("/api/packages/compare");
    const headTests = tests.map((t) => `<th style="font-size:12px;">${esc(t)}</th>`).join("");
    const rows = packages.map((p) => {
      const cells = tests.map((t) => `<td style="text-align:center;">${p.tests.includes(t) ? "✓" : "—"}</td>`).join("");
      return `<tr><td><strong>${esc(p.name)}</strong></td><td>Rs. ${p.price.toFixed(0)}</td>${cells}</tr>`;
    }).join("");
    openModal("Package Comparison", `
      <p class="muted-text">Included screening tests per package (illustrative, not diagnosis).</p>
      <div class="table-wrap"><table><thead><tr><th>Package</th><th>Price</th>${headTests}</tr></thead><tbody>${rows}</tbody></table></div>
    `, { wide: true });
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function openCompareClinicsModal() {
  try {
    const [{ clinics, rows }, docsRes] = await Promise.all([api("/api/clinics/compare"), api("/api/doctors")]);
    const doctors = docsRes.doctors || [];
    const cards = clinics.map((c) => {
      const cDocs = doctors.filter((d) => d.clinic_id === c.id);
      const docList = cDocs.length
        ? `<div class="clinic-mini-doctors">${cDocs.map((d) => `
            <div style="font-size:12px;">
              <strong>${esc(d.name)}</strong> • ${esc(d.specialization)}<br/>
              <span class="muted-text" style="font-size:11.5px;">${esc(d.qualification)} | ${esc(d.availability)}</span>
            </div>`).join("")}</div>`
        : "";
      return `
        <div class="clinic-card">
          <strong>${esc(c.name)}</strong>
          <div style="color:var(--primary);font-size:12px;font-weight:700;">${esc(c.area)} • Rating ${c.rating.toFixed(1)} / 5</div>
          <div class="muted-text" style="margin-top:4px;">${esc(c.address)}</div>
          <div class="muted-text">Phone: ${esc(c.phone)} | Hours: ${esc(c.timings)}</div>
          ${docList}
        </div>
      `;
    }).join("");
    const headers = clinics.map((c) => `<th>${esc(c.area || c.name)}</th>`).join("");
    const tbody = rows.map((r) => {
      const cells = clinics.map((c) => {
        const cell = r.prices[String(c.id)];
        if (!cell) return `<td>—</td>`;
        return `<td>${cell.is_lowest ? `<strong style="color:var(--green);">★ Rs. ${cell.price.toFixed(0)}</strong>` : `Rs. ${cell.price.toFixed(0)}`}</td>`;
      }).join("");
      return `<tr><td><strong>${esc(r.package)}</strong></td>${cells}</tr>`;
    }).join("");
    const selectOpts = clinics.map((c) => `<option value="${c.id}">${esc(c.name)} - ${esc(c.area)}</option>`).join("");

    openModal("Compare Clinics and Prices", `
      <p class="muted-text">★ marks the lowest price for each package across clinics.</p>
      <div class="clinic-cards">${cards}</div>
      <div class="table-wrap" style="margin-bottom:14px;">
        <table><thead><tr><th>Package</th>${headers}</tr></thead><tbody>${tbody}</tbody></table>
      </div>
      ${state.user.role === "patient" ? `
        <div class="inline-bar">
          <label><strong>Book at:</strong></label>
          <select class="select" id="cmp-clinic-pick">${selectOpts}</select>
          <button class="btn btn-green" id="cmp-clinic-go">✚ Book at this clinic</button>
        </div>` : ""}
    `, {
      wide: true,
      onMount: (root) => {
        const btn = root.querySelector("#cmp-clinic-go");
        if (btn) {
          btn.onclick = () => {
            state.selectedClinicId = parseInt(root.querySelector("#cmp-clinic-pick").value, 10);
            state.patientTab = "book";
            closeModal();
            renderPatientPortal();
          };
        }
      },
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function openCompareReportsModal() {
  const completed = state.appointments.filter((a) => a.status === "Completed");
  if (completed.length < 2) {
    showToast("At least two completed check-ups are needed to compare reports.", "info");
    return;
  }
  const opts = completed.map((a) => `<option value="${a.id}">#${a.id} — ${esc(a.date)} — ${esc(a.package)}</option>`).join("");
  openModal("Report Comparison", `
    <div class="inline-bar">
      <select class="select" id="cr-1">${opts}</select>
      <select class="select" id="cr-2">${opts}</select>
      <button class="btn btn-primary" id="cr-go">⇄ Compare</button>
    </div>
    <div id="cr-result"></div>
  `, {
    wide: true,
    onMount: (root) => {
      const s1 = root.querySelector("#cr-1");
      const s2 = root.querySelector("#cr-2");
      s2.selectedIndex = 1;
      async function runCompare() {
        try {
          const data = await api(`/api/patient/compare-reports?id1=${s1.value}&id2=${s2.value}`);
          if (!data.rows.length) {
            root.querySelector("#cr-result").innerHTML = `<p class="muted-text">No common tests to compare.</p>`;
            return;
          }
          const trs = data.rows.map((r) => `
            <tr>
              <td><strong>${esc(r.test)}</strong></td>
              <td>${esc(r.unit)}</td>
              <td>${esc(r.range)}</td>
              <td>${r.v1} ${statusBadge(r.r1)}</td>
              <td>${r.v2} ${statusBadge(r.r2)}</td>
            </tr>
          `).join("");
          root.querySelector("#cr-result").innerHTML = `
            <p class="muted-text">Illustrative report comparison (values are not diagnosis).</p>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Test</th><th>Unit</th><th>Normal</th><th>#${data.first.id} (${esc(data.first.date)})</th><th>#${data.second.id} (${esc(data.second.date)})</th></tr></thead>
                <tbody>${trs}</tbody>
              </table>
            </div>
          `;
        } catch (err) {
          root.querySelector("#cr-result").innerHTML = `<p style="color:var(--red);">${esc(err.message)}</p>`;
        }
      }
      root.querySelector("#cr-go").onclick = runCompare;
      runCompare();
    },
  });
}

async function openProfileModal() {
  try {
    const { profile } = await api("/api/patient/profile");
    openModal("Patient Profile & Emergency Contact", `
      <form id="prof-form">
        <div class="field"><label>Name</label><input class="input" id="pf-name" value="${esc(profile.name)}" required /></div>
        <div class="form-grid">
          <div class="field"><label>Age</label><input class="input" id="pf-age" type="number" min="1" max="119" value="${esc(profile.age)}" required /></div>
          <div class="field"><label>Phone (10 digits)</label><input class="input" id="pf-phone" maxlength="10" value="${esc(profile.phone)}" required /></div>
        </div>
        <hr style="border:none;border-top:1px solid var(--border);margin:14px 0;"/>
        <div class="form-grid">
          <div class="field"><label>Emergency Contact Name</label><input class="input" id="pf-ecn" value="${esc(profile.emergency_name)}" /></div>
          <div class="field"><label>Emergency Contact Phone</label><input class="input" id="pf-ecp" maxlength="10" value="${esc(profile.emergency_phone)}" /></div>
        </div>
        <button class="btn btn-primary" type="submit">✔ Save Profile</button>
      </form>
    `, {
      onMount: (root) => {
        root.querySelector("#prof-form").onsubmit = async (e) => {
          e.preventDefault();
          try {
            const res = await api("/api/patient/profile", {
              method: "PUT",
              body: {
                name: root.querySelector("#pf-name").value,
                age: root.querySelector("#pf-age").value,
                phone: root.querySelector("#pf-phone").value,
                emergency_name: root.querySelector("#pf-ecn").value,
                emergency_phone: root.querySelector("#pf-ecp").value,
              },
            });
            state.user.name = root.querySelector("#pf-name").value.trim();
            const titleEl = document.querySelector(".topbar-title");
            if (titleEl) titleEl.textContent = "Welcome, " + state.user.name;
            showToast(res.message, "success");
            closeModal();
          } catch (err) {
            showToast(err.message, "error");
          }
        };
      },
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function openMedicalHistoryModal() {
  try {
    const hist = await api("/api/patient/medical-history");
    openModal("My Medical History", `
      <p class="muted-text">Record allergies, ongoing conditions, medicines, previous surgeries, or notes for your check-up team.</p>
      ${hist.updated_at ? `<p class="muted-text">Last updated: ${esc(hist.updated_at)}</p>` : ""}
      <div class="field"><textarea class="textarea" id="mh-details" rows="8">${esc(hist.details)}</textarea></div>
      <button class="btn btn-primary" id="mh-save">✔ Save History</button>
    `, {
      onMount: (root) => {
        root.querySelector("#mh-save").onclick = async () => {
          try {
            const res = await api("/api/patient/medical-history", {
              method: "PUT",
              body: { details: root.querySelector("#mh-details").value },
            });
            showToast(res.message, "success");
            closeModal();
          } catch (err) {
            showToast(err.message, "error");
          }
        };
      },
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function openAppointmentHistoryModal() {
  const rows = state.appointments.map((a) => `
    <tr>
      <td>#${a.id}</td>
      <td>${esc(a.package)}</td>
      <td>${esc(a.date)}</td>
      <td>${esc(a.slot)}</td>
      <td>${statusBadge(a.status)}</td>
      <td>Rs. ${a.amount.toFixed(0)}</td>
      <td>${a.bill_status === "-" ? "—" : statusBadge(a.bill_status)}</td>
      <td>${a.status === "Completed" ? `<button class="btn btn-sm btn-primary" data-rep="${a.id}">◉ View Report</button>` : "—"}</td>
    </tr>
  `).join("");
  openModal("Appointment History", `
    <div class="table-wrap">
      <table>
        <thead><tr><th>ID</th><th>Package</th><th>Date</th><th>Slot</th><th>Status</th><th>Amount</th><th>Bill</th><th>Report</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="8" class="muted-text">No appointments yet.</td></tr>`}</tbody>
      </table>
    </div>
  `, {
    wide: true,
    onMount: (root) => {
      root.querySelectorAll("[data-rep]").forEach((b) => {
        b.onclick = () => openReportModal(parseInt(b.dataset.rep, 10));
      });
    },
  });
}

async function openNotificationsModal() {
  try {
    const { notifications } = await api("/api/patient/notifications");
    state.patientDash.unread_notifications = 0;
    const nb = document.getElementById("btn-notifs");
    if (nb) nb.textContent = "✉ Notifications";
    const rows = notifications.map((n) => `
      <tr><td>#${n.id}</td><td>${esc(n.created_at)}</td><td>${esc(n.message)}</td><td>${statusBadge(n.state)}</td></tr>
    `).join("");
    openModal("Your Notifications", `
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Time</th><th>Message</th><th>State</th></tr></thead>
          <tbody>${rows || `<tr><td colspan="4" class="muted-text">No notifications yet. Booking, confirmation, payment and report updates appear here.</td></tr>`}</tbody>
        </table>
      </div>
    `, { wide: true });
  } catch (err) {
    showToast(err.message, "error");
  }
}

// =========================================================================
// Doctor Portal
// =========================================================================
async function loadDoctorPortal() {
  const [apptsRes, pkgsRes] = await Promise.all([api("/api/appointments"), api("/api/packages")]);
  state.appointments = apptsRes.appointments;
  state.packages = pkgsRes.packages;
  renderDoctorPortal();
}

function renderDoctorPortal() {
  const doc = state.user.doctor || { name: state.user.name, specialization: "Doctor Portal" };
  const rows = state.appointments.map((a) => `
    <tr>
      <td>#${a.id} (${esc(a.token)})</td>
      <td><strong>${esc(a.patient_name)}</strong></td>
      <td>${esc(a.package)}</td>
      <td>${esc(a.date)}</td>
      <td>${esc(a.slot)}</td>
      <td>${statusBadge(a.status)}</td>
      <td>
        <div class="actions-cell">
          <button class="btn btn-sm btn-slate" data-dact="hist" data-id="${a.id}">Patient History</button>
          ${a.status === "Completed" ? `<button class="btn btn-sm btn-blue" data-dact="report" data-id="${a.id}">◉ View Report</button>` : ""}
          ${a.status === "Confirmed" ? `<button class="btn btn-sm btn-orange" data-dact="results" data-id="${a.id}">✎ Enter Results</button>` : ""}
        </div>
      </td>
    </tr>
  `).join("");

  appEl.innerHTML = `
    ${renderTopbar("Doctor Dashboard - " + doc.name, doc.specialization || "Doctor Portal")}
    <main class="container">
      <div class="toolbar">
        <button class="btn btn-blue" id="doc-cp">Change Password</button>
        <button class="btn btn-green" id="doc-refresh">↺ Refresh Appointments</button>
      </div>
      <div class="card">
        <h3>Assigned Appointments</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>ID / Token</th><th>Patient</th><th>Package</th><th>Date</th><th>Slot</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>${rows || `<tr><td colspan="7" class="muted-text">No appointments assigned yet.</td></tr>`}</tbody>
          </table>
        </div>
      </div>
    </main>
  `;

  document.getElementById("logout-btn").onclick = logout;
  document.getElementById("doc-cp").onclick = openChangePasswordModal;
  document.getElementById("doc-refresh").onclick = loadDoctorPortal;

  document.querySelectorAll("[data-dact]").forEach((btn) => {
    const id = parseInt(btn.dataset.id, 10);
    const act = btn.dataset.dact;
    const appt = state.appointments.find((x) => x.id === id);
    btn.onclick = async () => {
      if (act === "report") openReportModal(id);
      else if (act === "results") openEnterResultsModal(appt, loadDoctorPortal);
      else if (act === "hist") {
        try {
          const h = await api(`/api/appointments/${id}/patient-history`);
          openModal(`Patient Medical History - ${h.patient_name}`, `
            <p class="muted-text">Last updated: ${esc(h.updated_at || "Not recorded")}</p>
            <div class="helper-box">${esc(h.details || "No history provided.")}</div>
          `);
        } catch (err) {
          showToast(err.message, "error");
        }
      }
    };
  });
}

// =========================================================================
// Admin Portal
// =========================================================================
async function loadAdminPortal() {
  const [summary, apptsRes, patientsRes, pkgsRes, clinicsRes, staffRes, docsRes, invRes, fbRes] =
    await Promise.all([
      api("/api/admin/summary"),
      api("/api/appointments"),
      api("/api/admin/patients"),
      api("/api/packages"),
      api("/api/clinics"),
      api("/api/admin/staff"),
      api("/api/doctors"),
      api("/api/admin/inventory"),
      api("/api/admin/feedback"),
    ]);

  state.appointments = apptsRes.appointments;
  state.packages = pkgsRes.packages;
  state.clinics = clinicsRes.clinics;
  state.adminData = {
    summary,
    patients: patientsRes.patients,
    staff: staffRes.staff,
    doctors: docsRes.doctors,
    inventory: invRes.inventory,
    feedback: fbRes.feedback,
  };
  renderAdminPortal();
}

function renderAdminPortal() {
  const s = state.adminData.summary;
  const unread = s.unread_notifications || 0;
  const lowItems = state.adminData.inventory.filter((i) => i.low_stock);
  const lowBanner = lowItems.length
    ? `<div class="banner banner-danger">⚠ Low stock: ${esc(lowItems.map((r) => `${r.item} (${r.quantity} ${r.unit})`).join(", "))}</div>`
    : "";

  const tabs = [
    ["appointments", "Appointments"],
    ["patients", "Patients"],
    ["packages", "Packages"],
    ["feedback", "Feedback"],
    ["staff", "Staff"],
    ["doctors", "Doctors"],
    ["inventory", "Inventory"],
    ["clinics", "Clinics"],
    ["summary", "Summary"],
  ];

  appEl.innerHTML = `
    ${renderTopbar("Admin Panel", "Manage appointments, reports, clinics and packages")}
    <main class="container">
      ${lowBanner}
      <div class="toolbar">
        <a class="btn btn-blue" href="/api/admin/export/appointments.csv">⇩ Export CSV</a>
        <a class="btn btn-green" href="/api/admin/export/appointments.xlsx">⇩ Export Excel</a>
        <button class="btn btn-purple" id="adm-doc-dash">⚕ Doctor Dashboard</button>
        <button class="btn btn-indigo" id="adm-calendar">▦ Appointment Calendar</button>
        <a class="btn btn-orange" href="/api/admin/export/backup.db">◈ Backup Database</a>
        <button class="btn btn-pink" id="adm-notifs">✉ Notifications${unread ? ` (${unread})` : ""}</button>
        <button class="btn btn-sky" id="adm-faq">? Help / FAQ</button>
        <button class="btn btn-orange" id="adm-support">☎ Support</button>
        <button class="btn btn-primary" id="adm-cp">Change Password</button>
      </div>

      <div class="stats-grid">
        <div class="stat-card"><div class="stat-bar" style="background:var(--blue)"></div><div class="stat-body"><div><div class="stat-value" style="color:var(--blue)">${s.patients}</div><div class="stat-label">Patients</div></div><div class="stat-icon" style="background:#dbeafe;color:var(--blue)">☺</div></div></div>
        <div class="stat-card"><div class="stat-bar" style="background:var(--primary)"></div><div class="stat-body"><div><div class="stat-value" style="color:var(--primary)">${s.total}</div><div class="stat-label">Appointments</div></div><div class="stat-icon" style="background:#ccfbf1;color:var(--primary)">▦</div></div></div>
        <div class="stat-card"><div class="stat-bar" style="background:var(--green)"></div><div class="stat-body"><div><div class="stat-value" style="color:var(--green)">${s.completed}</div><div class="stat-label">Completed</div></div><div class="stat-icon" style="background:#dcfce7;color:var(--green)">✔</div></div></div>
        <div class="stat-card"><div class="stat-bar" style="background:var(--orange)"></div><div class="stat-body"><div><div class="stat-value" style="color:var(--orange)">${Math.round(s.income)}</div><div class="stat-label">Income collected (Rs.)</div></div><div class="stat-icon" style="background:#ffedd5;color:var(--orange)">₹</div></div></div>
      </div>

      <div class="tabs">
        ${tabs.map(([id, lbl]) => `<button class="tab-btn ${state.adminTab === id ? "active" : ""}" data-atab="${id}">${esc(lbl)}</button>`).join("")}
      </div>

      <div id="admin-tab-content"></div>
    </main>
  `;

  document.getElementById("logout-btn").onclick = logout;
  document.getElementById("adm-faq").onclick = openFaqModal;
  document.getElementById("adm-support").onclick = openSupportModal;
  document.getElementById("adm-cp").onclick = openChangePasswordModal;
  document.getElementById("adm-doc-dash").onclick = openAdminDoctorDashboardModal;
  document.getElementById("adm-calendar").onclick = openCalendarModal;
  document.getElementById("adm-notifs").onclick = openAdminNotificationsModal;

  document.querySelectorAll("[data-atab]").forEach((btn) => {
    btn.onclick = () => {
      state.adminTab = btn.dataset.atab;
      renderAdminPortal();
    };
  });

  renderAdminTab();
}

async function renderAdminTab() {
  const c = document.getElementById("admin-tab-content");
  if (!c) return;
  const tab = state.adminTab;

  if (tab === "appointments") renderAdminAppointmentsTab(c);
  else if (tab === "patients") renderAdminPatientsTab(c);
  else if (tab === "packages") renderAdminPackagesTab(c);
  else if (tab === "feedback") renderAdminFeedbackTab(c);
  else if (tab === "staff") renderAdminStaffTab(c);
  else if (tab === "doctors") renderAdminDoctorsTab(c);
  else if (tab === "inventory") renderAdminInventoryTab(c);
  else if (tab === "clinics") await renderAdminClinicsTab(c);
  else if (tab === "summary") renderAdminSummaryTab(c);
}

function renderAdminAppointmentsTab(c) {
  c.innerHTML = `
    <div class="card">
      <div class="inline-bar">
        <input class="input" id="adm-ap-q" placeholder="Search patient / ID / token..." />
        <select class="select" id="adm-ap-status">
          <option value="All">All Statuses</option>
          <option value="Booked">Booked</option>
          <option value="Confirmed">Confirmed</option>
          <option value="Completed">Completed</option>
          <option value="Cancelled">Cancelled</option>
        </select>
        <button class="btn btn-blue" id="adm-ap-search">◎ Search</button>
        <button class="btn btn-slate" id="adm-ap-clear">↺ Clear</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID / Token</th><th>Patient</th><th>Package</th><th>Date / Slot</th><th>Status</th><th>Amount</th><th>Bill</th><th>Staff / Doctor</th><th>Clinic</th><th>Actions</th></tr></thead>
          <tbody id="adm-ap-tbody"></tbody>
        </table>
      </div>
    </div>
  `;

  async function refreshRows(q = "", status = "All") {
    const res = await api(`/api/appointments?search=${encodeURIComponent(q)}&status=${encodeURIComponent(status)}`);
    const rows = res.appointments;
    const tbody = document.getElementById("adm-ap-tbody");
    tbody.innerHTML = rows.map((a) => `
      <tr>
        <td>#${a.id}<br/><span class="muted-text">${esc(a.token)}</span></td>
        <td><strong>${esc(a.patient_name)}</strong></td>
        <td>${esc(a.package)}<br/><span class="muted-text">${esc(a.service_mode)}</span></td>
        <td>${esc(a.date)}<br/><span class="muted-text">${esc(a.slot)}</span></td>
        <td>${statusBadge(a.status)}</td>
        <td>Rs. ${a.amount.toFixed(0)}</td>
        <td>${a.bill_status === "-" ? "—" : statusBadge(a.bill_status)}</td>
        <td style="font-size:12px;">S: ${esc(a.staff_name)}<br/>D: ${esc(a.doctor_name)}</td>
        <td>${esc(a.clinic_name)}</td>
        <td>
          <div class="actions-cell">
            ${a.status === "Booked" ? `<button class="btn btn-sm btn-accent" data-aa="confirm" data-id="${a.id}">✔ Confirm</button>` : ""}
            ${a.status === "Confirmed" ? `<button class="btn btn-sm btn-primary" data-aa="results" data-id="${a.id}">✎ Enter Results</button>` : ""}
            ${a.status === "Completed" ? `<button class="btn btn-sm btn-blue" data-aa="report" data-id="${a.id}">◉ Report</button>` : ""}
            ${a.status !== "Cancelled" ? `<button class="btn btn-sm btn-orange" data-aa="staff" data-id="${a.id}">Assign Staff</button>` : ""}
            ${a.status !== "Cancelled" ? `<button class="btn btn-sm btn-blue" data-aa="doctor" data-id="${a.id}">Assign Doctor</button>` : ""}
            ${!a.paid && a.status !== "Cancelled" ? `<button class="btn btn-sm btn-green" data-aa="paid" data-id="${a.id}">₹ Mark Paid</button>` : ""}
            <a class="btn btn-sm btn-slate" href="/api/appointments/${a.id}/export/receipt.txt">Receipt TXT</a>
            ${(a.status === "Booked" || a.status === "Confirmed") ? `<button class="btn btn-sm btn-red" data-aa="cancel" data-id="${a.id}">✖ Cancel</button>` : ""}
          </div>
        </td>
      </tr>
    `).join("") || `<tr><td colspan="10" class="muted-text">No appointments match.</td></tr>`;

    tbody.querySelectorAll("[data-aa]").forEach((btn) => {
      const id = parseInt(btn.dataset.id, 10);
      const act = btn.dataset.aa;
      const appt = rows.find((r) => r.id === id);
      btn.onclick = async () => {
        if (act === "confirm") {
          if (!confirm(`Confirm appointment #${id}? The patient will see the status as Confirmed.`)) return;
          try {
            const r = await api(`/api/admin/appointments/${id}/status`, { method: "POST", body: { status: "Confirmed" } });
            showToast(r.message, "success");
            await loadAdminPortal();
          } catch (err) { showToast(err.message, "error"); }
        } else if (act === "cancel") {
          if (!confirm(`Cancel appointment #${id}?`)) return;
          try {
            const r = await api(`/api/appointments/${id}/cancel`, { method: "POST" });
            showToast(r.message, "success");
            await loadAdminPortal();
          } catch (err) { showToast(err.message, "error"); }
        } else if (act === "results") {
          openEnterResultsModal(appt, loadAdminPortal);
        } else if (act === "report") {
          openReportModal(id);
        } else if (act === "staff") {
          openAssignStaffModal(appt);
        } else if (act === "doctor") {
          openAssignDoctorModal(appt);
        } else if (act === "paid") {
          openAdminMarkPaidModal(appt);
        }
      };
    });
  }

  document.getElementById("adm-ap-search").onclick = () =>
    refreshRows(document.getElementById("adm-ap-q").value, document.getElementById("adm-ap-status").value);
  document.getElementById("adm-ap-status").onchange = () =>
    refreshRows(document.getElementById("adm-ap-q").value, document.getElementById("adm-ap-status").value);
  document.getElementById("adm-ap-clear").onclick = () => {
    document.getElementById("adm-ap-q").value = "";
    document.getElementById("adm-ap-status").value = "All";
    refreshRows();
  };
  refreshRows();
}

function openAssignStaffModal(appt) {
  const staff = state.adminData.staff;
  if (!staff.length) {
    showToast("Add staff members in the Staff tab first.", "warn");
    return;
  }
  const opts = staff.map((s) => `<option value="${s.id}" ${s.id === appt.staff_id ? "selected" : ""}>${s.id} - ${esc(s.name)} (${esc(s.role)})</option>`).join("");
  openModal(`Assign Staff - #${appt.id}`, `
    <div class="field"><label>Select Staff Member</label><select class="select" id="as-staff">${opts}</select></div>
    <button class="btn btn-primary" id="as-save">Assign</button>
  `, {
    onMount: (root) => {
      root.querySelector("#as-save").onclick = async () => {
        try {
          const r = await api(`/api/admin/appointments/${appt.id}/assign-staff`, {
            method: "POST",
            body: { staff_id: parseInt(root.querySelector("#as-staff").value, 10) },
          });
          showToast(r.message, "success");
          closeModal();
          await loadAdminPortal();
        } catch (err) { showToast(err.message, "error"); }
      };
    },
  });
}

function openAssignDoctorModal(appt) {
  const docs = state.adminData.doctors;
  if (!docs.length) {
    showToast("Add doctors in the Doctors tab first.", "warn");
    return;
  }
  const opts = docs.map((d) => `<option value="${d.id}" ${d.id === appt.doctor_id ? "selected" : ""}>${d.id} - ${esc(d.name)} (${esc(d.specialization)})</option>`).join("");
  openModal(`Assign Doctor - #${appt.id}`, `
    <div class="field"><label>Select Doctor</label><select class="select" id="ad-doc">${opts}</select></div>
    <button class="btn btn-primary" id="ad-save">Assign</button>
  `, {
    onMount: (root) => {
      root.querySelector("#ad-save").onclick = async () => {
        try {
          const r = await api(`/api/admin/appointments/${appt.id}/assign-doctor`, {
            method: "POST",
            body: { doctor_id: parseInt(root.querySelector("#ad-doc").value, 10) },
          });
          showToast(r.message, "success");
          closeModal();
          await loadAdminPortal();
        } catch (err) { showToast(err.message, "error"); }
      };
    },
  });
}

function openAdminMarkPaidModal(appt) {
  openModal(`Record Payment - #${appt.id}`, `
    <p>Patient: <strong>${esc(appt.patient_name)}</strong> | Amount: <strong>Rs. ${appt.amount.toFixed(2)}</strong></p>
    <div class="field">
      <label>Payment method</label>
      <select class="select" id="mp-method">
        <option value="Cash">Cash</option>
        <option value="UPI">UPI</option>
        <option value="Card">Card</option>
      </select>
    </div>
    <button class="btn btn-green" id="mp-save">✔ Confirm Payment</button>
  `, {
    onMount: (root) => {
      root.querySelector("#mp-save").onclick = async () => {
        try {
          const r = await api(`/api/admin/appointments/${appt.id}/mark-paid`, {
            method: "POST",
            body: { payment_method: root.querySelector("#mp-method").value },
          });
          showToast(r.message, "success");
          closeModal();
          await loadAdminPortal();
        } catch (err) { showToast(err.message, "error"); }
      };
    },
  });
}

function renderAdminPatientsTab(c) {
  c.innerHTML = `
    <div class="card">
      <div class="inline-bar">
        <input class="input" id="pat-q" placeholder="Search name, username, phone..." />
        <button class="btn btn-blue" id="pat-search">◎ Search</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Name</th><th>Username</th><th>Age</th><th>Phone</th></tr></thead>
          <tbody id="pat-tbody"></tbody>
        </table>
      </div>
    </div>
  `;
  function fill(rows) {
    document.getElementById("pat-tbody").innerHTML = rows.map((p) => `
      <tr><td>#${p.id}</td><td><strong>${esc(p.name)}</strong></td><td>${esc(p.username)}</td><td>${esc(p.age)}</td><td>${esc(p.phone)}</td></tr>
    `).join("") || `<tr><td colspan="5" class="muted-text">No patients found.</td></tr>`;
  }
  fill(state.adminData.patients);
  document.getElementById("pat-search").onclick = async () => {
    const res = await api(`/api/admin/patients?q=${encodeURIComponent(document.getElementById("pat-q").value)}`);
    fill(res.patients);
  };
}

function renderAdminPackagesTab(c) {
  const testChecks = Object.keys(state.meta.normal_ranges)
    .map((t) => `<label class="checkbox-item"><input type="checkbox" class="pkg-chk" value="${esc(t)}" /> ${esc(t)}</label>`)
    .join("");
  const rows = state.packages.map((p) => `
    <tr>
      <td><strong>${esc(p.name)}</strong></td>
      <td>Rs. ${p.price.toFixed(0)}</td>
      <td>${esc(p.tests.join(", "))}</td>
      <td>
        <div class="actions-cell">
          <button class="btn btn-sm btn-blue" data-pk-edit="${esc(p.name)}">Edit</button>
          <button class="btn btn-sm btn-red" data-pk-del="${esc(p.name)}">Delete</button>
        </div>
      </td>
    </tr>
  `).join("");

  c.innerHTML = `
    <div class="card">
      <h3>Packages</h3>
      <div class="table-wrap" style="margin-bottom:16px;">
        <table><thead><tr><th>Name</th><th>Price</th><th>Tests</th><th>Actions</th></tr></thead><tbody>${rows}</tbody></table>
      </div>
      <h3>Save Package (Add / Update)</h3>
      <form id="pkg-form">
        <div class="form-grid">
          <div class="field"><label>Package Name</label><input class="input" id="pk-name" required /></div>
          <div class="field"><label>Price (Rs.)</label><input class="input" id="pk-price" type="number" step="0.01" min="1" required /></div>
        </div>
        <div class="checkbox-grid">${testChecks}</div>
        <button class="btn btn-primary" type="submit">✔ Save Package</button>
      </form>
    </div>
  `;

  c.querySelectorAll("[data-pk-edit]").forEach((b) => {
    b.onclick = () => {
      const p = state.packages.find((x) => x.name === b.dataset.pkEdit);
      if (!p) return;
      document.getElementById("pk-name").value = p.name;
      document.getElementById("pk-price").value = p.price;
      c.querySelectorAll(".pkg-chk").forEach((chk) => {
        chk.checked = p.tests.includes(chk.value);
      });
    };
  });
  c.querySelectorAll("[data-pk-del]").forEach((b) => {
    b.onclick = async () => {
      const name = b.dataset.pkDel;
      if (!confirm(`Delete package '${name}'?`)) return;
      try {
        const res = await api(`/api/admin/packages/${encodeURIComponent(name)}`, { method: "DELETE" });
        showToast(res.message, "success");
        await loadAdminPortal();
      } catch (err) { showToast(err.message, "error"); }
    };
  });
  document.getElementById("pkg-form").onsubmit = async (e) => {
    e.preventDefault();
    const tests = Array.from(c.querySelectorAll(".pkg-chk:checked")).map((x) => x.value);
    try {
      const res = await api("/api/admin/packages", {
        method: "POST",
        body: {
          name: document.getElementById("pk-name").value,
          price: document.getElementById("pk-price").value,
          tests,
        },
      });
      showToast(res.message, "success");
      await loadAdminPortal();
    } catch (err) { showToast(err.message, "error"); }
  };
}

function renderAdminFeedbackTab(c) {
  const rows = state.adminData.feedback.map((f) => `
    <tr><td>#${f.id}</td><td>${esc(f.patient)}</td><td>${esc(f.package)}</td><td><strong>${f.rating} ★</strong></td><td>${esc(f.comment)}</td></tr>
  `).join("");
  c.innerHTML = `
    <div class="card">
      <h3>Patient Feedback</h3>
      <div class="table-wrap">
        <table><thead><tr><th>ID</th><th>Patient</th><th>Package</th><th>Rating</th><th>Comment</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="5" class="muted-text">No feedback submitted yet.</td></tr>`}</tbody></table>
      </div>
    </div>
  `;
}

function renderAdminStaffTab(c) {
  const rows = state.adminData.staff.map((s) => `
    <tr>
      <td>#${s.id}</td><td><strong>${esc(s.name)}</strong></td><td>${esc(s.role)}</td><td>${esc(s.phone)}</td><td>${esc(s.availability)}</td>
      <td><button class="btn btn-sm btn-red" data-st-del="${s.id}">Delete</button></td>
    </tr>
  `).join("");
  c.innerHTML = `
    <div class="card">
      <h3>Staff Members</h3>
      <div class="table-wrap" style="margin-bottom:16px;">
        <table><thead><tr><th>ID</th><th>Name</th><th>Role</th><th>Phone</th><th>Availability</th><th>Action</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="6" class="muted-text">No staff members added yet.</td></tr>`}</tbody></table>
      </div>
      <h3>Add Staff</h3>
      <form id="st-form" class="form-grid">
        <div class="field"><label>Name</label><input class="input" id="st-name" required /></div>
        <div class="field"><label>Role</label><input class="input" id="st-role" required /></div>
        <div class="field"><label>Phone (10 digits)</label><input class="input" id="st-phone" maxlength="10" /></div>
        <div class="field"><label>Availability</label><input class="input" id="st-avail" /></div>
        <div style="grid-column:1/-1;"><button class="btn btn-primary" type="submit">+ Add Staff</button></div>
      </form>
    </div>
  `;
  c.querySelectorAll("[data-st-del]").forEach((b) => {
    b.onclick = async () => {
      if (!confirm("Remove selected staff member?")) return;
      await api(`/api/admin/staff/${b.dataset.stDel}`, { method: "DELETE" });
      showToast("Staff member deleted.", "success");
      await loadAdminPortal();
    };
  });
  document.getElementById("st-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/admin/staff", {
        method: "POST",
        body: {
          name: document.getElementById("st-name").value,
          role: document.getElementById("st-role").value,
          phone: document.getElementById("st-phone").value,
          availability: document.getElementById("st-avail").value,
        },
      });
      showToast(res.message, "success");
      await loadAdminPortal();
    } catch (err) { showToast(err.message, "error"); }
  };
}

function renderAdminDoctorsTab(c) {
  const clinicOpts = state.clinics
    .map((cl) => `<option value="${cl.id}">${esc(cl.name)} (${esc(cl.area)})</option>`)
    .join("");
  const rows = state.adminData.doctors.map((d) => `
    <tr>
      <td>#${d.id}</td>
      <td><strong>${esc(d.name)}</strong><br/><span class="muted-text">${esc(d.qualification)}</span></td>
      <td>${esc(d.specialization)}</td>
      <td><span class="chip chip-clinic">${esc(d.clinic_name)}${d.clinic_area ? ` (${esc(d.clinic_area)})` : ""}</span></td>
      <td>${d.username ? `<code>${esc(d.username)}</code>` : `<span class="muted-text">—</span>`}</td>
      <td>${esc(d.phone)}</td>
      <td>${esc(d.availability)}</td>
      <td style="max-width:260px;font-size:12.5px;">${esc(d.consultation_info || "—")}</td>
      <td><button class="btn btn-sm btn-red" data-doc-del="${d.id}">Delete</button></td>
    </tr>
  `).join("");
  c.innerHTML = `
    <div class="card">
      <h3>Doctors Directory (${state.adminData.doctors.length})</h3>
      <div class="table-wrap" style="margin-bottom:18px;">
        <table><thead><tr><th>ID</th><th>Name &amp; Qualification</th><th>Specialization</th><th>Clinic</th><th>Login ID</th><th>Phone</th><th>Availability</th><th>Consultation Info</th><th>Action</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="9" class="muted-text">No doctors added yet.</td></tr>`}</tbody></table>
      </div>
      <h3>Add Doctor</h3>
      <form id="doc-form" class="form-grid">
        <div class="field"><label>Name *</label><input class="input" id="dc-name" required /></div>
        <div class="field"><label>Qualification</label><input class="input" id="dc-qual" /></div>
        <div class="field"><label>Specialization *</label><input class="input" id="dc-spec" required /></div>
        <div class="field"><label>Clinic</label><select class="select" id="dc-clinic"><option value="">Main Centre / Unassigned</option>${clinicOpts}</select></div>
        <div class="field"><label>Phone (10 digits)</label><input class="input" id="dc-phone" maxlength="10" /></div>
        <div class="field"><label>Availability</label><input class="input" id="dc-avail" /></div>
        <div class="field" style="grid-column:1/-1;"><label>Consultation Info</label><input class="input" id="dc-info" /></div>
        <div class="field"><label>Login Username (optional)</label><input class="input" id="dc-user" /></div>
        <div class="field"><label>Login Password (optional, min 8)</label><input class="input" id="dc-pass" type="password" /></div>
        <div style="grid-column:1/-1;"><button class="btn btn-primary" type="submit">+ Add Doctor</button></div>
      </form>
    </div>
  `;
  c.querySelectorAll("[data-doc-del]").forEach((b) => {
    b.onclick = async () => {
      if (!confirm("Delete selected doctor?")) return;
      await api(`/api/admin/doctors/${b.dataset.docDel}`, { method: "DELETE" });
      showToast("Doctor deleted.", "success");
      await loadAdminPortal();
    };
  });
  document.getElementById("doc-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/admin/doctors", {
        method: "POST",
        body: {
          name: document.getElementById("dc-name").value,
          qualification: document.getElementById("dc-qual").value,
          specialization: document.getElementById("dc-spec").value,
          clinic_id: document.getElementById("dc-clinic").value || null,
          phone: document.getElementById("dc-phone").value,
          availability: document.getElementById("dc-avail").value,
          consultation_info: document.getElementById("dc-info").value,
          username: document.getElementById("dc-user").value,
          password: document.getElementById("dc-pass").value,
        },
      });
      showToast(res.message, "success");
      await loadAdminPortal();
    } catch (err) { showToast(err.message, "error"); }
  };
}

function renderAdminInventoryTab(c) {
  const rows = state.adminData.inventory.map((i) => `
    <tr>
      <td>#${i.id}</td><td><strong>${esc(i.item)}</strong></td><td>${i.quantity}</td><td>${esc(i.unit)}</td><td>${i.minimum}</td>
      <td>${i.low_stock ? `<span class="badge badge-high">LOW STOCK</span>` : `<span class="badge badge-normal">OK</span>`}</td>
      <td><button class="btn btn-sm btn-red" data-inv-del="${i.id}">Delete</button></td>
    </tr>
  `).join("");
  c.innerHTML = `
    <div class="card">
      <h3>Inventory</h3>
      <div class="table-wrap" style="margin-bottom:16px;">
        <table><thead><tr><th>ID</th><th>Item</th><th>Quantity</th><th>Unit</th><th>Minimum</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="7" class="muted-text">No inventory items yet.</td></tr>`}</tbody></table>
      </div>
      <h3>Save / Update Inventory Item</h3>
      <form id="inv-form" class="form-grid">
        <div class="field"><label>Item</label><input class="input" id="iv-item" required /></div>
        <div class="field"><label>Quantity</label><input class="input" id="iv-qty" type="number" min="0" required /></div>
        <div class="field"><label>Unit</label><input class="input" id="iv-unit" value="units" /></div>
        <div class="field"><label>Minimum Stock</label><input class="input" id="iv-min" type="number" min="0" required /></div>
        <div style="grid-column:1/-1;"><button class="btn btn-primary" type="submit">✔ Save / Update</button></div>
      </form>
    </div>
  `;
  c.querySelectorAll("[data-inv-del]").forEach((b) => {
    b.onclick = async () => {
      if (!confirm("Delete selected inventory item?")) return;
      await api(`/api/admin/inventory/${b.dataset.invDel}`, { method: "DELETE" });
      showToast("Inventory item deleted.", "success");
      await loadAdminPortal();
    };
  });
  document.getElementById("inv-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/admin/inventory", {
        method: "POST",
        body: {
          item: document.getElementById("iv-item").value,
          quantity: document.getElementById("iv-qty").value,
          unit: document.getElementById("iv-unit").value,
          minimum: document.getElementById("iv-min").value,
        },
      });
      showToast(res.message, "success");
      await loadAdminPortal();
    } catch (err) { showToast(err.message, "error"); }
  };
}

async function renderAdminClinicsTab(c) {
  let editClinicId = state.clinics.length ? state.clinics[0].id : null;
  const clinicRows = state.clinics.map((cl) => `
    <tr>
      <td>#${cl.id}</td><td><strong>${esc(cl.name)}</strong></td><td>${esc(cl.area)}</td>
      <td>${esc(cl.address)}</td><td>${esc(cl.phone)}</td><td>${esc(cl.timings)}</td><td>${cl.rating.toFixed(1)}</td>
      <td><button class="btn btn-sm btn-blue" data-cl-sel="${cl.id}">Select / Edit</button></td>
    </tr>
  `).join("");
  const pkgOptions = state.packages.map((p) => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join("");

  c.innerHTML = `
    <div class="card">
      <h3>Clinics</h3>
      <div class="table-wrap" style="margin-bottom:16px;">
        <table><thead><tr><th>ID</th><th>Name</th><th>Area</th><th>Address</th><th>Phone</th><th>Hours</th><th>Rating</th><th>Action</th></tr></thead>
        <tbody>${clinicRows}</tbody></table>
      </div>
      <div class="inline-bar">
        <h3 style="margin:0;">Save Clinic (Add / Update)</h3>
        <button class="btn btn-sm btn-slate" id="cl-new">+ New Clinic</button>
      </div>
      <form id="cl-form" class="form-grid">
        <div class="field"><label>Name</label><input class="input" id="cl-name" required /></div>
        <div class="field"><label>Area</label><input class="input" id="cl-area" /></div>
        <div class="field"><label>Phone (10 digits)</label><input class="input" id="cl-phone" maxlength="10" /></div>
        <div class="field"><label>Hours</label><input class="input" id="cl-hours" /></div>
        <div class="field" style="grid-column:1/-1;"><label>Address</label><input class="input" id="cl-addr" required /></div>
        <div style="grid-column:1/-1;"><button class="btn btn-primary" type="submit">✔ Save Clinic</button></div>
      </form>
    </div>

    <div class="card">
      <h3>Package Prices at Selected Clinic <span id="cl-price-title" class="muted-text"></span></h3>
      <div class="table-wrap" style="margin-bottom:14px;">
        <table><thead><tr><th>Package</th><th>Price (Rs.)</th><th>Tests</th><th>Action</th></tr></thead><tbody id="cl-price-tbody"></tbody></table>
      </div>
      <div class="inline-bar">
        <select class="select" id="cl-pk-pick">${pkgOptions}</select>
        <input class="input" id="cl-pk-price" type="number" min="1" placeholder="Price (Rs.)" style="width:140px;" />
        <button class="btn btn-green" id="cl-pk-save">✔ Save Price</button>
      </div>
    </div>
  `;

  async function populateClinic(cid) {
    editClinicId = cid;
    const cl = state.clinics.find((x) => x.id === cid);
    document.getElementById("cl-name").value = cl ? cl.name : "";
    document.getElementById("cl-area").value = cl ? cl.area : "";
    document.getElementById("cl-phone").value = cl ? cl.phone : "";
    document.getElementById("cl-hours").value = cl ? cl.timings : "";
    document.getElementById("cl-addr").value = cl ? cl.address : "";
    document.getElementById("cl-price-title").textContent = cl ? `— ${cl.name}` : "";

    const tbody = document.getElementById("cl-price-tbody");
    if (!cid) {
      tbody.innerHTML = `<tr><td colspan="4" class="muted-text">Select a clinic above.</td></tr>`;
      return;
    }
    const { packages } = await api(`/api/clinics/${cid}/packages`);
    tbody.innerHTML = packages.map((p) => `
      <tr>
        <td><strong>${esc(p.name)}</strong></td>
        <td>Rs. ${p.price.toFixed(0)}</td>
        <td>${esc(p.tests.join(", "))}</td>
        <td>
          <div class="actions-cell">
            <button class="btn btn-sm btn-blue" data-cp-edit="${esc(p.name)}" data-cp-val="${p.price}">Edit</button>
            <button class="btn btn-sm btn-red" data-cp-rem="${esc(p.name)}">Remove</button>
          </div>
        </td>
      </tr>
    `).join("") || `<tr><td colspan="4" class="muted-text">No packages offered at this clinic.</td></tr>`;

    tbody.querySelectorAll("[data-cp-edit]").forEach((b) => {
      b.onclick = () => {
        document.getElementById("cl-pk-pick").value = b.dataset.cpEdit;
        document.getElementById("cl-pk-price").value = b.dataset.cpVal;
      };
    });
    tbody.querySelectorAll("[data-cp-rem]").forEach((b) => {
      b.onclick = async () => {
        await api(`/api/admin/clinics/${cid}/price/${encodeURIComponent(b.dataset.cpRem)}`, { method: "DELETE" });
        showToast("Package removed from clinic.", "success");
        populateClinic(cid);
      };
    });
  }

  c.querySelectorAll("[data-cl-sel]").forEach((b) => {
    b.onclick = () => populateClinic(parseInt(b.dataset.clSel, 10));
  });
  document.getElementById("cl-new").onclick = () => populateClinic(null);
  document.getElementById("cl-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/admin/clinics", {
        method: "POST",
        body: {
          id: editClinicId,
          name: document.getElementById("cl-name").value,
          area: document.getElementById("cl-area").value,
          phone: document.getElementById("cl-phone").value,
          timings: document.getElementById("cl-hours").value,
          address: document.getElementById("cl-addr").value,
        },
      });
      showToast(res.message, "success");
      await loadAdminPortal();
    } catch (err) { showToast(err.message, "error"); }
  };
  document.getElementById("cl-pk-save").onclick = async () => {
    if (!editClinicId) {
      showToast("Select a clinic first.", "warn");
      return;
    }
    try {
      const res = await api(`/api/admin/clinics/${editClinicId}/price`, {
        method: "POST",
        body: {
          package: document.getElementById("cl-pk-pick").value,
          price: document.getElementById("cl-pk-price").value,
        },
      });
      showToast(res.message, "success");
      populateClinic(editClinicId);
    } catch (err) { showToast(err.message, "error"); }
  };

  if (editClinicId) await populateClinic(editClinicId);
}

function renderAdminSummaryTab(c) {
  const s = state.adminData.summary;
  const totalStatus = Object.values(s.by_status).reduce((a, b) => a + b, 0) || 1;
  const colors = { Booked: "#2563eb", Confirmed: "#16845b", Completed: "#0f766e", Cancelled: "#94a3b8" };
  const statusBars = Object.entries(s.by_status).map(([name, cnt]) => `
    <div class="progress-row">
      <div class="progress-header"><span>${name}</span><span style="color:${colors[name]}">${cnt}</span></div>
      <div class="progress-track"><div class="progress-fill" style="width:${(cnt / totalStatus) * 100}%;background:${colors[name]}"></div></div>
    </div>
  `).join("");

  c.innerHTML = `
    <div class="grid-2">
      <div class="card">
        <div class="svg-box">${renderBarChartSvg(s.by_package, "Bookings per Package")}</div>
      </div>
      <div class="card">
        <h3>Appointment Status Breakdown</h3>
        ${statusBars}
        <hr style="border:none;border-top:1px solid var(--border);margin:14px 0;" />
        <p><strong>Total appointments:</strong> ${s.total}</p>
        <p><strong>Average patient rating:</strong> ${s.avg_rating === null ? "—" : `${s.avg_rating} / 5 ★`}</p>
      </div>
    </div>
  `;
}

async function openAdminNotificationsModal() {
  try {
    const { notifications } = await api("/api/admin/notifications");
    state.adminData.summary.unread_notifications = 0;
    const nb = document.getElementById("adm-notifs");
    if (nb) nb.textContent = "✉ Notifications";
    const rows = notifications.map((n) => `
      <tr><td>#${n.id}</td><td>${esc(n.created_at)}</td><td>${esc(n.message)}</td><td>${statusBadge(n.state)}</td></tr>
    `).join("");
    openModal("Admin Notifications", `
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Time</th><th>Message</th><th>State</th></tr></thead>
          <tbody>${rows || `<tr><td colspan="4" class="muted-text">No admin notifications yet.</td></tr>`}</tbody>
        </table>
      </div>
    `, { wide: true });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function openAdminDoctorDashboardModal() {
  const docs = state.adminData.doctors;
  if (!docs.length) {
    showToast("No doctors available. Add doctors from the Doctors tab.", "info");
    return;
  }
  const opts = docs.map((d) => `<option value="${d.id}">${d.id} - ${esc(d.name)} (${esc(d.specialization)})</option>`).join("");
  openModal("Doctor Dashboard (Admin View)", `
    <div class="inline-bar">
      <label><strong>Select Doctor:</strong></label>
      <select class="select" id="add-doc-sel">${opts}</select>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>ID</th><th>Patient</th><th>Package</th><th>Date</th><th>Slot</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody id="add-doc-tbody"></tbody>
      </table>
    </div>
  `, {
    wide: true,
    onMount: (root) => {
      const sel = root.querySelector("#add-doc-sel");
      const tbody = root.querySelector("#add-doc-tbody");
      async function loadDocAppts() {
        const res = await api(`/api/admin/doctor-appointments/${sel.value}`);
        tbody.innerHTML = res.appointments.map((a) => `
          <tr>
            <td>#${a.id}</td><td>${esc(a.patient_name)}</td><td>${esc(a.package)}</td><td>${esc(a.date)}</td><td>${esc(a.slot)}</td><td>${statusBadge(a.status)}</td>
            <td>
              <div class="actions-cell">
                <button class="btn btn-sm btn-slate" data-da="hist" data-id="${a.id}">History</button>
                ${a.status === "Completed" ? `<button class="btn btn-sm btn-blue" data-da="rep" data-id="${a.id}">Report</button>` : ""}
                ${a.status === "Confirmed" ? `<button class="btn btn-sm btn-green" data-da="res" data-id="${a.id}">Enter Results</button>` : ""}
              </div>
            </td>
          </tr>
        `).join("") || `<tr><td colspan="7" class="muted-text">No appointments assigned to this doctor.</td></tr>`;

        tbody.querySelectorAll("[data-da]").forEach((b) => {
          const id = parseInt(b.dataset.id, 10);
          const act = b.dataset.da;
          const appt = res.appointments.find((x) => x.id === id);
          b.onclick = async () => {
            if (act === "rep") openReportModal(id);
            else if (act === "res") openEnterResultsModal(appt, loadAdminPortal);
            else if (act === "hist") {
              const h = await api(`/api/appointments/${id}/patient-history`);
              openModal(`Patient Medical History - ${h.patient_name}`, `
                <p class="muted-text">Last updated: ${esc(h.updated_at || "Not recorded")}</p>
                <div class="helper-box">${esc(h.details || "No history provided.")}</div>
              `);
            }
          };
        });
      }
      sel.onchange = loadDocAppts;
      loadDocAppts();
    },
  });
}

function openCalendarModal() {
  const curMonth = state.meta.today.slice(0, 7);
  openModal("Appointment Calendar", `
    <div class="inline-bar">
      <label><strong>Month (YYYY-MM):</strong></label>
      <input class="input" id="cal-month" value="${esc(curMonth)}" style="width:140px;" />
      <button class="btn btn-primary" id="cal-load">Show Month</button>
    </div>
    <div class="table-wrap">
      <table><thead><tr><th>Date</th><th>Count</th><th>Appointments</th></tr></thead><tbody id="cal-tbody"></tbody></table>
    </div>
  `, {
    wide: true,
    onMount: (root) => {
      async function load() {
        try {
          const res = await api(`/api/admin/calendar?month=${encodeURIComponent(root.querySelector("#cal-month").value)}`);
          root.querySelector("#cal-tbody").innerHTML = res.days.map((d) => `
            <tr><td><strong>${esc(d.date)}</strong></td><td>${d.count}</td><td>${esc(d.details)}</td></tr>
          `).join("") || `<tr><td colspan="3" class="muted-text">No active appointments in this month.</td></tr>`;
        } catch (err) {
          showToast(err.message, "error");
        }
      }
      root.querySelector("#cal-load").onclick = load;
      load();
    },
  });
}

// =========================================================================
// Bootstrap
// =========================================================================
async function loadAppAfterAuth() {
  if (!state.meta) {
    state.meta = await api("/api/meta");
  }
  if (!state.user) {
    renderAuth();
    return;
  }
  if (state.user.role === "admin") {
    await loadAdminPortal();
  } else if (state.user.role === "doctor") {
    await loadDoctorPortal();
  } else {
    await loadPatientPortal();
  }
}

async function init() {
  try {
    const [meta, me] = await Promise.all([api("/api/meta"), api("/api/me")]);
    state.meta = meta;
    state.user = me.user;
    await loadAppAfterAuth();
  } catch (err) {
    appEl.innerHTML = `<div class="container"><div class="banner banner-danger">Failed to initialize: ${esc(err.message)}</div></div>`;
  }
}

init();
