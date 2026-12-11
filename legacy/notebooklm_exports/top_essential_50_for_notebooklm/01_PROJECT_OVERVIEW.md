# 01 - Project Overview - ENDO-TWIN NEXUS (V8.6.1 / V9.5 & CBSE 2026–2027)

> **Current Project Title:** ENDO-TWIN NEXUS: A Multimodal Non-Invasive Digital Hormone Twin Framework for Longitudinal Gynecological & Endocrine Risk Stratification
> **Latest System Version:** V8.6.1 / V9.5 (Active Production)
> **CBSE Science Exhibition:** Sub-Theme: Health, Hygiene & Biomedical Technologies

## What is CHRONO-PCOS?
Local-first multimodal AI-assisted PCOS/PCOD risk pre-screening research ecosystem combining physiological sensing, signal processing, multimodal analysis, AI/ML, ultrasound, longitudinal tracking, patient accessibility, doctor review, local storage, care discovery, educational resources.

Tagline: Sense • Model • Predict • Personalize • Connect

## What it IS
- Research prototype for physiological signal research
- Risk pre-screening tool (not diagnosis)
- Educational demonstration of chrono-metabolic fingerprinting
- Local-first, offline-capable ecosystem
- Patient + Doctor + Care Discovery + Public Website integrated

## What it IS NOT
- Not a medical device
- Not a diagnostic tool (Rotterdam criteria required, requires clinician)
- Not a replacement for professional medical evaluation
- Not claiming to diagnose PCOS, only research risk signals

## Architecture
Sensors (Analog Optical PPG GPIO4, GSR Conductance GPIO5, DS18B20 Temp GPIO6, MPU6050 6-DoF I2C on ESP32-S3, CP3 Protocol with CRC-16) → Signal Processing → Feature Extraction → Baseline Calibration → Disease Modules (risk signals only) → Fusion → Chrono-Metabolic Fingerprint → Screening Results (not diagnosis) → Reporting → Local DB → Patient/Doctor Apps/Care Discovery/Website

## Components
- Patient Android App (Native Kotlin/Compose & PySide6, offline-first)
- Doctor Android App (mobile review)
- Doctor PC App (PySide6, preserves V8.3 src/ui/main_window.py)
- Local Database (SQLite 18 tables, no cloud upload)
- Analysis Engine (signal processing, AI/ML, ultrasound, chrono-metabolic)
- Care Discovery (FIND CARE map/list, providers, supplies, OSM directions)
- Public Website (serious modern scientific, no private records)
- Demo Mode (entire workflow without sensors, labeled DEMO/SIMULATED)

## Scientific Foundation
- PPG-derived HR/HRV (established/derived)
- GSR/EDA (established)
- Motion activity (established)
- Skin temp (established)
- Chrono-metabolic fingerprint (experimental research)
- ML predictions (risk signals, not diagnosis, confidence, limitations)

## Safety
Research/prototype, not replacement for professional consultation, avoid definitive diagnosis, prescriptions, treatment orders, unsupported claims, fabricated stats.

## Why?
Class 11 research innovation: physiological sensing, signal processing, AI/ML, local-first privacy, patient accessibility, doctor review, scientific honesty (limitations, provenance, explainability).

## Version History
V8.1 - Wrist PPG + disease modules
V8.3 - Ultrasound + improved architecture
V8.3+ - Full patient-doctor ecosystem, local DB, care discovery, website, Android apps

## Branding
Primary: ENDO-TWIN NEXUS (V8.6.1 / V9.5 & CBSE 2026–2027)
Historical: CHRONO-TWIN NEXUS V8.3 (keep in old notes)
