"""Shared config/brand-context loading for every pipeline stage."""
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv()

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG_PATH = REPO_ROOT / "config.yaml"
BRAND_CONTEXT_PATH = REPO_ROOT / "brand_context.yaml"


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text())


def load_brand_context() -> dict:
    return yaml.safe_load(BRAND_CONTEXT_PATH.read_text())
