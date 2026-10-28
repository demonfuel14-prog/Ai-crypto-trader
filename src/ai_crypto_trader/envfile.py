"""Small, dependency-free loader for local TRADER_* settings."""
import os
from pathlib import Path


def load_local_env(path):
    """Load simple KEY=VALUE lines without overriding already-set environment variables.

    Only TRADER_* keys are accepted; this is configuration, not a general shell parser.
    """
    file_path = Path(path)
    if not file_path.exists():
        return []
    loaded = []
    for line_number, raw_line in enumerate(file_path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(".env line {} must use KEY=VALUE".format(line_number))
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key.startswith("TRADER_") or not key.replace("_", "").isalnum():
            raise ValueError(".env line {} contains a disallowed setting name".format(line_number))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        elif value.startswith(("'", '"')) or value.endswith(("'", '"')):
            raise ValueError(".env line {} has unmatched quotes".format(line_number))
        if "\n" in value or "\r" in value:
            raise ValueError(".env values cannot contain newlines")
        if key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded
