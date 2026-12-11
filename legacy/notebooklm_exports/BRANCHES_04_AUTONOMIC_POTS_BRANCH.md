# Clinical Disease Branch 04: POTS & Autonomic Dysregulation

## 1. Clinical Overview & Scope
- **Branch ID**: `autonomic_pots`
- **Clinical Domain**: Autonomic Neuroscience, Cardiovascular Hemodynamics & Dysautonomia
- **Diagnostic Criteria**: Heart Rhythm Society (HRS) / American Autonomic Society (AAS) Consensus Criteria for Postural Orthostatic Tachycardia Syndrome (POTS)
- **Primary Biomarkers**: Supine Resting Heart Rate, Active Standing Heart Rate (Minutes 1, 2, 3, 5, 10), Orthostatic Delta HR ($\Delta \text{HR}$), Systolic Blood Pressure Delta ($\Delta \text{SBP}$), Diastolic Blood Pressure Delta ($\Delta \text{DBP}$), Parasympathetic Vagal Tone (RMSSD), Daily Fluid (mL) and Sodium (mg) Intake Adherence

## 2. Mathematical Modeling & Algorithms
### NASA 10-Minute Active Standing Orthostatic Test
A standardized clinical evaluation protocol:
1. Patient rests supine for $\ge 5$ minutes to establish true resting hemodynamic baseline ($\text{HR}_{\text{supine}}, \text{BP}_{\text{supine}}$).
2. Patient stands upright motionless for 10 minutes, with measurements sampled at minutes 1, 2, 3, 5, 7, and 10.
3. **POTS Diagnostic Threshold**:
   $$\Delta \text{HR}_{\text{stand}} = \max_{t \in [1, 10]} (\text{HR}(t)) - \text{HR}_{\text{supine}}$$
   $$\text{Meets Criteria} = (\Delta \text{HR}_{\text{stand}} \ge 30\text{ bpm}) \land (\Delta \text{SBP}_{\text{stand}} \ge -20\text{ mmHg})$$
   *(Note: For adolescents aged 12–19, the threshold is $\ge 40\text{ bpm}$).*
4. **Orthostatic Hypotension Exclusion**:
   If systolic blood pressure drops by $>20\text{ mmHg}$ or diastolic drops by $>10\text{ mmHg}$ within the first 3 minutes, the condition is classified as Classic Orthostatic Hypotension (OH), ruling out primary POTS.

### Parasympathetic Vagal Modulation (RMSSD)
$$\text{RMSSD} = \sqrt{\frac{1}{N-1} \sum_{i=1}^{N-1} (\text{RR}_{i+1} - \text{RR}_i)^2}$$
Monitors rapid vagal baroreflex buffering capacity. Severe vagal suppression ($<20\text{ ms}$) correlates with impending presyncope.

### Hemodynamic Volume Expansion Index
Evaluates daily adherence to salt and water loading protocols:
$$\text{Adherence}\% = \min\left(100, \frac{1}{2}\left[\left(\frac{\text{Water Intake (mL)}}{3000}\right) + \left(\frac{\text{Sodium Intake (mg)}}{5000}\right)\right] \times 100\%\right)$$

## 3. Self-Learning Personal Twin Parameters
- **Learned Supine Resting HR Anchor**: True resting nocturnal and supine heart rate.
- **Learned Orthostatic Delta ($\Delta \text{HR}$)**: Individualized tachycardic response magnitude under typical upright conditions.
- **Vagal Recovery Rebound Constant**: Time constant for parasympathetic reactivation upon return to seated or supine posture.

## 4. Workstation Interfaces
- **Patient App**: Interactive 10-Minute Active Stand test timer, upright time tracker, fluid/salt goal tracker, and presyncope warning radar.
- **Doctor Workstation**: Complete NASA lean hemodynamic timecourse table, SBP/DBP delta checks ruling out OH, and baroreflex sensitivity curves.
