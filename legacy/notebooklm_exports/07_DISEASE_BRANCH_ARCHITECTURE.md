# ENDO-TWIN NEXUS — Clinical Disease Branch Architecture & Multi-Disease Twin Systems (V9.5)

## 1. Executive Architecture Summary

ENDO-TWIN NEXUS V9.5 introduces a groundbreaking clinical paradigm: **Strictly Isolated Multi-Disease Digital Twins**. Rather than forcing heterogeneous biological disorders into a monolithic, leaky database, the architecture partitions data, physiological kinetics, mathematical modeling, and self-learning adaptation into discrete **Clinical Disease Branches**.

### Core Tenets of the V9.5 Multi-Branch Platform:
1. **Zero Data Bleed / Strict Disk Isolation**: Each disease branch operates within its own physical filesystem container under `data/branches/{branch_id}/` (`profiles.json`, `events.jsonl`, `labs/`, `reports/`). Data, baselines, and models never overlap or cross-contaminate.
2. **Dedicated Disease Physiological Engines**: Each branch executes mathematically verified, biologically grounded models (e.g., Rotterdam consensus ODEs, 4-quadrant peritoneal lesion staging, continuous glycemic Time-In-Range, NASA 10-minute orthostatic standing deltas, Barnes morning BBT nadirs).
3. **Branch-Individualized Self-Learning Digital Twins**: Every patient in every branch benefits from continuous Bayesian Normal-Inverse-Gamma conjugate updating that adapts to their personalized baseline parameters.
4. **Asymmetrical Workstation Architecture**:
   - **Patient Workstation**: Deeply tailored, dynamic, and individualized. The patient sees only views, color palettes, and clinical widgets designed specifically for their selected condition.
   - **Doctor Workstation**: A unified, high-altitude clinical command center. The doctor oversees all patients across all branches from a single cockpit, with instant multi-branch filtering, cross-branch roster aggregation, and live digital twin evaluation.

---

## 2. Directory Layout & Isolated Storage Topology

```
data/
└── branches/
    ├── pcos/
    │   ├── profiles.json          # Isolated PCOS patient records
    │   ├── events.jsonl           # Immutable event stream
    │   ├── labs/                  # OCR-parsed hormonal lab reports
    │   └── reports/               # Clinician & patient summary PDFs
    ├── endometriosis/
    │   ├── profiles.json          # Isolated Endometriosis patient records
    │   ├── events.jsonl           # Inflammatory pain & flare event log
    │   ├── labs/                  # Imaging & laparoscopic records
    │   └── reports/               # rASRM / #Enzian stage summaries
    ├── diabetes/
    │   ├── profiles.json          # Isolated Diabetes / insulin profiles
    │   ├── events.jsonl           # Continuous CGM & meal excursion logs
    │   ├── labs/                  # HbA1c & fasting insulin lab reports
    │   └── reports/               # Glycemic ambulatory profile exports
    ├── autonomic_pots/
    │   ├── profiles.json          # Isolated POTS orthostatic records
    │   ├── events.jsonl           # NASA active stand test logs
    │   ├── labs/                  # Autonomic reflex & tilt table records
    │   └── reports/               # Hemodynamic stability reports
    └── thyroid/
        ├── profiles.json          # Isolated Thyroid & BBT records
        ├── events.jsonl           # Diurnal thermal logging streams
        ├── labs/                  # TSH, Free T3, Free T4 panel OCRs
        └── reports/               # Metabolic rate & dosage chronopharmacology
```

Any modification to a patient in `endometriosis` touches only `data/branches/endometriosis/` and cannot alter or invalidate data in `diabetes`, `pcos`, `autonomic_pots`, or `thyroid`.

---

## 3. Mathematical Models & Clinical Grounding

