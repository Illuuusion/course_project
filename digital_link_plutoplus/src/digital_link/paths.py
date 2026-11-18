"""Paths for GRC defaults, independent of Companion's working directory."""
from pathlib import Path


def project_path(relative):
    return str(Path(__file__).resolve().parents[2] / relative)
