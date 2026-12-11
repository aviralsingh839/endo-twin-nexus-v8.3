/**
 * ENDO-TWIN NEXUS — Patient Workstation Live Bridge (Zero Fake Data + Real Login Gate)
 * Scrubs hardcoded mockup names/values, enforces real Patient Login (Cloud Sync or Local),
 * and binds all live telemetry & controls to the Python FastAPI + WebSocket backend.
 */
(function () {
  "use strict";

  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const wsUrl = `${proto}//${window.location.host}/ws/telemetry`;
  let ws = null;
  let reconnectTimer = null;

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

  function scrubMockupPlaceholders(patientName, patientId) {
    const cleanName = patientName || "Patient";
    const cleanId = patientId || "LOCAL-001";
    replaceTextNodes(document.body, [
      [/Priya Sharma,\s*26F/gi, cleanName],
      [/Priya Sharma/gi, cleanName],
      [/#NX-8821/gi, `#${cleanId}`],
      [/Dr\.\s*A\.\s*Verma\s*\(Endocrinology\):/gi, "Clinician Sync:"],
      [/Baseline established;\s*continue luteal phase monitoring\./gi, "Connect Cloud Sync in Settings to receive clinician notes."],
    ]);
  }

  function buildSvgWavePath(samples, width, height, baselineY) {
    if (!samples || samples.length < 2) {
      return `M0,${baselineY} L${width},${baselineY}`;
    }
    let min = Infinity;
    let max = -Infinity;
    for (let i = 0; i < samples.length; i++) {
      const v = Number(samples[i]);
      if (v < min) min = v;
      if (v > max) max = v;
    }
    const rawSpan = max - min;
    if (rawSpan < 1.5) {
      return `M0,${baselineY} L${width},${baselineY}`;
    }
    const mid = (min + max) * 0.5;
    const halfSpan = Math.max(rawSpan * 0.5, 6.0);
    const lo = mid - halfSpan;
    const span = halfSpan * 2.0;
    const step = width / (samples.length - 1);
    const pad = 10;
    const amp = Math.max(8, height - pad * 2);
    const pts = [];
    for (let i = 0; i < samples.length; i++) {
      const x = (i * step).toFixed(1);
      const norm = Math.max(0, Math.min(1, (Number(samples[i]) - lo) / span));
      const y = (height - pad - norm * amp).toFixed(1);
      pts.push(i === 0 ? `M${x},${y}` : `L${x},${y}`);
    }
    return pts.join(" ");
  }

  function applyState(state) {
    if (!state) return;
    const pt = state.patient || {};
    const hw = state.hardware || {};
    const tel = state.telemetry || {};
    const waves = state.waves || {};
    const isConnected = Boolean(hw.connected);
    const isDemo = hw.provenance === "DEMO_SIMULATION";

    // Scrub any remaining placeholder identity with real logged-in patient
    const savedName = localStorage.getItem("endotwin_patient_name") || pt.name || "Patient";
    const savedId = localStorage.getItem("endotwin_patient_id") || pt.id || "PT-001";
    scrubMockupPlaceholders(savedName, savedId);

    // 1. Hardware connection pill in top bar
    const connDot = document.getElementById("conn-indicator-dot");
    const connText = document.getElementById("conn-text");
    if (connDot && connText) {
      if (isConnected && !isDemo) {
        connDot.innerHTML =
          '<span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-secondary opacity-75"></span>' +
          '<span class="relative inline-flex rounded-full h-2 w-2 bg-secondary"></span>';
        connText.textContent = hw.detail || "ESP32-S3 Connected";
        connText.className = "font-label-mono text-label-mono text-secondary tracking-wide";
      } else if (isConnected && isDemo) {
        connDot.innerHTML =
          '<span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#F2C078] opacity-75"></span>' +
          '<span class="relative inline-flex rounded-full h-2 w-2 bg-[#F2C078]"></span>';
        connText.textContent = hw.detail || "DEMO SIMULATION (Synthetic — No Hardware)";
        connText.className = "font-label-mono text-label-mono text-[#F2C078] tracking-wide";
      } else {
        connDot.innerHTML = '<span class="relative inline-flex rounded-full h-2 w-2 bg-error"></span>';
        connText.textContent = hw.detail || "ESP32-S3 Disconnected — Awaiting Hardware";
        connText.className = "font-label-mono text-label-mono text-error tracking-wide";
      }
    }

    // 2. Stream validation badge & watchdog
    const streamBadge = document.getElementById("stream-status-badge");
    const watchdogStatus = document.getElementById("watchdog-header-status");
    if (streamBadge) {
      if (isConnected && !isDemo) {
        streamBadge.innerHTML =
          '<span class="w-2 h-2 rounded-full bg-secondary animate-pulse" id="stream-ping-dot"></span> STREAM: $CP3 VALIDATED';
        streamBadge.className =
          "flex items-center gap-space-xs px-space-sm py-1 bg-surface-container-high rounded text-secondary font-label-status text-label-status uppercase tracking-wider";
      } else if (isDemo) {
        streamBadge.innerHTML =
          '<span class="w-2 h-2 rounded-full bg-[#F2C078] animate-pulse" id="stream-ping-dot"></span> STREAM: DEMO SIMULATION (SYNTHETIC)';
        streamBadge.className =
          "flex items-center gap-space-xs px-space-sm py-1 bg-surface-container-high rounded text-[#F2C078] font-label-status text-label-status uppercase tracking-wider";
      } else {
        streamBadge.innerHTML =
          '<span class="w-2 h-2 rounded-full bg-error" id="stream-ping-dot"></span> STREAM: AWAITING ESP32-S3 HARDWARE';
        streamBadge.className =
          "flex items-center gap-space-xs px-space-sm py-1 bg-error-container/30 rounded text-error font-label-status text-label-status uppercase tracking-wider";
      }
    }
    if (watchdogStatus && !window.flatlineActive) {
      watchdogStatus.textContent = isConnected ? "1.5s WATCHDOG NOMINAL" : "AWAITING STREAM";
      watchdogStatus.className = isConnected ? "text-primary-fixed" : "text-error font-bold";
    }

    // 3. Live Vitals (strict hardware honesty: show "--" when disconnected)
    const hrVal = document.getElementById("vitals-hr");
    const hrBadge = document.getElementById("hr-status-badge");
    const gsrVal = document.getElementById("vitals-gsr");

    if (!window.flatlineActive) {
      if (hrVal) {
        if (isConnected && tel.hr_bpm !== null && tel.hr_bpm !== undefined) {
          hrVal.textContent = Math.round(Number(tel.hr_bpm));
          hrVal.classList.remove("text-error");
        } else {
          hrVal.textContent = "--";
        }
      }
      if (hrBadge) {
        if (isConnected && tel.hr_bpm != null) {
          hrBadge.textContent = isDemo ? "DEMO" : "NORM";
          hrBadge.className = isDemo
            ? "px-space-xs py-0.5 rounded bg-[#F2C078]/20 text-[#F2C078] text-label-status font-label-status uppercase"
            : "px-space-xs py-0.5 rounded bg-secondary-container/20 text-secondary text-label-status font-label-status uppercase";
        } else {
          hrBadge.textContent = "OFFLINE";
          hrBadge.className =
            "px-space-xs py-0.5 rounded bg-error-container/30 text-error text-label-status font-label-status uppercase";
        }
      }
      if (gsrVal) {
        gsrVal.textContent =
          isConnected && tel.gsr_uS !== null && tel.gsr_uS !== undefined
            ? Number(tel.gsr_uS).toFixed(1)
            : "--";
      }
    }

    // 4. Live Oscilloscope PPG Waveform
    const ppgPath = document.getElementById("ch1-ppg-path");
    const peaks = document.getElementById("systolic-peaks");
    if (ppgPath && !window.isFrozen && !window.flatlineActive) {
      if (isConnected && waves.ppg && waves.ppg.length >= 4) {
        ppgPath.setAttribute("d", buildSvgWavePath(waves.ppg, 1000, 120, 60));
        if (peaks) peaks.style.display = "none";
      } else if (!isConnected) {
        ppgPath.setAttribute("d", "M0,60 L1000,60");
        if (peaks) peaks.style.display = "none";
      }
    }

    const epochEl = document.getElementById("epoch-counter");
    if (epochEl) {
      epochEl.textContent = hw.sample_count > 0 ? `SAMPLES #${hw.sample_count}` : "SAMPLES #0";
    }

    // Sidebar provenance/rate — never show invented CRC or sample-rate numbers
    const provEl = document.getElementById("sidebar-provenance");
    const rateEl = document.getElementById("sidebar-rate");
    const syncBadge = document.getElementById("sidebar-sync-badge");
    if (provEl) {
      provEl.textContent = `PROVENANCE: ${hw.provenance || "DISCONNECTED"}`;
      provEl.className = isConnected ? "text-secondary" : "text-error";
    }
    if (rateEl) {
      rateEl.textContent = isConnected ? `SAMPLES: ${hw.sample_count || 0}` : "RATE: --";
    }
    if (syncBadge) {
      syncBadge.textContent = isDemo ? "DEMO" : (isConnected ? "LIVE" : "OFFLINE");
      syncBadge.className = isConnected ? "text-secondary" : "text-error";
    }

    // Update Cloud status pill if mounted
    const cloud = state.cloud;
    const pill = document.getElementById("cloud-sync-pill");
    const det = document.getElementById("cloud-sync-detail");
    if (cloud && pill) {
      if (cloud.connected) {
        pill.textContent = `CLOUD CONNECTED · ${cloud.username || ""}`;
        pill.className = "px-space-sm py-1 rounded bg-secondary-container/20 text-secondary font-label-status text-label-status uppercase";
      } else {
        pill.textContent = "OFFLINE / LOCAL ONLY";
        pill.className = "px-space-sm py-1 rounded bg-surface-container-high text-on-surface-variant font-label-status text-label-status uppercase";
      }
    }
    if (cloud && det) {
      det.textContent = cloud.connected
        ? `Last sync: ${cloud.last_sync || "just now"} · Mobile events pulled: ${cloud.mobile_events_count} · Local LAN Mobile URL: ${state.lan_url || ""}`
        : `Local LAN Mobile URL (offline same Wi-Fi): ${state.lan_url || ""}${cloud.error ? " · " + cloud.error : ""}`;
    }
  }

  // Real login gate: server-side session, HttpOnly cookie. Identity is never claimed by the client.
  async function mountPatientLoginGate() {
    let session = null;
    try {
      const res = await fetch("/api/auth/me").then((r) => r.json());
      if (res && res.authenticated) session = res.user;
    } catch (_) {}
    if (session) return session;

    const wantedRole = new URLSearchParams(window.location.search).get("role") === "doctor" ? "doctor" : "patient";
    const overlay = document.createElement("div");
    overlay.id = "patient-login-gate";
    overlay.style.cssText =
      "position:fixed;inset:0;z-index:99999;background:rgba(21,18,32,0.96);" +
      "display:flex;align-items:center;justify-content:center;padding:20px;";
    overlay.innerHTML = `
      <div style="width:100%;max-width:440px;background:#1C182B;border:1px solid rgba(184,161,245,0.35);border-radius:14px;padding:24px;color:#F2EDF8;font-family:'Space Grotesk',Inter,sans-serif;">
        <div style="font-size:10px;font-weight:800;letter-spacing:1.2px;color:#B8A1F5;margin-bottom:4px;">ENDO-TWIN NEXUS · SECURE ${wantedRole.toUpperCase()} WORKSTATION</div>
        <h2 style="font-size:20px;font-weight:800;margin:0 0 6px 0;">Sign In</h2>
        <p style="font-size:12px;color:#A49BB8;margin:0 0 16px 0;">Verified on this device. Passwords are kept only as salted scrypt hashes and the session cookie is HttpOnly — page scripts never see it.</p>
        <div style="display:flex;flex-direction:column;gap:10px;">
          <input id="pl-user" autocomplete="username" style="background:#151220;border:1px solid #30283F;border-radius:8px;padding:10px;color:#F2EDF8;font-size:12px;" placeholder="Username"/>
          <input id="pl-pass" type="password" autocomplete="current-password" style="background:#151220;border:1px solid #30283F;border-radius:8px;padding:10px;color:#F2EDF8;font-size:12px;" placeholder="Password"/>
          <input id="pl-invite" autocomplete="off" style="background:#151220;border:1px solid #30283F;border-radius:8px;padding:10px;color:#F2EDF8;font-size:12px;" placeholder="Invite code (needed to create extra accounts)"/>
          <div style="display:flex;gap:8px;margin-top:4px;">
            <button id="pl-signin" type="button" style="flex:1;background:#B8A1F5;color:#0D0B14;border:none;border-radius:8px;padding:10px;font-weight:800;font-size:12px;cursor:pointer;">Sign In</button>
            <button id="pl-register" type="button" style="flex:1;background:#1C182B;color:#B8A1F5;border:1px solid rgba(184,161,245,0.35);border-radius:8px;padding:10px;font-weight:800;font-size:12px;cursor:pointer;">Create Account</button>
          </div>
          <label style="display:flex;gap:8px;align-items:flex-start;font-size:11px;color:#A49BB8;line-height:1.4;">
            <input id="pl-consent" type="checkbox" style="margin-top:2px;"/>
            <span>I understand this is a research prototype, not a medical device. My data stays on this device and I can delete it any time.</span>
          </label>
          <div id="pl-status" style="font-size:11px;color:#F2C078;min-height:16px;"></div>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);
    document.getElementById("pl-user").focus();

    async function submit(mode) {
      const username = document.getElementById("pl-user").value.trim();
      const password = document.getElementById("pl-pass").value;
      const invite = document.getElementById("pl-invite").value.trim();
      const st = document.getElementById("pl-status");
      if (!username || !password) {
        st.textContent = "Username and password are required.";
        return;
      }
      const consent = document.getElementById("pl-consent").checked;
      if (mode === "register" && !consent) {
        st.textContent = "Please accept the research-prototype notice to create an account.";
        return;
      }
      st.textContent = mode === "register" ? "Creating encrypted account..." : "Verifying...";
      const res = await fetch(mode === "register" ? "/api/auth/register" : "/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password, invite, consent: true, role: wantedRole, display_name: username }),
      }).then((r) => r.json()).catch((e) => ({ ok: false, error: String(e) }));
      if (!res.ok) {
        st.textContent = res.error || "Sign in failed.";
        return;
      }
      if (res.user && res.user.role === "doctor" && window.location.pathname !== "/doctor") {
        window.location.href = "/doctor";
        return;
      }
      window.location.reload();
    }

    document.getElementById("pl-signin").onclick = () => submit("login");
    document.getElementById("pl-register").onclick = () => submit("register");
    document.getElementById("pl-pass").onkeydown = (e) => { if (e.key === "Enter") submit("login"); };
    return null;
  }

  function connectWS() {
    try {
      ws = new WebSocket(wsUrl);
      ws.onmessage = (evt) => {
        try {
          applyState(JSON.parse(evt.data));
        } catch (_) {}
      };
      ws.onclose = (evt) => {
        clearTimeout(reconnectTimer);
        if (evt && evt.code === 4401) return;  // not signed in: the gate owns the next attempt
        reconnectTimer = setTimeout(connectWS, 1500);
      };
      ws.onerror = () => {
        try { ws.close(); } catch (_) {}
      };
    } catch (_) {
      clearTimeout(reconnectTimer);
      reconnectTimer = setTimeout(connectWS, 2000);
    }
  }

  // Wire interactive controls to real Python FastAPI backend
  window.changeDiseaseBranch = async function (branch) {
    try {
      const res = await fetch("/api/branch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ branch }),
      });
      const data = await res.json();
      applyState(data);
      if (typeof window.showToast === "function") {
        window.showToast(`Switched Digital Twin to ${data.branch?.display_name || branch}`, "hub");
      }
    } catch (err) {
      if (typeof window.showToast === "function") window.showToast(`Branch error: ${err}`, "warning", true);
    }
  };

  window.exportPacketLog = function () {
    if (typeof window.showToast === "function") window.showToast("Exporting live $CP3 telemetry CSV...", "download");
    window.location.href = "/api/export/cp3";
  };

  window.triggerCalibration = async function (btn) {
    if (btn) btn.classList.add("animate-pulse");
    try {
      await fetch("/api/calibrate/start", { method: "POST" });
      if (typeof window.showToast === "function") window.showToast("Started 60s Gated Baseline Calibration...", "timer");
    } catch (_) {}
    setTimeout(() => { if (btn) btn.classList.remove("animate-pulse"); }, 2500);
  };

  window.downloadDossier = function () {
    if (typeof window.showToast === "function") window.showToast("Generating SHA-256 Clinical Dossier...", "lock");
    window.location.href = "/api/export/dossier";
  };

  window.exportFhirBundle = function () {
    if (typeof window.showToast === "function") window.showToast("Exporting HL7 FHIR R4 Bundle...", "description");
    window.location.href = "/api/export/fhir";
  };

  function mountCloudSyncPanel() {
    const settingsTab = document.getElementById("tab-settings");
    if (!settingsTab || document.getElementById("nexus-cloud-sync-card")) return;
    const card = document.createElement("div");
    card.id = "nexus-cloud-sync-card";
    card.className = "mt-space-lg bg-surface-container-lowest p-space-lg rounded-xl border border-primary/30 shadow-lg";
    card.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-space-md mb-space-md">
        <div>
          <div class="font-label-status text-label-status uppercase tracking-wider text-primary">CLOUD SYNC &amp; MOBILE BRIDGE</div>
          <h3 class="font-headline-sm text-headline-sm text-on-surface">Two-Way Mobile &amp; PC Cloud Sync</h3>
          <p class="font-body-sm text-body-sm text-on-surface-variant">Sign in with the same account as your Android Mobile App. Works 100% offline locally when disconnected.</p>
        </div>
        <div class="flex items-center gap-2">
          <span id="cloud-sync-pill" class="px-space-sm py-1 rounded bg-surface-container-high text-on-surface-variant font-label-status text-label-status uppercase">OFFLINE / LOCAL ONLY</span>
          <button id="btn-patient-signout" type="button" class="px-3 py-1 rounded bg-error-container/30 text-error text-xs font-bold">Switch Account</button>
        </div>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-4 gap-space-sm">
        <input id="cloud-server-url" type="text" value="https://endo-twin-nexus-v10.onrender.com" class="bg-surface-container-low border border-outline-variant/40 rounded-lg px-3 py-2 text-body-sm text-on-surface" />
        <input id="cloud-username" type="text" placeholder="Username" class="bg-surface-container-low border border-outline-variant/40 rounded-lg px-3 py-2 text-body-sm text-on-surface" />
        <input id="cloud-password" type="password" placeholder="Password" class="bg-surface-container-low border border-outline-variant/40 rounded-lg px-3 py-2 text-body-sm text-on-surface" />
        <div class="flex gap-2">
          <button id="btn-cloud-login" type="button" class="flex-1 px-3 py-2 rounded-lg bg-primary-container text-on-primary-container font-bold text-body-sm">Sign In</button>
          <button id="btn-cloud-sync-now" type="button" class="px-3 py-2 rounded-lg bg-surface-container-high text-primary border border-primary/30 font-bold text-body-sm">Sync</button>
        </div>
      </div>
      <div id="cloud-sync-detail" class="mt-2 font-label-mono text-label-mono text-on-surface-variant"></div>
    `;
    settingsTab.appendChild(card);

    const wipe = document.createElement("button");
    wipe.id = "btn-delete-account";
    wipe.type = "button";
    wipe.textContent = "Delete Account & Data";
    wipe.className = "px-3 py-1 rounded bg-error-container/30 text-error text-xs font-bold ml-2";
    document.getElementById("btn-patient-signout").parentElement.appendChild(wipe);
    wipe.onclick = async () => {
      const password = window.prompt("This deletes your account and all clinical records on this device. Type your password to confirm:");
      if (!password) return;
      const res = await fetch("/api/auth/delete_account", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      }).then((r) => r.json()).catch(() => ({ ok: false }));
      if (res.ok) {
        localStorage.clear();
        window.location.reload();
      } else if (typeof window.showToast === "function") {
        window.showToast(res.error || "Deletion failed", "error");
      }
    };

    document.getElementById("btn-patient-signout").onclick = async () => {
      await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
      localStorage.removeItem("endotwin_patient_name");
      localStorage.removeItem("endotwin_patient_id");
      window.location.reload();
    };
    document.getElementById("btn-cloud-login").onclick = async () => {
      const server_url = document.getElementById("cloud-server-url").value.trim();
      const username = document.getElementById("cloud-username").value.trim();
      const password = document.getElementById("cloud-password").value;
      if (!username || !password) return;
      const res = await fetch("/api/cloud/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ server_url, username, password }),
      }).then((r) => r.json());
      if (typeof window.showToast === "function") {
        window.showToast(res.ok ? `Cloud Sync connected as ${username}` : (res.error || "Login failed"), res.ok ? "cloud_done" : "cloud_off", !res.ok);
      }
      fetch("/api/state").then((r) => r.json()).then(applyState).catch(() => {});
    };
    document.getElementById("btn-cloud-sync-now").onclick = async () => {
      const res = await fetch("/api/cloud/sync", { method: "POST" }).then((r) => r.json());
      if (typeof window.showToast === "function") {
        window.showToast(res.ok ? `Synced (${res.pulled_events} mobile events)` : (res.error || "Sign in first"), res.ok ? "sync" : "cloud_off", !res.ok);
      }
      fetch("/api/state").then((r) => r.json()).then(applyState).catch(() => {});
    };
  }

  function mountWearableConnectPanel() {
    const tab = document.getElementById("tab-wearable-device");
    if (!tab || document.getElementById("nexus-ble-connect-card")) return;
    const card = document.createElement("div");
    card.id = "nexus-ble-connect-card";
    card.className = "bg-surface-container-lowest p-space-lg rounded-xl border border-secondary/40 shadow-lg";
    card.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-space-md mb-space-md">
        <div>
          <div class="font-label-status text-label-status uppercase tracking-wider text-secondary">ESP32-S3 WIRELESS &amp; SERIAL CONNECT</div>
          <h3 class="font-headline-sm text-headline-sm text-on-surface">Connect ESP32-S3 via Bluetooth LE (BLE GATT), USB Serial, or Wi-Fi</h3>
          <p class="font-body-sm text-body-sm text-on-surface-variant">Scan for ENDO-TWIN-BLE on your PC Bluetooth adapter or connect directly over USB/Wi-Fi.</p>
        </div>
        <button id="btn-hw-disconnect" type="button" class="px-3 py-1.5 rounded-lg bg-error-container/30 text-error font-label-status text-xs uppercase font-bold">Disconnect</button>
      </div>
      <div class="grid grid-cols-1 lg:grid-cols-3 gap-space-md">
        <div class="p-3 rounded-lg bg-surface-container-low border border-secondary/30 flex flex-col gap-2">
          <div class="text-xs font-bold text-secondary uppercase">1. Bluetooth LE (BLE GATT)</div>
          <div class="flex gap-2">
            <select id="hw-ble-select" class="flex-1 bg-surface-container border border-outline-variant/40 rounded-lg px-2 py-1.5 text-xs text-on-surface">
              <option value="ENDO-TWIN-BLE">ENDO-TWIN-BLE (Auto-Discover)</option>
            </select>
            <button id="btn-ble-scan" type="button" class="px-3 py-1.5 rounded-lg bg-surface-container-high text-primary border border-primary/30 text-xs font-bold">Scan BLE</button>
          </div>
          <button id="btn-ble-connect" type="button" class="w-full py-2 rounded-lg bg-secondary text-[#0D0B14] font-bold text-xs">Connect ESP32 via BLE</button>
          <div id="hw-ble-status" class="text-[11px] font-label-mono text-on-surface-variant">Ready to scan ENDO-TWIN-BLE.</div>
        </div>
        <div class="p-3 rounded-lg bg-surface-container-low border border-outline-variant/30 flex flex-col gap-2">
          <div class="text-xs font-bold text-primary uppercase">2. USB Serial ($CP3)</div>
          <input id="hw-serial-port" type="text" placeholder="Auto-detect (/dev/ttyACM0 or COMx)" class="bg-surface-container border border-outline-variant/40 rounded-lg px-2 py-1.5 text-xs text-on-surface" />
          <button id="btn-serial-connect" type="button" class="w-full py-2 rounded-lg bg-primary-container text-on-primary-container font-bold text-xs">Connect USB Serial</button>
        </div>
        <div class="p-3 rounded-lg bg-surface-container-low border border-outline-variant/30 flex flex-col gap-2">
          <div class="text-xs font-bold text-primary uppercase">3. Wi-Fi TCP ($CP3)</div>
          <div class="flex gap-2">
            <input id="hw-wifi-host" type="text" value="192.168.4.1" class="flex-1 bg-surface-container border border-outline-variant/40 rounded-lg px-2 py-1.5 text-xs text-on-surface" />
            <input id="hw-wifi-port" type="number" value="7777" class="w-20 bg-surface-container border border-outline-variant/40 rounded-lg px-2 py-1.5 text-xs text-on-surface" />
          </div>
          <button id="btn-wifi-connect" type="button" class="w-full py-2 rounded-lg bg-surface-container-high text-on-surface border border-outline-variant/40 font-bold text-xs">Connect Wi-Fi TCP</button>
        </div>
      </div>
    `;
    if (tab.children.length >= 1) {
      tab.insertBefore(card, tab.children[1]);
    } else {
      tab.appendChild(card);
    }

    const bleSel = document.getElementById("hw-ble-select");
    const bleStatus = document.getElementById("hw-ble-status");
    const scanBtn = document.getElementById("btn-ble-scan");

    scanBtn.onclick = async () => {
      scanBtn.disabled = true;
      scanBtn.textContent = "Scanning…";
      bleStatus.textContent = "Scanning nearby Bluetooth LE devices (4s)…";
      try {
        const res = await fetch("/api/wearable/ble/scan?timeout=4").then((r) => r.json());
        if (res.ok && Array.isArray(res.devices) && res.devices.length > 0) {
          bleSel.innerHTML = "";
          res.devices.forEach((d) => {
            const opt = document.createElement("option");
            opt.value = d.address;
            opt.textContent = d.label || `${d.name} (${d.address})`;
            bleSel.appendChild(opt);
          });
          bleStatus.textContent = `Found ${res.devices.length} BLE device(s). Select ENDO-TWIN-BLE and click Connect.`;
        } else {
          bleStatus.textContent = res.error || "No BLE devices found. Power on ESP32-S3 and ensure PC Bluetooth is ON.";
        }
      } catch (err) {
        bleStatus.textContent = `BLE scan error: ${err}`;
      } finally {
        scanBtn.disabled = false;
        scanBtn.textContent = "Scan BLE";
      }
    };

    document.getElementById("btn-ble-connect").onclick = async () => {
      const ble_device = bleSel.value || "ENDO-TWIN-BLE";
      bleStatus.textContent = `Connecting via BLE GATT to ${ble_device}…`;
      const st = await fetch("/api/wearable/connect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "ble", ble_device }),
      }).then((r) => r.json());
      applyState(st.state || st);
      if (typeof window.showToast === "function") {
        window.showToast(`Connecting ESP32-S3 via BLE (${ble_device})…`, "bluetooth");
      }
    };

    document.getElementById("btn-serial-connect").onclick = async () => {
      const port = (document.getElementById("hw-serial-port").value || "").trim();
      const st = await fetch("/api/wearable/connect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "serial", port }),
      }).then((r) => r.json());
      applyState(st.state || st);
      if (typeof window.showToast === "function") {
        window.showToast("Connecting ESP32-S3 via USB Serial…", "usb");
      }
    };

    document.getElementById("btn-wifi-connect").onclick = async () => {
      const host = (document.getElementById("hw-wifi-host").value || "192.168.4.1").trim();
      const tcp_port = Number(document.getElementById("hw-wifi-port").value || 7777);
      const st = await fetch("/api/wearable/connect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "wifi", host, tcp_port }),
      }).then((r) => r.json());
      applyState(st.state || st);
      if (typeof window.showToast === "function") {
        window.showToast(`Connecting ESP32-S3 Wi-Fi ${host}:${tcp_port}…`, "wifi");
      }
    };

    document.getElementById("btn-hw-disconnect").onclick = async () => {
      const st = await fetch("/api/wearable/connect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "disconnect" }),
      }).then((r) => r.json());
      applyState(st.state || st);
      bleStatus.textContent = "Disconnected.";
    };
  }

  // ---- Live AI Engines tab (real /api/ai/* data, no mock numbers) ----
  const AI_TAB_ID = "tab-ai-engines";
  let aiBusy = false;

  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function aiCard(title, subtitle, body, badge) {
    return `
      <div class="bg-surface-container-lowest p-space-lg rounded-xl border border-outline-variant/60 space-y-space-md">
        <div class="flex items-start justify-between gap-space-md">
          <div>
            <h3 class="font-headline-sm text-headline-sm text-on-surface">${title}</h3>
            <p class="font-body-sm text-body-sm text-on-surface-variant">${subtitle}</p>
          </div>
          ${badge ? `<span class="px-space-sm py-1 rounded bg-surface-container-high text-on-surface-variant font-label-status text-label-status uppercase whitespace-nowrap">${badge}</span>` : ""}
        </div>
        ${body}
      </div>`;
  }

  function aiFieldsForm(features) {
    const fields = (features.fields || []).map((f) => {
      const v = features.values ? features.values[f.key] : null;
      if (f.type === "bool") {
        return `<label class="flex items-center gap-2 p-2 rounded-lg bg-surface-container-low border border-surface-container text-xs text-on-surface">
          <input type="checkbox" data-ai-key="${esc(f.key)}" data-ai-type="bool" ${v ? "checked" : ""} class="accent-[#B8A1F5]"/>
          <span class="truncate">${esc(f.label)}</span></label>`;
      }
      return `<label class="flex flex-col gap-1 p-2 rounded-lg bg-surface-container-low border border-surface-container">
        <span class="text-[10px] uppercase tracking-wide text-on-surface-variant">${esc(f.label)} <span class="text-primary">${esc(f.unit || "")}</span></span>
        <input type="number" data-ai-key="${esc(f.key)}" data-ai-type="num" min="${f.min}" max="${f.max}" step="${f.step}"
          value="${v === null || v === undefined ? "" : esc(v)}"
          class="bg-surface-container border border-outline-variant/40 rounded-lg px-2 py-1 text-xs text-on-surface w-full"/>
      </label>`;
    }).join("");
    return `
      <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-2 max-h-80 overflow-y-auto pr-1">${fields}</div>
      <div class="flex flex-wrap items-center gap-3 pt-2">
        <button id="btn-ai-save" type="button" class="px-4 py-2 rounded-lg bg-primary-container text-on-primary-container font-bold text-xs">Save &amp; Re-assess</button>
        <button id="btn-ai-recalc" type="button" class="px-3 py-2 rounded-lg bg-surface-container-high text-primary border border-primary/30 font-bold text-xs">Re-run Engine</button>
        <span id="ai-save-status" class="font-label-mono text-[11px] text-on-surface-variant"></span>
      </div>`;
  }

  function aiAssessmentCard(a) {
    if (!a || !a.status) {
      return aiCard("Branch assessment", "Run the engine to compute a result.", `<p class="text-xs text-on-surface-variant">No assessment yet.</p>`, "IDLE");
    }
    if (a.status === "error") {
      return aiCard("Branch assessment", "The engine refused to compute.", `<p class="text-xs text-error">${esc(a.error)}</p>`, "ERROR");
    }
    const prob = a.probability_pct === null || a.probability_pct === undefined
      ? "--" : `${Number(a.probability_pct).toFixed(1)}%`;
    const metrics = (a.metrics || []).filter((m) => m.label !== "Screening probability").map((m) => `
      <div class="p-2 rounded-lg bg-surface-container-low border border-surface-container">
        <div class="text-[10px] uppercase tracking-wide text-on-surface-variant">${esc(m.label)}</div>
        <div class="text-sm font-bold text-on-surface">${esc(m.value)} <span class="text-[10px] text-on-surface-variant">${esc(m.unit || "")}</span></div>
      </div>`).join("");
    const missing = (a.missing_inputs || []).length;
    const verdict = a.conformal_verdict || "";
    const verdictTone = verdict.indexOf("ABSTAIN") >= 0 ? "text-[#F2C078]" : "text-secondary";
    return aiCard(
      "Live branch assessment",
      `${esc(a.engine_version || "")} · basis: ${esc(a.basis || "")} · ${a.inputs_entered}/${a.inputs_total} inputs entered`,
      `<div class="grid grid-cols-1 sm:grid-cols-3 gap-space-sm">
         <div class="p-3 rounded-lg bg-surface-container-low border border-primary/30">
           <div class="text-[10px] uppercase tracking-wide text-on-surface-variant">Screening probability</div>
           <div class="text-2xl font-bold text-primary">${prob}</div>
           <div class="text-[10px] text-on-surface-variant">${esc(a.basis || "")}</div>
         </div>
         <div class="p-3 rounded-lg bg-surface-container-low border border-outline-variant/40">
           <div class="text-[10px] uppercase tracking-wide text-on-surface-variant">Risk tier</div>
           <div class="text-sm font-bold text-on-surface">${esc(a.risk_tier || "--")}</div>
         </div>
         <div class="p-3 rounded-lg bg-surface-container-low border border-outline-variant/40">
           <div class="text-[10px] uppercase tracking-wide text-on-surface-variant">Conformal verdict</div>
           <div class="text-xs font-bold ${verdictTone}">${esc(verdict || "--")}</div>
         </div>
       </div>
       <div class="grid grid-cols-2 lg:grid-cols-4 gap-2">${metrics}</div>
       ${a.recommendation ? `<div class="p-3 rounded-lg bg-surface-container-low border border-surface-container text-xs text-on-surface">${esc(a.recommendation)}</div>` : ""}
       <div class="text-[10px] text-on-surface-variant font-label-mono">${missing} field(s) still empty — nothing is imputed. Computed in ${esc(a.computed_ms)} ms. ${esc(a.disclaimer || "")}</div>`,
      a.status === "ok" ? "LIVE" : String(a.status).toUpperCase()
    );
  }

  function aiResearchCards(r) {
    if (!r) return "";
    const ode = r.ode || {};
    const spark = ode.lh && ode.lh.length > 3
      ? `<svg viewBox="0 0 600 90" preserveAspectRatio="none" class="w-full h-20"><path d="${buildSvgWavePath(ode.lh, 600, 90, 45)}" fill="none" stroke="#B8A1F5" stroke-width="2"/></svg>`
      : `<p class="text-xs text-on-surface-variant">No trajectory (${esc(ode.status || "unavailable")}).</p>`;
    const odeCard = aiCard("Mechanistic HPO-axis ODE", "7-state continuous RK4 model driven by your entered parameters.", `${spark}
      <div class="flex flex-wrap gap-3 text-[11px] font-label-mono text-on-surface-variant">
        <span>LH: ${esc(ode.lh && ode.lh.length ? ode.lh[ode.lh.length - 1] : "--")} mIU/mL</span>
        <span>FSH: ${esc(ode.fsh && ode.fsh.length ? ode.fsh[ode.fsh.length - 1] : "--")} mIU/mL</span>
        <span>E2: ${esc(ode.estradiol && ode.estradiol.length ? ode.estradiol[ode.estradiol.length - 1] : "--")} pg/mL</span>
        <span>${esc(ode.days ? ode.days.length : 0)} points</span>
      </div><p class="text-[10px] text-on-surface-variant">${esc(ode.note || "")}</p>`, esc(ode.status || "unavailable"));

    const voi = r.voi || {};
    const rows = (voi.headline || []).map((h) => `
      <div class="flex justify-between gap-3 text-xs"><span class="text-on-surface-variant">${esc(h.label)}</span><span class="text-on-surface font-bold">${esc(h.value)}</span></div>`).join("");
    const voiCard = aiCard("Cost-aware triage (C-VoI)", "Leakage-free 5×5 CV artifact from the saved benchmark.", rows || `<p class="text-xs text-on-surface-variant">Artifact unavailable.</p>`, esc(voi.status || "unavailable"));

    const heal = r.healing || {};
    const healTone = heal.direction === "improving" ? "text-secondary" : (heal.direction === "worsening" ? "text-error" : "text-on-surface");
    const healCard = aiCard("Symptom-log healing trend", "Linear trend over your own logged pain scores.", `
      <div class="text-sm font-bold ${healTone}">${esc(heal.status === "ok" ? heal.direction : "need more logs")}</div>
      <div class="text-[11px] font-label-mono text-on-surface-variant">logs: ${esc(heal.logs || 0)} · slope: ${esc(heal.pain_slope_per_log === undefined ? "--" : heal.pain_slope_per_log)} / log</div>
      <p class="text-[10px] text-on-surface-variant">${esc(heal.note || "")}</p>`, esc(heal.status || ""));

    const wel = r.welford || {};
    const welRows = Object.keys(wel).map((k) => `
      <div class="flex justify-between gap-3 text-xs"><span class="text-on-surface-variant">${esc(k)}</span><span class="text-on-surface font-bold">${esc(wel[k].mean)} ± ${esc(wel[k].std)}</span></div>`).join("");
    const welCard = aiCard("Personal baseline (Welford)", "Online mean ± SD of your own live telemetry.", welRows
      ? `<div class="space-y-1">${welRows}</div>`
      : `<p class="text-xs text-on-surface-variant">No baseline yet — stream real data to build it.</p>`, `${Object.keys(wel).length} metrics`);

    return `<div class="grid grid-cols-1 lg:grid-cols-2 gap-space-lg">${odeCard}${voiCard}${healCard}${welCard}</div>`;
  }

  function renderAiHealthRisk(assessment) {
    const tab = document.getElementById("tab-ai-health-risk");
    if (!tab || !assessment || !assessment.metrics) return;
    const grid = tab.querySelector("div.grid");
    if (!grid) return;
    const rows = assessment.metrics.filter((m) => m.label !== "Screening probability").map((m) => `
      <div class="flex justify-between gap-3 text-xs p-2 rounded-lg bg-surface-container-low border border-surface-container">
        <span class="text-on-surface-variant">${esc(m.label)}</span>
        <span class="text-on-surface font-bold">${esc(m.value)} <span class="text-[10px] text-on-surface-variant">${esc(m.unit || "")}</span></span>
      </div>`).join("");
    grid.innerHTML = `
      <div class="bg-surface-container-lowest p-space-lg rounded-xl border border-outline-variant/60 space-y-space-md">
        <h3 class="font-headline-sm text-headline-sm text-on-surface">Live Engine Output (${esc(assessment.branch || "")})</h3>
        <div class="p-space-sm rounded-lg bg-surface-container-low border border-primary/30">
          <div class="text-[10px] uppercase tracking-wide text-on-surface-variant">Screening probability</div>
          <div class="text-2xl font-bold text-primary">${assessment.probability_pct === null || assessment.probability_pct === undefined ? "--" : Number(assessment.probability_pct).toFixed(1) + "%"}</div>
          <div class="text-[11px] text-on-surface-variant">${esc(assessment.risk_tier || "")} · ${esc(assessment.conformal_verdict || "")}</div>
        </div>
        <div class="space-y-1 font-label-mono text-xs">${rows || '<p class="text-on-surface-variant">No metrics yet.</p>'}</div>
      </div>
      <div class="bg-surface-container-lowest p-space-lg rounded-xl border border-outline-variant/60 space-y-space-md">
        <h3 class="font-headline-sm text-headline-sm text-on-surface">What the engine actually used</h3>
        <div class="text-xs text-on-surface-variant">Basis: <strong class="text-on-surface">${esc(assessment.basis || "")}</strong> · ${assessment.inputs_entered}/${assessment.inputs_total} inputs entered · ${esc(assessment.computed_ms)} ms</div>
        <div class="text-xs text-on-surface-variant">Still empty (never imputed): ${(assessment.missing_inputs || []).length ? (assessment.missing_inputs || []).map(esc).join(", ") : "none"}</div>
        ${assessment.recommendation ? `<div class="p-space-sm rounded bg-surface-container-low text-xs text-on-surface">${esc(assessment.recommendation)}</div>` : ""}
        <div class="text-[10px] text-on-surface-variant font-label-mono">${esc(assessment.disclaimer || "")}</div>
      </div>`;
    const badge = tab.querySelector(".bg-secondary-container\\/20");
    if (badge) badge.textContent = "LIVE ENGINE DATA";
  }

  async function refreshAiEngines() {
    const root = document.getElementById("ai-engines-root");
    if (!root || aiBusy) return;
    aiBusy = true;
    const badge = document.getElementById("ai-engines-status");
    if (badge) badge.textContent = "COMPUTING…";
    try {
      const [features, assessment, research] = await Promise.all([
        fetch("/api/ai/features").then((r) => r.json()),
        fetch("/api/ai/assessment").then((r) => r.json()),
        fetch("/api/ai/research").then((r) => r.json()),
      ]);
      root.innerHTML =
        aiCard("Clinical inputs", "Only fields the engine actually reads. Empty stays empty — never imputed.", aiFieldsForm(features), features.branch || "") +
        aiAssessmentCard(assessment) +
        aiResearchCards(research);
      if (badge) badge.textContent = (assessment && assessment.status === "ok") ? "LIVE" : "IDLE";
      renderAiHealthRisk(assessment);
      const saveBtn = document.getElementById("btn-ai-save");
      const recalcBtn = document.getElementById("btn-ai-recalc");
      if (saveBtn) saveBtn.onclick = saveAiFields;
      if (recalcBtn) recalcBtn.onclick = refreshAiEngines;
    } catch (err) {
      if (badge) badge.textContent = "ERROR";
      root.innerHTML = aiCard("AI engines", "Backend unreachable.", `<p class="text-xs text-error">${esc(err)}</p>`, "ERROR");
    } finally {
      aiBusy = false;
    }
  }

  async function saveAiFields() {
    const root = document.getElementById("ai-engines-root");
    const status = document.getElementById("ai-save-status");
    if (!root) return;
    const fields = {};
    root.querySelectorAll("[data-ai-key]").forEach((el) => {
      const key = el.getAttribute("data-ai-key");
      if (el.getAttribute("data-ai-type") === "bool") fields[key] = el.checked;
      else fields[key] = el.value === "" ? null : el.value;
    });
    if (status) status.textContent = "Saving…";
    try {
      const res = await fetch("/api/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fields, recalculate: true }),
      }).then((r) => r.json());
      if (typeof window.showToast === "function") {
        window.showToast(res.ok ? `Saved ${res.saved.length} · cleared ${(res.cleared || []).length} field(s), engine re-ran` : (res.error || "Save failed"), res.ok ? "save" : "warning", !res.ok);
      }
      await refreshAiEngines();
    } catch (err) {
      if (status) status.textContent = `Save error: ${err}`;
    }
  }

  function mountAiEnginesPanel() {
    const tab = document.getElementById(AI_TAB_ID);
    if (!tab || !document.getElementById("ai-engines-root")) return;
    if (typeof window.switchTab === "function" && !window.__aiTabWrapped) {
      const original = window.switchTab;
      window.__aiTabWrapped = true;
      window.switchTab = function (name) {
        const out = original.apply(this, arguments);
        if (name === "ai-engines" || name === "ai-health-risk") refreshAiEngines();
        return out;
      };
    }
    // Deep link support: /?tab=ai-engines opens that panel (used by launcher shortcuts/tests)
    const wanted = new URLSearchParams(window.location.search).get("tab")
      || (window.location.hash || "").replace("#", "");
    if (wanted && document.getElementById("tab-" + wanted) && typeof window.switchTab === "function") {
      window.switchTab(wanted);
      return;
    }
    refreshAiEngines();
  }

  mountWearableConnectPanel();
  mountCloudSyncPanel();
  mountAiEnginesPanel();
  mountPatientLoginGate().then((session) => {
    const name = (session && session.display_name) || "Patient";
    const pid = (session && session.patient_id) || "LOCAL";
    localStorage.setItem("endotwin_patient_name", name);
    localStorage.setItem("endotwin_patient_id", pid);
    scrubMockupPlaceholders(name, pid);
    fetch("/api/state").then((r) => (r.ok ? r.json() : null)).then((s) => s && applyState(s)).catch(() => {});
    if (session) connectWS();
  });
})();
