# Privacy & data handling

ENDO-TWIN NEXUS is a **research prototype, not a medical device**. This page states plainly
what the Stitch workstation stores, where, and how to delete it.

## What is stored

| Data | Location | Protection |
|---|---|---|
| Account (username, role, patient ID, consent timestamp) | `data/auth/accounts.enc` | AES-GCM encrypted, `0600` master key in `data/auth/master.key` |
| Password | never stored | salted scrypt verifier only |
| Session | server memory only | opaque 256-bit token in an `HttpOnly; SameSite=Strict` cookie |
| Clinical profile, symptom logs, twin state | `data/branches/<branch>/profiles.json`, `data/personal_twin_*.json` | local files, `0600`-style repo permissions, **not encrypted** |
| TLS key/cert (only with `--tls`) | `data/auth/tls/` | key `0600` |

Everything stays on the machine running the workstation. Nothing is uploaded unless you
explicitly press a Cloud Sync button, and Cloud Sync is optional.

## Honest limit

Clinical records are plaintext on disk because the Qt workstations, exporters and CLI
tools read them directly. Encrypting that store requires a key-custody migration; the
account store is encrypted today. If the laptop is lost, the account file is useless to an
attacker but the clinical JSON is readable.

## Your rights, implemented

- **Delete everything**: Settings → *Delete Account & Data*. Requires your password,
  removes the account and wipes that participant ID from all five branch stores and the personal twin store.
- **Consent**: accounts cannot be created without ticking the research-prototype notice;
  the timestamp is stored with the account (`consent_at`).
- **Session control**: 30 min idle / 12 h absolute timeout, sign-out revokes the token
  server-side, and changing the password ends every session.

## Not implemented (be honest with your examiner)

- No audit log of record access.
- No per-record encryption.
- No portability export of the account (FHIR/dossier export covers clinical data only).
- No legal basis for processing real patient data — this is for consented demonstration and
  synthetic/demo studies.

For anything involving real patients, this prototype needs an ethics approval, a data
protection review and per-record encryption before use.
