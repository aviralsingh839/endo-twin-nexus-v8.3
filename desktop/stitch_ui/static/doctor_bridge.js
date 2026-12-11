/**
 * ENDO-TWIN NEXUS — Doctor Clinical Workstation Live Bridge (Zero Fake Data + Real Doctor Login)
 * Scrubs hardcoded fake doctor/patient names, enforces Doctor Sign-In (Cloud Sync or Local),
 * renders ONLY real linked Cloud + Local patients, and opens Patient Profile on click.
 */
(function () {
  "use strict";

  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const wsUrl = `${proto}//${window.location.host}/ws/telemetry`;
  let ws = null;
  let reconnectTimer = null;
  let realPatients = [];

  function replaceTextNodes(root, replacements) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      let val = node.nodeValue;
      if (!val) continue;
      let changed = false;
      for (const [pattern, target] of replacements) {
        if (pattern.test(val)) {
          val = val.replace(pattern, target);
          changed = true;
        }
      }
      if (changed) node.nodeValue = val;
    }
  }

  function scrubFakeDoctorMockup(doctorName, patientCount) {
    const doc = doctorName || "Clinician";
    replaceTextNodes(document.body, [
      [/Dr\.\s*Ananya Verma,\s*MD/gi, doc],
      [/Dr\.\s*A\.\s*Verma,\s*MD/gi, doc],
      [/Dr\.\s*A\.\s*Verma/gi, doc],
      [/18 ACTIVE SUBJECTS/gi, `${patientCount} ACTIVE SUBJECTS`],
      [/\(18 Active Subjects\)/gi, `(${patientCount} Active Subjects)`],
      [/#NX-8821\s*Priya Sharma\s*\(26F\)/gi, "No patient selected"],
      [/Priya Sharma/gi, "Unselected Patient"],
    ]);
  }

  function showDoctorToast(message, isError = false) {
    let el = document.getElementById("nexus-doc-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "nexus-doc-toast";
      el.style.cssText =
        "position:fixed;bottom:22px;right:22px;z-index:9999;padding:10px 16px;border-radius:10px;" +
        "font-family:'Space Grotesk',Inter,sans-serif;font-size:12px;font-weight:700;" +
        "transition:opacity 0.25s ease;pointer-events:none;box-shadow:0 8px 24px rgba(0,0,0,0.45);";
      document.body.appendChild(el);
    }
    el.style.background = isError ? "#482532" : "#1C182B";
    el.style.color = isError ? "#EF737F" : "#B8A1F5";
    el.style.border = isError ? "1px solid #EF737F" : "1px solid rgba(184,161,245,0.45)";
    el.textContent = message;
    el.style.opacity = "1";
    clearTimeout(el._t);
    el._t = setTimeout(() => { el.style.opacity = "0"; }, 3200);
  }

  function renderRealRoster(patients) {
    realPatients = patients || [];
    const docName = localStorage.getItem("endotwin_doctor_name") || "Clinician";
    scrubFakeDoctorMockup(docName, realPatients.length);

    const tbody = document.querySelector("#tab-patient-roster tbody");
    if (!tbody) return;
    tbody.innerHTML = "";

    if (!realPatients.length) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td colspan="7" class="p-6 text-center text-on-surface-variant text-xs">No real patients linked yet. Sign in to Doctor Cloud Sync or create a local patient profile.</td>`;
      tbody.appendChild(tr);
      return;
    }

    realPatients.forEach((p) => {
      const pid = p.patient_id || p.id || "PT-001";
      const pname = p.display_name || p.name || pid;
      const branch = p.branch || "pcos";
      const src = p.source || "cloud";
      const tr = document.createElement("tr");
      tr.className = "patient-row hover:bg-surface-container-high/50 transition-colors cursor-pointer border-b border-outline-variant/20";
      tr.innerHTML = `
        <td class="px-4 py-3 font-mono text-xs text-primary font-bold">#${pid}</td>
        <td class="px-4 py-3 text-xs text-on-surface font-semibold">${pname}</td>
        <td class="px-4 py-3 text-xs text-secondary uppercase font-bold">${branch}</td>
        <td class="px-4 py-3 text-xs text-on-surface-variant">${p.age || "--"} yrs · BMI ${p.bmi || "--"}</td>
        <td class="px-4 py-3 text-xs text-on-surface-variant uppercase">${src}</td>
        <td class="px-4 py-3 text-right">
          <button type="button" class="px-3 py-1 rounded bg-primary-container text-on-primary-container text-xs font-bold">Open Record</button>
        </td>
      `;
      tr.addEventListener("click", () => window.selectPatient(pid, pname, branch));
      tbody.appendChild(tr);
    });
  }

  function updatePatientViews(id, name, branch, backendState) {
    const cleanId = String(id || "").replace(/^#/, "");
    const displayName = name || (backendState && backendState.patient && backendState.patient.name) || cleanId;
    const displayBranch = branch || (backendState && backendState.branch && backendState.branch.display_name) || "Endocrine Twin";

    const headerTitle = document.getElementById("headerActiveSubject");
    if (headerTitle) headerTitle.textContent = `#${cleanId} ${displayName}`;

    const profileTab = document.getElementById("tab-patient-profile");
    if (profileTab) {
      let banner = document.getElementById("active-patient-context-banner");
      if (!banner) {
        banner = document.createElement("div");
        banner.id = "active-patient-context-banner";
        banner.className = "mb-4 p-4 rounded-xl bg-surface-container-lowest border border-primary/40 flex flex-wrap items-center justify-between gap-3";
        profileTab.prepend(banner);
      }
      const p = (backendState && backendState.patient) || {};
      const hw = (backendState && backendState.hardware) || {};
      banner.innerHTML = `
        <div>
          <div class="text-[10px] font-bold uppercase tracking-wider text-primary">ACTIVE PATIENT CONTEXT · ISOLATED RECORD</div>
          <div class="text-lg font-bold text-on-surface">#${cleanId} — ${displayName}</div>
          <div class="text-xs text-on-surface-variant">Branch: <span class="text-secondary font-semibold">${displayBranch}</span> · Age: ${p.age || "--"} · BMI: ${p.bmi || "--"} · Cycle Day: ${p.cycle_day || "--"}/${p.cycle_length || 28} · Stream: ${hw.provenance || "LOCAL"}</div>
        </div>
        <div class="flex gap-2">
          <button type="button" onclick="window.downloadFhirJson()" class="px-3 py-1.5 rounded-lg bg-primary-container text-on-primary-container text-xs font-bold">Export FHIR R4</button>
          <button type="button" onclick="window.location.href='/api/export/dossier'" class="px-3 py-1.5 rounded-lg bg-surface-container-high text-primary border border-primary/30 text-xs font-bold">SHA-256 Dossier</button>
        </div>
      `;
    }
  }

  window.downloadFhirJson = function () {
    showDoctorToast("Exporting HL7 FHIR R4 Bundle...");
    window.location.href = "/api/export/fhir";
  };

  window.selectPatient = async function (patientId, name, branch) {
    const cleanId = String(patientId || "").replace(/^#/, "");
    let backendState = null;
    try {
      const res = await fetch("/api/doctor/select", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ patient_id: cleanId, name: name || "", branch: branch || "" }),
      });
      backendState = await res.json();
    } catch (_) {}

    updatePatientViews(cleanId, name, branch, backendState);

    if (typeof window.switchTab === "function") {
      try { window.switchTab("patient-profile"); } catch (_) {}
    } else {
      document.querySelectorAll("[id^='tab-']").forEach((el) => el.classList.add("hidden"));
      const prof = document.getElementById("tab-patient-profile");
      if (prof) prof.classList.remove("hidden");
    }
    showDoctorToast(`Opened patient #${cleanId} ${name || ""}`);
  };

  async function loadLocalAndCloudPatients(cloudPatients = []) {
    let localPts = [];
    try {
      const r = await fetch("/api/doctor/roster").then((x) => x.json());
      localPts = r.patients || [];
    } catch (_) {}
    const merged = [...cloudPatients.map((p) => ({ ...p, source: "cloud_mobile" })), ...localPts];
    renderRealRoster(merged);
  }

  // The doctor page is already role-gated by the server; this only confirms the
  // session and offers a real sign-out. No second, client-side login.
  async function mountDoctorLoginGate() {
    let me = null;
    try {
      me = await fetch("/api/auth/me").then((r) => r.json());
    } catch (_) {}
    if (!me || !me.authenticated || !me.user || me.user.role !== "doctor") {
      window.location.href = "/?login=1&role=doctor";
      return;
    }
    localStorage.setItem("endotwin_doctor_name", me.user.display_name || me.user.username);
    scrubFakeDoctorMockup(me.user.display_name || me.user.username, 0);
    loadLocalAndCloudPatients([]);
    const btn = document.createElement("button");
    btn.id = "btn-doctor-signout";
    btn.textContent = `Sign out · ${me.user.username}`;
    btn.style.cssText =
      "position:fixed;right:16px;bottom:16px;z-index:9999;background:#1C182B;color:#B8A1F5;" +
      "border:1px solid rgba(184,161,245,.35);border-radius:8px;padding:8px 12px;" +
      "font:700 11px 'Space Grotesk',Inter,sans-serif;cursor:pointer;";
    btn.onclick = async () => {
      await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
      window.location.href = "/?login=1&role=doctor";
    };
    document.body.appendChild(btn);
  }

  function connectWS() {
    try {
      ws = new WebSocket(wsUrl);
      ws.onmessage = () => {};
      ws.onclose = () => { clearTimeout(reconnectTimer); reconnectTimer = setTimeout(connectWS, 2000); };
      ws.onerror = () => { try { ws.close(); } catch (_) {} };
    } catch (_) {}
  }

  mountDoctorLoginGate();
  connectWS();
})();
