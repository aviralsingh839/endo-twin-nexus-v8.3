# Clinical Disease Branch 02: Endometriosis & Adenomyosis

## 1. Clinical Overview & Scope
- **Branch ID**: `endometriosis`
- **Clinical Domain**: Gynecological Oncology, Peritoneal Staging & Chronic Pelvic Pain
- **Clinical Classifications**: #Enzian 2021 Deep Infiltrating Endometriosis (DIE) Classification, Revised American Society for Reproductive Medicine (rASRM) Stages I–IV
- **Primary Biomarkers**: Pelvic Pain Visual Analog Scale (VAS 0–10), Inflammatory Skin Temperature Differential ($\Delta T_{\text{skin}}$), Galvanic Skin Response (GSR/EDA Tonic), Dysmenorrhea Severity, Deep Dyspareunia Score, Dyschezia Index

## 2. Mathematical Modeling & Algorithms
### 4-Quadrant Peritoneal & Ovarian Lesion Staging (#Enzian Mapping)
Evaluates lesion depth and anatomical involvement across four primary pelvic compartments:
1. **Left Ovary & Fossa**: Superficial peritoneal implants vs endometrioma depth ($>3\text{ cm}$).
2. **Right Ovary**: Cystic endometrioma presence and ovarian fixation.
3. **Pouch of Douglas**: Obliteration status (partial vs complete) and rectovaginal septum infiltration.
4. **Uterosacral Ligaments**: Fibrotic nodularity and ureteral involvement.

### Inflammatory Thermal Flare Hazard Index
Computes instantaneous probability of an active neuro-inflammatory pelvic pain episode:
$$I_{\text{flare}} = 35 \Delta T_{\text{skin}} + 40 \left(\frac{\text{GSR}_{\text{excess}}}{10}\right) + 25 \left(1 - \frac{\text{RMSSD}}{60}\right) + 20 \left(\frac{\text{VAS}}{10}\right)$$
- $\Delta T_{\text{skin}}$: Microvascular inflammatory skin temperature elevation relative to baseline ($^\circ\text{C}$).
- $\text{GSR}_{\text{excess}}$: Sympathetic hyperalgesic tonic skin conductance deflection ($\mu\text{S}$).
- $\text{RMSSD}$: Parasympathetic vagal tone suppression (vagal withdrawal marker).
- $\text{VAS}$: Patient-reported pelvic pain intensity on a 0 to 10 scale.

### Pelvic Remission Index
Tracks longitudinal structural and symptomatic recovery:
$$R_{\text{pelvic}} = \max\left(0, \min\left(100, 100 - (\text{VAS} \times 7 + I_{\text{flare}} \times 0.3)\right)\right)$$

## 3. Self-Learning Personal Twin Parameters
- **Baseline Inflammatory Skin Temperature Anchor**: Patient's afebrile, non-flare basal skin temperature.
- **Pain Sensitivity Coefficient**: Calibrates the personal relationship between autonomic activation and VAS pain ratings.
- **Cyclic Flare Predictor**: Learns the timing of pre-menstrual flare onset (typically days $-3$ to $+2$ relative to menses).

## 4. Workstation Interfaces
- **Patient App**: 4-Quadrant anatomical heatmap, daily flare hazard meter, and pelvic soothing protocol guide.
- **Doctor Workstation**: Complete #Enzian surgical stage classification, rASRM point tabulation, and multi-cycle inflammatory trajectory.
