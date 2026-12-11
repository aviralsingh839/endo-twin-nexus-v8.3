"""Suite defaults.

The login gate is ON by default in production. The rest of the suite tests the
workstation, not the gate, so it opts out here; tests/test_secure_login.py passes
``require_auth=True`` explicitly to exercise the real path.
"""
import os

os.environ.setdefault("ENDO_TWIN_AUTH", "off")
