"""Validation rules shared by every adapter; the UI and MCP server mirror them."""

import re

KEY_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
KEY_MIN_LENGTH = 3
KEY_MAX_LENGTH = 64
NAME_MAX_LENGTH = 100
DESCRIPTION_MAX_LENGTH = 500
ENV_KEY_PATTERN = r"^[a-z0-9-]{1,32}$"

_KEY_RE = re.compile(KEY_PATTERN)


def is_valid_flag_key(key: str) -> bool:
    return KEY_MIN_LENGTH <= len(key) <= KEY_MAX_LENGTH and _KEY_RE.fullmatch(key) is not None
