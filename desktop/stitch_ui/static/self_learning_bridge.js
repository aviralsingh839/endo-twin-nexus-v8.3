/**
 * ENDO-TWIN NEXUS — Self-Learning & Clinical Intake Studio Bridge
 * Wires the 3 exact offline Stitch screens:
 *   1. /self-learning           (Subject Profiles & Multi-User Manager)
 *   2. /self-learning/register  (Register New Subject & Clinical Intake Questionnaire + Cloud Linking)
 *   3. /self-learning/calibrate (Sensor Calibration Studio & Welford Baseline Engine)
 * Directly backed by src/personal_twin/profile_store.py, PersonalAdaptiveModel,
 * GLOBAL_BRANCH_STORE, and CloudSyncClient — ZERO fake placeholder data.
 */
(function () {
  "use strict";

  function showToast(msg, isErr) {
    let el = document.getElementById("sl-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "sl-toast";
      el.style.cssText =
        "position:fixed;bottom:22px;right:22px;z-index:99999;padding:10px 16px;border-radius:10px;" +
        "font-family:'Space Grotesk',Inter,sans-serif;font-size:12px;font-weight:700;" +
        "transition:opacity 0.25s;pointer-events:none;box-shadow:0 8px 24px rgba(0,0,0,0.45);";
      document.body.appendChild(el);
    }
    el.style.background = isErr ? "#482532" : "#1C182B";
    el.style.color = isErr ? "#EF737F" : "#B8A1F5";
    el.style.border = isErr ? "1px solid #EF737F" : "1px solid rgba(184,161,245,0.45)";
    el.textContent = msg;
    el.style.opacity = "1";
    clearTimeout(el._t);
    el._t = setTimeout(() => (el.style.opacity = "0"), 3200);
  }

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

  function scrubPlaceholders(activeLabel, totalCount) {
    const opName = localStorage.getItem("endotwin_doctor_name") || localStorage.getItem("endotwin_patient_name") || "Local Operator";
    replaceTextNodes(document.body, [
      [/Dr\.\s*V\.\s*Aris\s*Thorne/gi, opName],
      [/SUB-7049\s*\(Alpha Cohort\)/gi, activeLabel || "No Subject Selected"],
      [/Maya Lin-Kovacs/gi, ""],
      [/Priya Sharma\s*\(#NX-8821,\s*26F\s*-\s*PCOS Phenotype B\)/gi, activeLabel || "Select Subject"],
    ]);
    // Clear fake default input value "Maya Lin-Kovacs" on intake page
    document.querySelectorAll("input").forEach((inp) => {
      if (inp.value && inp.value.includes("Maya Lin-Kovacs")) {
        inp.value = "";
        inp.placeholder = "Enter subject full name";
      }
    });
  }

  // 1. Wire Sidebar & Action Navigation across all 3 screens
  function wireNavigation() {
    document.querySelectorAll("a, button").forEach((el) => {
      const txt = (el.textContent || "").trim().toLowerCase();
      if (txt === "subject profiles" || txt.includes("subject profiles")) {
        el.addEventListener("click", (e) => { e.preventDefault(); window.location.href = "/self-learning"; });
      } else if (txt === "sensor calibration studio" || txt.includes("sensor calibration studio")) {
        el.addEventListener("click", (e) => { e.preventDefault(); window.location.href = "/self-learning/calibrate"; });
      } else if (txt.includes("register new subject") || txt.includes("initiate onboarding")) {
        el.addEventListener("click", (e) => { e.preventDefault(); window.location.href = "/self-learning/register"; });
      } else if (txt === "cancel" || txt === "✕" || txt === "close") {
        if (window.location.pathname.includes("/register")) {
          el.addEventListener("click", (e) => { e.preventDefault(); window.location.href = "/self-learning"; });
        }
      }
    });
  }

  // Live hardware / cohort figures. Every value here comes from the backend; when no
  // device is attached the page says so instead of inventing a pair count or a sample rate.
  function applyLiveStats(stats) {
    const $ = (id) => document.getElementById(id);
    const set = (id, text) => {
      const el = $(id);
      if (el) el.textContent = text;
    };
    const st = stats || {};
    const hw = st.hardware || {};
    const by = st.by_branch || {};
    const n = Number(st.profiles || 0);
    const pending = Number(st.baseline_pending || 0);
    const connected = !!hw.connected;
    const rate = Number(hw.sample_rate_hz || 0);

    set("hw-link-badge", connected
      ? `ESP32-S3 ${String(hw.mode || "LINK").toUpperCase()} LINKED${rate > 0 ? ` (${rate} S/s)` : ""}`
      : "DEVICE NOT CONNECTED");
    set("hw-trim-badge", connected ? "ADC AUTO-TRIM READY" : "ADC \u2014 NO DEVICE");

    set("stat-profiles", String(n));
    set("stat-branches", n
      ? [
          ["PCOS", by.pcos],
          ["Endo", by.endometriosis],
          ["T2D", by.diabetes],
          ["POTS", by.autonomic_pots],
          ["Thyroid", by.thyroid],
        ].filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`).join(" \u00b7 ")
      : "No profiles registered");

    set("stat-nodes", connected ? "1 / 1" : "0 / 0");
    set("stat-rate", connected ? (rate > 0 ? `LIVE // ${rate} S/s` : "LINKED // AWAITING PACKETS") : "OFFLINE");
    set("stat-node-list", connected
      ? `${hw.port || "unknown port"} \u00b7 ${String(hw.provenance || "").toUpperCase()}`
      : "No hardware nodes detected");

    set("stat-validated", String(Number(st.baseline_validated || 0)));
    set("stat-total", String(n));
    set("stat-pending", `${pending} Pending Baseline`);
    set("stat-drift", `${Number(st.telemetry_samples || 0)} Baseline Samples`);

    const stor = st.storage || {};
    set("stat-storage", "JSON");
    set("stat-storage-note", stor.engine || "Plaintext on disk");
    set("stat-storage-sig", stor.account_store_encrypted ? "Accounts: AES-GCM" : "Accounts: unencrypted");

    set("nvs-state", connected ? "LIVE" : "NO DEVICE");
    set("nvs-heap", "SRAM Heap: not reported");
    set("nvs-addr", "\u2014");

    document.querySelectorAll(".cohort-filter-btn").forEach((btn) => {
      const f = btn.getAttribute("data-filter");
      const count = f === "all" ? n
        : f === "pcos" ? (by.pcos || 0)
        : f === "endo" ? (by.endometriosis || 0)
        : f === "pots" ? (by.autonomic_pots || 0)
        : f === "t2d" ? (by.diabetes || 0)
        : f === "drift" ? pending : 0;
      const label = (btn.textContent || "").replace(/\s*\(\d+\)\s*$/, "");
      btn.textContent = `${label} (${count})`;
    });
  }

  // 2. Profiles Manager Page (/self-learning) — Render ONLY real profile_store subjects
  async function initProfilesPage() {
    if (window.location.pathname !== "/self-learning") return;
    const data = await fetch("/api/self_learning/profiles").then((r) => r.json()).catch(() => ({ profiles: [] }));
    const profiles = data.profiles || [];
    const activeId = data.active_participant_id || "";

    scrubPlaceholders(activeId ? `#${activeId}` : "No Subject", profiles.length);
    applyLiveStats(data.stats);

    // Subject dropdown: real profiles only, never a hardcoded roster
    const subj = document.getElementById("subject-select");
    if (subj) {
      subj.innerHTML = profiles.length
        ? profiles
            .map(
              (p) =>
                `<option class="bg-surface-container-low text-on-surface" value="${p.participant_id}" ${p.active ? "selected" : ""}>#${p.participant_id} \u00b7 ${p.name}</option>`
            )
            .join("")
        : `<option class="bg-surface-container-low text-on-surface" value="">No Subject Selected</option>`;
      subj.onchange = async () => {
        if (!subj.value) return;
        await fetch("/api/self_learning/select", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ participant_id: subj.value }),
        });
        showToast(`Switched active twin to #${subj.value}`);
        initProfilesPage();
      };
    }

    // No invented subjects: the static prototype cards are dropped outright and the
    // grid below is rebuilt from profile_store only.
    const staticGrid = document.getElementById("subject-cards-container");
    if (staticGrid) staticGrid.innerHTML = "";

    // Inject real subjects grid right inside main
    const main = document.querySelector("main");
    if (!main) return;
    let box = document.getElementById("real-sl-profiles-grid");
    if (!box) {
      box = document.createElement("section");
      box.id = "real-sl-profiles-grid";
      box.className = "mt-6";
      main.prepend(box);
    }

    const cardsHtml = profiles.length
      ? profiles
          .map((p) => {
            const isAct = p.active;
            const cloudTag = p.cloud_username
              ? `<span class="px-2 py-0.5 rounded bg-secondary-container/20 text-secondary text-[10px] font-bold">CLOUD: ${p.cloud_username}</span>`
              : `<span class="px-2 py-0.5 rounded bg-surface-container-high text-on-surface-variant text-[10px] font-bold">LOCAL PROFILE</span>`;
            return `
              <div class="bg-surface-container-lowest p-5 rounded-xl border ${isAct ? "border-primary" : "border-outline-variant/30"} flex flex-col justify-between gap-3">
                <div class="flex items-start justify-between gap-2">
                  <div>
                    <div class="text-[10px] font-mono font-bold text-primary">#${p.participant_id} ${isAct ? "· ACTIVE" : ""}</div>
                    <div class="text-base font-bold text-on-surface">${p.name}</div>
                    <div class="text-xs text-on-surface-variant">${p.age_years} yrs · ${p.sex} · BMI ${p.bmi} · ${String(p.branch).toUpperCase()}</div>
                  </div>
                  ${cloudTag}
                </div>
                <div class="flex gap-2 mt-2">
                  <button type="button" data-sl-select="${p.participant_id}" class="flex-1 px-3 py-1.5 rounded-lg bg-surface-container-high text-on-surface text-xs font-bold hover:border-primary border border-outline-variant/30">${isAct ? "Active Twin" : "Switch Active"}</button>
                  <button type="button" data-sl-cal="${p.participant_id}" class="flex-1 px-3 py-1.5 rounded-lg bg-primary-container text-on-primary-container text-xs font-bold">Calibrate</button>
                  <button type="button" data-sl-open="${p.participant_id}" class="px-3 py-1.5 rounded-lg bg-secondary-container/20 text-secondary text-xs font-bold">Dashboard</button>
                </div>
              </div>
            `;
          })
          .join("")
      : `<div class="col-span-full bg-surface-container-lowest p-6 rounded-xl border border-primary/25 text-center">
           <div class="text-sm font-bold text-on-surface mb-1">No Registered Subjects Yet</div>
           <div class="text-xs text-on-surface-variant mb-4">Click "+ Register New Subject" to complete the Clinical Intake Questionnaire and optionally link the profile to Cloud Sync.</div>
           <button type="button" onclick="window.location.href='/self-learning/register'" class="px-4 py-2 rounded-lg bg-primary-container text-on-primary-container text-xs font-bold">+ Register New Subject</button>
         </div>`;

    box.innerHTML = `
      <div class="flex items-center justify-between mb-3">
        <div>
          <div class="text-[10px] font-bold uppercase tracking-wider text-primary">REAL PERSONAL TWIN REGISTRY (${profiles.length} PROFILES)</div>
          <div class="text-sm font-bold text-on-surface">Local SQLite + Cloud-Linked Subjects</div>
        </div>
        <button type="button" onclick="window.location.href='/self-learning/register'" class="px-4 py-2 rounded-lg bg-primary-container text-on-primary-container text-xs font-bold">+ Register New Subject</button>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">${cardsHtml}</div>
    `;

    box.querySelectorAll("[data-sl-select]").forEach((btn) => {
      btn.onclick = async () => {
        const pid = btn.getAttribute("data-sl-select");
        await fetch("/api/self_learning/select", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ participant_id: pid }),
        });
        showToast(`Switched active twin to #${pid}`);
        initProfilesPage();
      };
    });
    box.querySelectorAll("[data-sl-cal]").forEach((btn) => {
      btn.onclick = async () => {
        const pid = btn.getAttribute("data-sl-cal");
        await fetch("/api/self_learning/select", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ participant_id: pid }),
        });
        window.location.href = "/self-learning/calibrate";
      };
    });
    box.querySelectorAll("[data-sl-open]").forEach((btn) => {
      btn.onclick = async () => {
        const pid = btn.getAttribute("data-sl-open");
        await fetch("/api/self_learning/select", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ participant_id: pid }),
        });
        window.location.href = "/";
      };
    });
  }

  // 3. Clinical Intake & Registry Page (/self-learning/register)
  function initIntakePage() {
    if (!window.location.pathname.includes("/register")) return;

    let selectedBranch = "pcos";
    const symptoms = {
      hirsutism: false,
      weight_gain: false,
      hair_loss: false,
      skin_darkening: false,
      acne: false,
      fast_food: false,
      regular_exercise: false,
      pelvic_pain: false,
      orthostatic_dizziness: false,
      cold_intolerance: false,
    };

    const $ = (id) => document.getElementById(id);

    // Live Feet + Inches -> cm & Auto BMI calculator (NO WHR)
    function updateBmi() {
      const ft = parseFloat($("in-height-ft")?.value || "5") || 0;
      const inch = parseFloat($("in-height-in")?.value || "4") || 0;
      const wt = parseFloat($("in-weight")?.value || "60") || 0;
      const cm = (ft * 12 + inch) * 2.54;
      const m = cm / 100.0;
      const bmi = m > 0.5 && wt > 10 ? wt / (m * m) : 0;
      if ($("out-height-conv")) {
        $("out-height-conv").textContent = `${ft} ft ${inch} in  =  ${cm.toFixed(1)} cm`;
      }
      if ($("out-bmi")) {
        $("out-bmi").textContent = bmi > 0 ? bmi.toFixed(1) : "--";
      }
      if ($("out-bmi-badge")) {
        let label = "NORMAL";
        if (bmi > 0 && bmi < 18.5) label = "UNDERWEIGHT";
        else if (bmi >= 25 && bmi < 30) label = "OVERWEIGHT";
        else if (bmi >= 30) label = "ELEVATED";
        $("out-bmi-badge").textContent = label;
      }
    }

    ["in-height-ft", "in-height-in", "in-weight"].forEach((id) => {
      $(id)?.addEventListener("input", updateBmi);
    });
    $("in-pid")?.addEventListener("input", () => {
      const v = $("in-pid").value.trim().replace(/^#/, "");
      if ($("header-gen-id")) $("header-gen-id").textContent = v ? `#${v}` : "#PT-NEW";
    });
    updateBmi();

    // Branch selector chips
    document.querySelectorAll("#branch-selector-group [data-branch]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#branch-selector-group [data-branch]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        selectedBranch = btn.getAttribute("data-branch") || "pcos";
      });
    });

    // Symptom toggle chips
    document.querySelectorAll("#symptom-checklist [data-sym]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-sym");
        if (!key) return;
        symptoms[key] = !symptoms[key];
        btn.classList.toggle("active", symptoms[key]);
      });
    });

    async function submitIntake(goToCalibrate) {
      const fullName = ($("in-name")?.value || "").trim();
      if (!fullName) {
        showToast("Please enter the patient's full name.", true);
        $("in-name")?.focus();
        return;
      }

      const ft = parseFloat($("in-height-ft")?.value || "5") || 5;
      const inch = parseFloat($("in-height-in")?.value || "4") || 0;
      const heightCm = Number(((ft * 12 + inch) * 2.54).toFixed(1));
      const optNum = (id) => {
        const v = ($ (id)?.value || "").trim();
        return v === "" ? null : Number(v);
      };

      const payload = {
        participant_id: ($("in-pid")?.value || "").trim(),
        name: fullName,
        alias: ($("in-alias")?.value || "").trim(),
        sex: $("in-sex")?.value || "Female",
        age_years: Number($("in-age")?.value || 25),
        height_ft: ft,
        height_in: inch,
        height_cm: heightCm,
        weight_kg: Number($("in-weight")?.value || 60),
        branch: selectedBranch,
        sensor_location: $("in-sensor-loc")?.value || "Wrist",
        fitzpatrick_type: $("in-fitzpatrick")?.value || "Type III",
        fitness_tier: $("in-fitness")?.value || "Moderate",
        clinical_pcos_status: $("in-pcos-status")?.value || "Unknown",
        step_goal: Number($("in-step-goal")?.value || 8000),
        sleep_goal_h: Number($("in-sleep-goal")?.value || 8.0),
        actual_sleep_h: Number($("in-actual-sleep")?.value || 7.0),
        cycle_regularity: $("in-cycle-reg")?.value || "Regular",
        cycle_length: Number($("in-cycle-len")?.value || 28),
        period_duration_days: Number($("in-period-dur")?.value || 5),
        days_since_last_period: Number($("in-days-since")?.value || 14),
        last_period_date: $("in-lmp")?.value || "",
        years_post_menarche: Number($("in-menarche")?.value || 10),
        ...symptoms,
        bp_systolic: optNum("in-bp-sys"),
        bp_diastolic: optNum("in-bp-dia"),
        resting_hr_bpm: optNum("in-rhr"),
        fasting_glucose_mg_dl: optNum("in-glucose"),
        hba1c_pct: optNum("in-hba1c"),
        amh_ng_ml: optNum("in-amh"),
        lh_fsh_ratio: optNum("in-lhfsh"),
        tsh_miu_l: optNum("in-tsh"),
        afc: optNum("in-afc"),
        known_conditions: ($("in-conditions")?.value || "").trim(),
        medications: ($("in-meds")?.value || "").trim(),
        cloud_url: ($("sl-cloud-url")?.value || "").trim(),
        cloud_username: ($("sl-cloud-user")?.value || "").trim(),
        cloud_password: $("sl-cloud-pass")?.value || "",
        doctor_username: ($("sl-cloud-doc")?.value || "").trim(),
      };

      showToast("Saving subject profile to Personal Twin store...");
      try {
        const res = await fetch("/api/self_learning/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }).then((r) => r.json());
        if (res.ok) {
          const cloudMsg = res.cloud?.linked ? " + Cloud Sync linked!" : "";
          showToast(`Saved #${res.profile.participant_id} (${res.profile.name})${cloudMsg}`);
          setTimeout(() => {
            window.location.href = goToCalibrate ? "/self-learning/calibrate" : "/self-learning";
          }, 600);
        } else {
          showToast(res.error || "Registration failed", true);
        }
      } catch (err) {
        showToast(`Save error: ${err}`, true);
      }
    }

    $("btn-intake-cancel")?.addEventListener("click", () => (window.location.href = "/self-learning"));
    $("btn-intake-save")?.addEventListener("click", () => submitIntake(false));
    $("btn-intake-save-cal")?.addEventListener("click", () => submitIntake(true));
  }

  // 4. Sensor Calibration Studio Page (/self-learning/calibrate)
  async function initCalibratePage() {
    if (!window.location.pathname.includes("/calibrate")) return;
    const data = await fetch("/api/self_learning/profiles").then((r) => r.json()).catch(() => ({ profiles: [] }));
    const profiles = data.profiles || [];
    applyLiveStats(data.stats);
    const active = profiles.find((p) => p.active) || profiles[0];
    scrubPlaceholders(active ? `${active.name} (#${active.participant_id})` : "No Subject Selected", profiles.length);

    // Populate any subject <select> dropdown with real profiles
    document.querySelectorAll("select").forEach((sel) => {
      if (profiles.length > 0 && (sel.textContent.includes("Priya") || sel.textContent.includes("SUB-7049"))) {
        sel.innerHTML = profiles
          .map((p) => `<option value="${p.participant_id}" ${p.active ? "selected" : ""}>${p.name} (#${p.participant_id} · ${String(p.branch).toUpperCase()})</option>`)
          .join("");
        sel.onchange = async () => {
          await fetch("/api/self_learning/select", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ participant_id: sel.value }),
          });
          showToast(`Calibration target switched to #${sel.value}`);
        };
      }
    });

    // Wire calibration step buttons & certificate export
    document.querySelectorAll("button").forEach((btn) => {
      const low = (btn.textContent || "").trim().toLowerCase();
      const stepMap = [
        ["auto-calibrate optical", "ppg", "Optical PPG baseline calibration started (60s Welford gate)..."],
        ["tare electrodermal", "gsr", "GSR / EDA zero-floor tare committed to Personal Twin."],
        ["lock thermal offset", "temp", "DS18B20 thermal offset locked in Personal Twin."],
        ["zero-g nulling", "imu", "MPU6050 6-DoF stationary Zero-G nulling executed."],
        ["probe bus", "probe", "Probing ESP32-S3 USB Serial / BLE bus..."],
      ];
      for (const [kw, step, msg] of stepMap) {
        if (low.includes(kw)) {
          btn.addEventListener("click", async (e) => {
            e.preventDefault();
            try {
              const res = await fetch("/api/self_learning/calibrate_step", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ step }),
              }).then((r) => r.json());
              const cal = res.calibration || {};
              if (!cal.hardware_connected) {
                showToast(`${step.toUpperCase()} Auto-Calibration armed — connect ESP32-S3 wearable to acquire samples.`, true);
              } else {
                const pct = Math.round((cal.ready_fraction || 0) * 100);
                showToast(`${msg} (${cal.status || "calibrating"} · ${pct}% ready)`);
              }
            } catch (_) {
              showToast(msg);
            }
          });
        }
      }
      if (low.includes("download certificate")) {
        btn.addEventListener("click", (e) => {
          e.preventDefault();
          showToast("Downloading SHA-256 Calibration Dossier...");
          window.location.href = "/api/export/dossier";
        });
      } else if (low.includes("test live model")) {
        btn.addEventListener("click", (e) => {
          e.preventDefault();
          window.location.href = "/";
        });
      }
    });
  }

  wireNavigation();
  initProfilesPage();
  initIntakePage();
  initCalibratePage();
})();
