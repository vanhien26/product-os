"""Workspace resolution dùng chung cho CLI và MCP server.

Workspace = thư mục chứa config.yaml + 07_ANALYTICS/.
Tìm theo thứ tự: root_arg > $PRODUCT_OS_ROOT > ./product-os > .
"""

import os
from pathlib import Path
from typing import Optional


def find_workspace(root_arg: str = "") -> Optional[Path]:
    candidates = []
    if root_arg:
        candidates.append(Path(root_arg))
    if os.environ.get("PRODUCT_OS_ROOT"):
        candidates.append(Path(os.environ["PRODUCT_OS_ROOT"]))
    candidates += [Path.cwd() / "product-os", Path.cwd()]
    for c in candidates:
        c = c.expanduser().resolve()
        if (c / "config.yaml").is_file() and (c / "07_ANALYTICS").is_dir():
            return c
    return None
