"""Keep password hashing cheap in this package's tests."""

import os

os.environ.setdefault("EUREPRAXIS_PASSWORD_ROUNDS", "1200")