| Disease Branch | Clinical Engine | Primary Biological Formulas & Kinetic Models | Validated Thresholds |
|---|---|---|---|
| **PCOS** (`pcos`) | `PCOSEngine` | • Rotterdam 2003 / 2023 3-domain consensus.<br>• 30-day HPO axis differential equations: $\frac{d[\text{LH}]}{dt}, \frac{d[\text{FSH}]}{dt}, \frac{d[\text{E}_2]}{dt}, \frac{d[\text{P}_4]}{dt}$.<br>• Weibull next-menses survival hazard $S(t) = \exp(-(t/\lambda)^k)$. | • Positive: $\ge 2/3$ Rotterdam criteria.<br>• LH:FSH surge threshold $>2.0$. |
| **Endometriosis** (`endometriosis`) | `EndometriosisEngine` | • 4-Quadrant peritoneal depth (#Enzian classification).<br>• Inflammatory flare hazard: $I_{\text{flare}} = 35 \Delta T_{\text{skin}} + 40 \text{GSR}_{\text{excess}} + 25 \text{HRV}_{\text{deficit}} + 20 (\text{VAS}/10)$.<br>• rASRM laparoscopic point accumulation. | • Flare Hazard: Low ($<30\%$), Moderate ($30-60\%$), Severe ($>60\%$).<br>• Remission index: $100 - (\text{VAS} \times 7 + \text{Hazard} \times 0.3)$. |
| **Diabetes** (`diabetes`) | `DiabetesEngine` | • Nathan et al. ADA consensus: $eA1c = \frac{\bar{G} + 46.7}{28.7}$.<br>• Glycemic CV: $\text{CV}\% = \frac{\sigma}{\mu} \times 100\%$.<br>• HOMA-IR: $\frac{\text{Glucose} \times \text{Insulin}}{405}$.<br>• QUICKI: $\frac{1}{\log(\text{Glu}) + \log(\text{Ins})}$.<br>• Postprandial 2-compartment clearance ODE: $G(t) = G_0 + \Delta G \cdot e^{-k_{\text{clear}} t}$. | • TIR Target: $\ge 70\%$ within $70-140\text{ mg/dL}$.<br>• CV% Target: $\le 36\%$ (stable vs volatile).<br>• Insulin resistance: $\text{HOMA-IR} \ge 2.5$. |
| **POTS** (`autonomic_pots`) | `AutonomicPOTSEngine` | • NASA 10-Minute Active Standing Orthostatic test.<br>• Sustained heart rate delta: $\Delta \text{HR} = \text{HR}_{\text{stand}} - \text{HR}_{\text{supine}}$.<br>• Orthostatic hypotension exclusion check: $\Delta \text{SBP} \ge -20\text{ mmHg}$.<br>• Parasympathetic vagal recovery: $\text{RMSSD}$. | • POTS Positive: Sustained $\Delta \text{HR} \ge 30\text{ bpm}$ (or $\ge 40\text{ bpm}$ if age $<20$) without SBP drop $>20\text{ mmHg}$. |
| **Thyroid** (`thyroid`) | `ThyroidEngine` | • Barnes Basal Body Temperature protocol (morning nadir).<br>• Peripheral deiodinase conversion ratio: $\text{Ratio} = \frac{\text{FT}_3}{\text{FT}_4}$.<br>• Resting Metabolic Rate (Katch-McArdle): $\text{RMR} = 370 + 21.6 \times \text{LBM}$.<br>• Levothyroxine fasting bioavailability chronopharmacology. | • Hypothyroid nadir: Morning $\text{BBT} < 36.4^\circ\text{C}$.<br>• Optimal FT3:FT4 ratio: $0.25 - 0.38$.<br>• Normal TSH: $0.4 - 4.0\text{ \mu IU/mL}$. |

---

## 4. Personal Twin Bayesian Self-Learning Engine

Each disease branch integrates the `BranchSelfLearningTwin` engine (`src/disease_branches/branch_self_learning_twin.py`). 

Rather than requiring extensive batch re-training, the digital twin operates via **Normal-Inverse-Gamma (NIG) Conjugate Updating**:
- Prior parameter distribution: $(\mu_0, \kappa_0, \alpha_0, \beta_0)$
- Given a stream of high-quality physiological observations $x = [x_1, \dots, x_N]$:
  $$\kappa_N = \kappa_0 + N$$
  $$\mu_N = \frac{\kappa_0 \mu_0 + N \bar{x}}{\kappa_N}$$
  $$\alpha_N = \alpha_0 + \frac{N}{2}$$
  $$\beta_N = \beta_0 + \frac{1}{2}\sum_{i=1}^N (x_i - \bar{x})^2 + \frac{\kappa_0 N (\bar{x} - \mu_0)^2}{2 \kappa_N}$$

### Disease-Specific Learned Anchors:
- **PCOS**: Basal follicular recruitment rate and LH peak latency.
- **Endometriosis**: Individualized pain sensitivity threshold and basal inflammatory skin temperature offset.
- **Diabetes**: True fasting glucose setpoint and postprandial clearance half-life $t_{1/2}$.
- **POTS**: Resting supine baseline heart rate, personal active standing orthostatic delta, and vagal rebound constant.
- **Thyroid**: Individual morning BBT circadian nadir and thermal response to levothyroxine timing.

---

## 5. UI Architecture & Seamless Switching

### Patient Workstation (`desktop/patient_app/`)
- Topbar includes an active **Disease Branch Selector Combobox** (`🧬 Branch: [🌸 PCOS / 🎗️ Endometriosis / 🩸 Diabetes / 🫀 POTS / 🦋 Thyroid]`).
- Switching branches instantly:
  1. Points the store to `data/branches/{branch_id}/`.
  2. Loads or initializes the isolated patient profile.
  3. Rebinds the self-learning digital twin.
  4. Dynamically swaps the active cockpit in the stacked widget with `EndometriosisBranchView`, `DiabetesBranchView`, `POTSBranchView`, `ThyroidBranchView`, or `PCOSBranchView`.
  5. Updates primary theme accents and telemetry cards.

### Doctor Workstation (`desktop/doctor_app/`)
- Unified cockpit. The doctor does not have to switch modes or restart apps.
- The **Patients Roster** contains a disease branch filter (`All Branches`, `PCOS`, `Endometriosis`, `Diabetes`, `POTS`, `Thyroid`).
- Cross-branch patients are aggregated dynamically via `GLOBAL_BRANCH_STORE.get_all_patients_cross_branch()`.
- When any patient is selected, the **Disease Clinical Twin** tab automatically recognizes the patient's condition and computes the complete clinical evaluation in real-time.

---

## 5. Master Launcher Integration (`START.sh`)

Everything in ENDO-TWIN NEXUS V9.5 is started from `START.sh`:

### Interactive Menu (`./START.sh`)
```
========================================================================
ENDO-TWIN NEXUS V9.5 — MULTI-BRANCH PRECISION DIGITAL TWIN PLATFORM
Clinical Digital Twins • Real-Time Wearable • Multi-Disease Precision
========================================================================
  CLINICAL WORKSTATIONS:
  1) Doctor Workstation (Unified Multi-Branch Cockpit & Roster)
  2) Patient Workstation — PCOS & Reproductive-Endocrine Twin
  3) Patient Workstation — Endometriosis & Adenomyosis Twin
  4) Patient Workstation — Type 2 Diabetes & Cardiometabolic Twin
  5) Patient Workstation — POTS & Autonomic Dysregulation Twin
  6) Patient Workstation — Thyroid & Basal Metabolism Twin
  7) Patient Workstation — Interactive Branch Selector (Demo Mode)
  8) Patient Workstation — Interactive Branch Selector (Live Hardware)
```

### Direct CLI Commands
```bash
./START.sh patient-pcos          # Dedicated PCOS & Reproductive-Endocrine Cockpit
./START.sh patient-endo          # Dedicated Endometriosis & Adenomyosis Cockpit
./START.sh patient-diabetes      # Dedicated Type 2 Diabetes & Cardiometabolic Cockpit
./START.sh patient-pots          # Dedicated POTS & Autonomic Dysregulation Cockpit
./START.sh patient-thyroid       # Dedicated Thyroid & Basal Metabolism Cockpit
./START.sh patient <branch>      # Generic patient workstation routing to branch
./START.sh doctor                # Doctor Unified Cockpit (handles all 5 branches)
```

