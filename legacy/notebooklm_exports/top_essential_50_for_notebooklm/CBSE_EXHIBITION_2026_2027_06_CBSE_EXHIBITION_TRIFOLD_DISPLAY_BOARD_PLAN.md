# CBSE SCIENCE EXHIBITION 2026–2027
## TRI-FOLD DISPLAY BOARD (4FT × 3FT) & EXHIBITION BOOTH BLUEPRINT

---

### I. SPECIFICATIONS & DISPLAY BOARD DIMENSIONS

In accordance with official CBSE Science Exhibition guidelines, projects are allocated a standard display table and vertical backdrop:
* **Standard Display Board Format:** 3-Panel Tri-Fold Display Board
* **Total Dimensions:** **48 inches (Width) × 36 inches (Height)** [Approx. 120 cm × 90 cm]
* **Panel Widths:**
  * **Left Panel:** 12 inches (30 cm) × 36 inches (90 cm)
  * **Center Panel (Main):** 24 inches (60 cm) × 36 inches (90 cm)
  * **Right Panel:** 12 inches (30 cm) × 36 inches (90 cm)
* **Color Palette Recommendation:**
  * *Primary Background:* Deep Medical Slate / Pure White (#FFFFFF)
  * *Header / Accents:* Cyber Medical Cyan (#00D2FF) & Surgical Navy (#0A192F)
  * *Alert / Highlight Accents:* Emerald Green (#00E676) for healthy/passing, Coral Crimson (#FF5252) for alerts
* **Typography & Legibility Standards:**
  * *Master Exhibit Title:* 72 pt to 84 pt Bold (readable from 15 feet away)
  * *Section Headings:* 32 pt to 36 pt Bold
  * *Body Text & Explanations:* 18 pt to 24 pt (readable from 4 to 5 feet)
  * *Captions & Legends:* 14 pt to 16 pt

---

### II. VISUAL LAYOUT & ARCHITECTURE OF THE TRI-FOLD BOARD

```
┌───────────────────────────┬───────────────────────────────────────────────────────┬───────────────────────────┐
│        LEFT PANEL         │                     CENTER PANEL                      │        RIGHT PANEL        │
│       (12" × 36")         │                     (24" × 36")                       │       (12" × 36")         │
├───────────────────────────┼───────────────────────────────────────────────────────┼───────────────────────────┤
│                           │           MASTER BANNER: ENDO-TWIN NEXUS              │                           │
│  1. THE PROBLEM           │   Multimodal Non-Invasive Digital Hormone Twin        │  7. RESULTS & ACCURACY    │
│  • 1 in 5 young women     │                                                       │  • Primary Ensemble:      │
│  • 4-7 year delay         ├───────────────────────────────────────────────────────┤    97.92% Holdout Acc     │
│  • Single blood test flaw │  3. THE CORE INNOVATION: DIGITAL HORMONE TWIN         │    0.9989 ROC-AUC         │
│  • Invasive TVS scan      │  • Sense → Model → Predict → Personalize              │  • Complication Mean:     │
│                           │  • Personal Baseline vs. Arbitrary Population Average │    99.93% Accuracy        │
│  2. AIM & HYPOTHESIS      │  • Welford Recurrence Algorithm in O(1) Memory        │                           │
│  • Continuous monitoring  ├───────────────────────────────────────────────────────┤  8. MULTI-DISEASE MODELS  │
│  • Personalized baseline  │  4. SYSTEM ARCHITECTURE & FLOWCHART                   │  • PCOS (98.75% Pheno)    │
│  • Low-cost pre-screening │  [Sensor Pod] ──► [Quality Filter] ──► [Welford]      │  • Endo (0.9984 AUC)      │
│                           │        │                 │                │           │  • Diabetes (100% Cat)    │
│  5. HARDWARE ENGINEERING  │        ▼                 ▼                ▼           │  • POTS (100% Active)     │
│  • ESP32-S3 Dual-Core     │  [CP3 Protocol]   [Ensemble ML]   [Clinical Dossier] │  • Thyroid (100% Tier)    │
│  • Analog PPG (Pulse/HRV) ├───────────────────────────────────────────────────────┤                           │
│  • GSR (Autonomic Stress) │  6. "ZERO FAKE DATA" WATCHDOG                         │  9. RURAL HEALTH IMPACT   │
│  • DS18B20 (Skin Temp)    │  • 1.5s Disconnection Isoelectric Flatline Safeguard  │  • Under ₹2,800 INR vs    │
│  • MPU6050 (6-DoF Motion) │  • Absolute Scientific Honesty                        │    ₹15,000 Hospital Scan  │
│                           │                                                       │  • Ayushman Bharat Ready  │
│  BILL OF MATERIALS:       │  UI SNAPSHOTS: Patient Cockpit & Doctor Station       │  • 100% Offline Privacy   │
│  Total Pod: Under ₹1,800  │  [Photo: PySide6 Dark UI & XAI Waterfall Attribution] │                           │
└───────────────────────────┴───────────────────────────────────────────────────────┴───────────────────────────┘
```

---

### III. DETAILED PANEL-BY-PANEL CONTENT BREAKDOWN

#### LEFT PANEL: CONTEXT, AIM & HARDWARE (12" × 36")
* **Section 1: The Clinical Crisis**
  * *Headline:* 22% of young Indian women suffer from PCOS.
  * *Key Pain Points:*
    * Average diagnostic delay: **4 to 7 years**.
    * Venipuncture blood snapshot flaw: misses circadian cortisol and hormone oscillations.
    * Transvaginal ultrasound (TVS) is culturally and clinically unacceptable for adolescent girls.
* **Section 2: Project Aim & Hypothesis**
  * *Aim:* Engineer an offline, non-invasive Digital Hormone Twin to learn personal homeostatic baselines and pre-screen endocrine risks with $> 95%$ accuracy.
  * *Scientific Hypothesis:* Continuous autonomic biosignals (PPG variability + electrodermal conductance + basal thermal shift) combined with clinical history provide superior risk stratification over static snapshots.
* **Section 3: Cyber-Physical Hardware Pod**
  * *Microcontroller:* ESP32-S3 (Dual-Core 240 MHz Xtensa LX7, BLE 5.0, 16MB Flash).
  * *Sensor Suite:*
    * **Analog PPG (GPIO4):** Capillary pulse waveform & Heart Rate Variability (RMSSD).
    * **GSR / EDA (GPIO5):** Sympathovagal skin conductance & stress index.
    * **DS18B20 (GPIO6):** 1-Wire basal skin surface temperature (0.0625°C resolution).
    * **MPU6050 (GPIO8/9):** 6-DoF motion index & kinematic artifact gating.
  * *Itemized Hardware Cost:* **₹1,800 INR (~$21.70 USD)** total bill of materials.

---

#### CENTER PANEL: CORE INNOVATION & ARCHITECTURE (24" × 36")
* **Master Header:**
  * **ENDO-TWIN NEXUS**  
    *A Multimodal Non-Invasive Digital Hormone Twin Framework for Longitudinal Gynecological & Endocrine Risk Stratification*
* **Section 4: The 4-Step Paradigm**
  ```
┌────────────────────────────────────────────────────────────────────────┐
│           Sense  ──▶  Model  ──▶  Predict  ──▶  Personalize            │
└────────────────────────────────────────────────────────────────────────┘
```
  * *Sense:* Continuous 20 Hz multi-sensor acquisition.
  * *Model:* Welford’s Algorithm dynamically updates individual mean (μ) and variance (σ²) in O(1) constant space.
  * *Predict:* Departure from personal baseline (Z = (x - μ) / σ) feeds Soft-Voting Machine Learning Ensemble.
  * *Personalize:* Predicts individual complication trajectories (30/60/90-day recovery curves).
* **Section 5: Mathematical Formulation (Welford's Algorithm)**
  ```
┌────────────────────────────────────────────────────────────────────────┐
│ [EQUATION] WELFORD'S ONLINE BASELINE RECURRENCE FORMULA                │
│                                                                        │
│   • Running Mean:        μₖ = μₖ₋₁ + (xₖ - μₖ₋₁) / k                   │
│   • Sum of Squares:      M₂,ₖ = M₂,ₖ₋₁ + (xₖ - μₖ₋₁) × (xₖ - μₖ)         │
│   • Standard Deviation:  σₖ = √( M₂,ₖ / (k - 1) )                      │
└────────────────────────────────────────────────────────────────────────┘
```
  * *Advantage:* Zero memory bloat, no historical data leakage, numerically stable.
* **Section 6: Machine Learning Pipeline**
  * **Harmonized Dataset:** 1,437 validated patient records across 53 clinical & telemetry features.
  * **Soft-Voting Ensemble:** Combines Random Forest (80 trees) + Histogram Gradient Boosting + L2 Logistic Regression.
  * **Rotterdam Consensus:** Classifies into Phenotypes A, B, C, or D.
* **Section 7: "Zero Fake Data" Watchdog**
  * If the wearable is disconnected for $> 1.5$ seconds, the graph renders an isoelectric flatline. Absolutely zero synthetic data generation.
* **Visuals (Center Panel Images):**
  * High-resolution screenshot of the PySide6 Patient Workstation.
  * Diagram of the Explainable AI (XAI) Waterfall Feature Attribution chart.

---

#### RIGHT PANEL: RESULTS, VALIDATION & SOCIETAL IMPACT (12" × 36")
* **Section 8: Model Performance & Holdout Verification**
  * *Holdout Evaluation ($n = 288$ unobserved patients):*
    * **Overall Accuracy:** **`97.92%`**
    * **Balanced Accuracy:** **`96.99%`**
    * **ROC-AUC Score:** **`0.9989`**
    * **Sensitivity:** **`94.94%`** | **Specificity:** **`99.04%`**
* **Section 9: 5 Secondary Complication Models**
  * *Glycemic / Insulin Resistance Risk:* **`100.0%`** Acc
  * *Cardiovascular Strain:* **`100.0%`** Acc
  * *Metabolic Adiposity / MASLD:* **`100.0%`** Acc
  * *Endometrial Dysfunction:* **`99.65%`** Acc
  * *Autonomic Strain:* **`100.0%`** Acc
  * *Mean Complication Accuracy:* **`99.93%`**
* **Section 10: Multi-Disease Expansion (v9.5)**
  * Models for Endometriosis, Diabetes, POTS, and Thyroid.
* **Section 11: Real-World Public Health Utility**
  * **Ayushman Bharat Readiness:** Deployable at rural Health & Wellness Centres (HWCs) operated by ANMs.
  * **100% Offline Privacy:** Encrypted local SQLite storage (18 tables), zero cloud dependency, HIPAA/DPDP Act 2023 compliant.
  * **HL7 FHIR R4 Export:** Generates interoperable medical dossiers stamped with cryptographic SHA-256 seals.
* **Section 12: Quality Assurance & Code Integrity**
  * **`152 / 152 Automated Tests Passing (100% Green)`**.

---

### IV. PHYSICAL EXHIBITION TABLE SETUP & BOOTH ARRANGEMENT

A professional booth layout ensures effortless judge interaction, seamless demonstrations, and hygienic safety:

```
┌────────────────────────────────────────────────────────────────────────┐
│                      TRI-FOLD DISPLAY BOARD (4FT × 3FT)                │
└────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                         EXHIBITION TABLE SETUP                         │
│                                                                        │
│   ┌───────────────────┐    ┌───────────────────┐   ┌────────────────┐  │
│   │   PRIMARY LAPTOP  │    │  ESP32-S3 POD     │   │ PRINTED DOSSIER│  │
│   │  Running PySide6  │    │  Wearable Device  │   │ Spiral Bound   │  │
│   │  Workstations &   │    │  On Display Stand │   │ Project File & │  │
│   │  Live Demo Graph  │    │  + Alcohol Wipes  │   │ QR Handouts    │  │
│   └───────────────────┘    └───────────────────┘   └────────────────┘  │
│                                                                        │
│   ┌───────────────────┐    ┌───────────────────┐   ┌────────────────┐  │
│   │  SECONDARY TABLET │    │  HARDWARE DISPLAY │   │ STUDENT        │  │
│   │  (Optional Mobile │    │  Exposed Sensor   │   │ PRESENTER      │  │
│   │   Companion App)  │    │  PCB Breadboard   │   │ Formal Attire  │  │
│   └───────────────────┘    └───────────────────┘   └────────────────┘  │
└────────────────────────────────────────────────────────────────────────┘
```

1. **Laptop Station (Left Center):**
   * Keep PySide6 dark UI open. Screen brightness at 100%. Power plugged in (disable sleep/screensaver).
2. **Live Hardware Pod (Center):**
   * Place the 3D-printed ESP32-S3 wearable pod on an elevated presentation stand.
   * Keep a box of medical isopropyl alcohol swabs next to it to sanitize finger clips between judges.
3. **Hardware Circuit Demonstrator (Right Center):**
   * A secondary exposed breadboard unit displaying the raw ESP32-S3, DS18B20, and MPU6050 pins with neat labels, demonstrating authentic student soldering and circuit craftsmanship.
4. **Physical Documentation Stack (Right):**
   * Printed, spiral-bound copies of:
     1. Official CBSE Investigatory Project File (13 chapters).
     2. Official CBSE Project Synopsis.
     3. Sample Vector PDF Clinical Dossier with SHA-256 seal.
   * Printed postcard-sized handouts featuring a QR code linking to the GitHub repository and project documentation.

---

### V. PRINTING & MATERIAL SELECTION TIPS

* **Substrate Material:** Mount vinyl prints on high-density 5 mm Sunboard / Foam Board for rigidity and durability.
* **Surface Finish:** Use **Matte Lamination** rather than glossy lamination to eliminate harsh glare from exhibition hall fluorescent tube lights.
* **Text Contrast:** Ensure dark text on light backgrounds or high-contrast neon cyan/green on dark backgrounds for optimal readability.
