# Clinical Disease Branch 03: Type 2 Diabetes & Cardiometabolic Homeostasis

## 1. Clinical Overview & Scope
- **Branch ID**: `diabetes`
- **Clinical Domain**: Metabolic Endocrinology, Glycemic Regulation & Beta-Cell Dynamics
- **Clinical Guidelines**: American Diabetes Association (ADA) Standards of Medical Care in Diabetes (2024), International Consensus on Time in Range (ATTD)
- **Primary Biomarkers**: Fasting Plasma Glucose (FPG), Postprandial Glucose (PPG), Estimated HbA1c (eA1c), Continuous Glycemic Time-In-Range (TIR), Glycemic Coefficient of Variation (CV%), Fasting Serum Insulin, HOMA-IR, QUICKI

## 2. Mathematical Modeling & Algorithms
### Time-In-Range (TIR) & Glycemic Target Partitioning
Based on 24-hour continuous or multi-point blood glucose readings:
- **TIR (70–140 mg/dL or 70–180 mg/dL)**: Standard target $\ge 70\%$.
- **Time Below Range (TBR < 70 mg/dL)**: Hypoglycemia avoidance target $<4\%$.
- **Time Above Range (TAR > 180 mg/dL)**: Hyperglycemia avoidance target $<25\%$.

### Nathan et al. Estimated HbA1c (eA1c) Consensus
Calculates the expected glycated hemoglobin percentage from mean sensor glucose ($\bar{G}$ in mg/dL):
$$eA1c = \frac{\bar{G} + 46.7}{28.7}$$

### Glycemic Variability (CV%)
Measures stability and glycemic swings:
$$\text{CV}\% = \left(\frac{\sigma_G}{\bar{G}}\right) \times 100\%$$
- Stable glycemic profile: $\text{CV}\% \le 36\%$.
- Volatile / high-risk profile: $\text{CV}\% > 36\%$.

### HOMA-IR & QUICKI Insulin Sensitivity Indices
- **Homeostatic Model Assessment of Insulin Resistance (HOMA-IR)**:
  $$\text{HOMA-IR} = \frac{\text{Fasting Glucose (mg/dL)} \times \text{Fasting Insulin (\mu U/mL)}}{405}$$
  - Normal insulin sensitivity: $<1.0$.
  - Early insulin resistance: $1.0 - 2.5$.
  - Significant insulin resistance: $>2.5$.
- **Quantitative Insulin Sensitivity Check Index (QUICKI)**:
  $$\text{QUICKI} = \frac{1}{\log_{10}(\text{Glucose}) + \log_{10}(\text{Insulin})}$$

### 2-Compartment Postprandial Glucose Clearance ODE
Models the glycemic rise and clearance following a meal:
$$\frac{dG}{dt} = -k_{\text{clear}} (G(t) - G_{\text{fasting}}) + I_{\text{absorption}}(t)$$
$$G(t) = G_{\text{fasting}} + \Delta G_{\text{meal}} \cdot \exp(-k_{\text{clear}} t)$$
Where $k_{\text{clear}} = \frac{\ln(2)}{t_{1/2}}$ represents personal insulin-mediated tissue clearance kinetics.

## 3. Self-Learning Personal Twin Parameters
- **Learned Fasting Glucose Anchor**: Personal calibrated baseline morning glucose.
- **Postprandial Clearance Half-Life ($t_{1/2}$)**: Minutes required to clear $50\%$ of peak meal glucose excursion.
- **Carbohydrate Sensitivity Factor**: Expected glucose spike per gram of carbohydrates consumed.

## 4. Workstation Interfaces
- **Patient App**: Live glycemic TIR donut gauge, 180-minute post-meal clearance projection, and meal impact logger.
- **Doctor Workstation**: Ambulatory Glucose Profile (AGP) summary, HOMA-IR / QUICKI trajectory, and glycemic variability histograms.
