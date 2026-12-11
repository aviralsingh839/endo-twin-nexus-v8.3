# Clinical Disease Branch 01: PCOS & Reproductive-Endocrine Axis

## 1. Clinical Overview & Scope
- **Branch ID**: `pcos`
- **Clinical Domain**: Reproductive Endocrinology & Gynecological Homeostasis
- **Primary Phenotypes**: Phenotype A (Classic / Full), Phenotype B (Ovulatory), Phenotype C (Non-HA), Phenotype D (Mild)
- **Primary Biomarkers**: LH, FSH, LH:FSH Ratio, Estradiol (E2), Progesterone (P4), Total/Free Testosterone, AMH, Follicle Count, Cycle Regularity

## 2. Mathematical Modeling & Algorithms
### Rotterdam 2003 / 2023 Multi-Domain Diagnostic Consensus
Diagnosis requires at least 2 of the following 3 criteria:
1. **Oligo- or Anovulation**: Cycle length $<21$ or $>35$ days, or $<8$ cycles/year.
2. **Clinical and/or Biochemical Hyperandrogenism**: Elevated serum testosterone / FAI, or moderate/severe hirsutism (Ferriman-Gallwey score $\ge 4-6$).
3. **Polycystic Ovarian Morphology (PCOM)**: Ultrasound follicle count per ovary (FNPO) $\ge 20$ or ovarian volume $\ge 10\text{ mL}$.

### 30-Day HPO Axis Neural Differential Equations
Models the hypothalamic-pituitary-ovarian feedback loop:
$$\frac{d[\text{GnRH}]}{dt} = v_{\text{basal}} - k_{\text{E2,neg}} [\text{E}_2] - k_{\text{P4,neg}} [\text{P}_4] + k_{\text{E2,pos}} [\text{E}_2] \cdot \mathbb{I}_{[\text{E}_2] > \theta_{\text{surge}}}$$
$$\frac{d[\text{LH}]}{dt} = \alpha_{\text{LH}} [\text{GnRH}] - \beta_{\text{LH}} [\text{LH}]$$
$$\frac{d[\text{FSH}]}{dt} = \alpha_{\text{FSH}} [\text{GnRH}] \cdot \frac{1}{1 + \gamma_{\text{inhibin}} [\text{Inhibin B}]} - \beta_{\text{FSH}} [\text{FSH}]$$

### Weibull Survival Next-Menses Arrival Density
Predicts the probability density $f(t)$ and survival function $S(t)$ of the next menstrual period:
$$S(t) = \exp\left( - \left(\frac{t}{\lambda}\right)^k \right)$$
$$f(t) = \frac{k}{\lambda} \left(\frac{t}{\lambda}\right)^{k-1} \exp\left( - \left(\frac{t}{\lambda}\right)^k \right)$$
Where shape parameter $k$ controls cycle variance and scale $\lambda$ represents median cycle duration.

## 3. Self-Learning Personal Twin Parameters
- **Learned LH Surge Threshold**: Individualized peak LH:FSH ratio required to trigger follicle rupture.
- **Follicular Recruitment Velocity**: Rates of antral follicle cohort maturation.
- **Continuous Calibration**: Bayesian conjugate updates adapt the cycle arrival distribution based on patient-logged menses onsets.

## 4. Workstation Interfaces
- **Patient App**: Full reproductive-endocrine cockpit with ovulation countdowns, LH:FSH surge monitor, and dual-pathway recourse actions (lifestyle vs medical).
- **Doctor Workstation**: In-depth HPO axis trajectory graph, follicle kinetics timeline, and Rotterdam diagnostic evidence summary.
