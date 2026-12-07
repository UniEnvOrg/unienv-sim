"""Pytest process defaults for portable core tests."""
import os

# Some tests import JAX directly, before a simulator can set its own policy.
os.environ.setdefault("XLA_PYTHON_CLIENT_PREALLOCATE", "false")
