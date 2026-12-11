# Quickstart — ENDO-TWIN NEXUS (Stitch workstation)

Stitch (`desktop/stitch_ui`) is the product surface. The Qt workstations and the
`notebooklm_all_docs/` exports are archived under `legacy/` (see `legacy/README.md`).

## 1. Install

```bash
make bootstrap          # venv + requirements.txt
```

## 2. Run

```bash
make run                # patient workstation, http://127.0.0.1:8765
make doctor             # clinician workstation, http://127.0.0.1:8765/doctor
make run-tls            # same, over HTTPS with a generated self-signed cert
```

The login gate is **on by default**. First run, create an account on the gate card
(loopback needs no invite). The invite code for extra accounts is printed at startup:

```
Login gate: ON   Invite code: 6f1c9a
```

An existing `--port` / `--wifi` / `--demo` launch still works:

```bash
.venv/bin/python -m desktop.stitch_ui.app --role patient --demo --port /dev/ttyACM0
```

Escape hatch, single-user demo only: `--no-auth` (or `ENDO_TWIN_AUTH=off`).

## 3. What the login actually guarantees

| Property | How |
|---|---|
| Passwords | salted scrypt verifiers (`n=2^14`), constant-time compare, never stored in plain text |
| Account store | `data/auth/accounts.enc` is AES-GCM encrypted; `data/auth/master.key` is `0600` |
| Sessions | opaque 256-bit server-side tokens, `HttpOnly; SameSite=Strict; Secure` under TLS, 30 min idle / 12 h absolute |
| Identity | taken from the session, never from the request body (`/api/patient/local_login` returns 410) |
| Roles | `/doctor` page and `/api/doctor/*` require the `doctor` role |
| Brute force | 5 failed logins ⇒ 60 s lockout per account |
| Consent | account creation requires the research-prototype notice; timestamp stored |
| Erasure | Settings → *Delete Account & Data* removes the account and that participant's records |
| Transport | `--tls` serves HTTPS with a 0600-key self-signed cert (SAN: localhost, 127.0.0.1, LAN IP) |

See [`PRIVACY.md`](PRIVACY.md) for exactly what is stored where.

Honest limit: clinical records in `data/branches/*.json` stay plaintext because the Qt
workstations, exporters and CLIs read them directly. Encrypting that store is a separate
migration with key custody; the account store is encrypted today.

## 4. Test

```bash
make test-fast          # login, AI engines, UI, architecture boundaries (~15 s)
make test               # full suite
```

The three numbers that matter: `tests/test_secure_login.py` (16 auth tests),
`tests/test_stitch_ai_engines.py` (11 engine contract tests),
`tests/test_architecture_boundaries.py` (4 Stitch-vs-legacy guards).
