"""Scaffold `.product-os/` workspace cho `product-os init`.

Nguyên tắc: workspace chỉ chứa DỮ LIỆU instance (config, DB, decision log,
reports, file per-project như event map). Toàn bộ code + SSOT là symlink
trỏ về kernel trong package product_os.kernel - một kernel duy nhất, nhiều
workspace dùng chung, không copy drift.

Cấu trúc tạo ra::

    .product-os/
      config.yaml            (bản copy template, còn {{tokens}})
      README.md              (con trỏ hướng dẫn)
      reports/               (output scan/cwv/review - real)
      07_ANALYTICS/          (real: data/ ; symlink: schema.sql, init_db.py, eval/)
      08_DECISION_LOG/       (real: skeleton decision_log/backlog/initiatives)
      00_HARNESS_CORE/       (real dir; symlink từng file trừ output freshness)
      packs/                 (real dir; web-analytics real + file symlinks,
                              các pack khác symlink nguyên thư mục)
      scripts, .agents, ...  (symlink nguyên thư mục tới kernel)
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from .workspace import KERNEL_ROOT

# File/thư mục con trong 00_HARNESS_CORE là OUTPUT per-workspace, không symlink.
HARNESS_REAL_FILES = {"knowledge_freshness.json", "knowledge_freshness.md"}

# File trong packs/web-analytics là dữ liệu per-project, không symlink.
WEB_ANALYTICS_REAL_FILES = {"ga4_event_map.yaml", "ga4_event_map.draft.yaml"}

# Thư mục kernel symlink nguyên (read-only assets).
DIR_LINKS = [
    "scripts",
    ".agents",
    "_template_pack",
    "01_STRATEGIC_PLAN",
    "02_FRAMEWORKS",
    "03_SKILLS",
    "05_DOMAINS",
    "06_PRD_SPECS",
]

# Pack có file per-project -> real dir + symlink từng entry còn lại.
PACK_DIR_LINKS = ["backend-mcp", "meta-ads", "google-ads"]

README_TEXT = """# .product-os - Product OS workspace

Thư mục này là instance data của Product OS agent trong repo hiện tại.

- `config.yaml`: project manifest (điền qua `product-os intake`)
- `07_ANALYTICS/data/`: SQLite data mart + credentials vault
- `08_DECISION_LOG/`: decision log, incubator backlog, initiatives
- `reports/`: web_scan.json, cwv.json/md, web_review.md, dashboards
- Các mục còn lại là symlink tới kernel (code + SSOT) trong package
  `product_os.kernel` - không sửa trực tiếp, update bằng `pip install -U product-os`.

Lệnh thường dùng (chạy từ repo root):
  product-os doctor        # trạng thái workspace
  product-os intake        # khai báo thông tin dự án
  product-os ingest ga4    # nạp dữ liệu (cần credentials)
  product-os loop --all    # chạy 1 chu kỳ Operating Loop
  product-os mcp           # MCP server cho agent (Cursor/Claude Code/Windsurf)
"""


def is_ephemeral_env(kernel: Path = KERNEL_ROOT) -> bool:
    """Phát hiện đang chạy từ cache tạm (uvx / pipx run) để tránh symlink chết."""
    s = str(kernel).lower().replace("\\", "/")
    markers = ("/uv/archive-", "/uv/cache/", "/pipx/.cache/", "/tmp/", "/var/folders/")
    return any(m in s for m in markers)


def _link(src: Path, dst: Path, copy: bool = False) -> None:
    if dst.exists() or dst.is_symlink():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if copy:
        if src.is_dir():
            shutil.copytree(
                src,
                dst,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                dirs_exist_ok=True,
            )
        else:
            shutil.copy2(src, dst)
    else:
        os.symlink(src, dst)


def _mirror_dir(
    kernel_dir: Path, ws_dir: Path, real_names: set[str], copy: bool = False
) -> None:
    """Tạo ws_dir real; symlink (hoặc copy) mọi entry của kernel_dir trừ real_names."""
    ws_dir.mkdir(parents=True, exist_ok=True)
    for entry in sorted(kernel_dir.iterdir()):
        if entry.name in real_names or entry.name == "__pycache__":
            continue
        _link(entry, ws_dir / entry.name, copy=copy)


def scaffold_workspace(
    ws: Path, kernel: Path = KERNEL_ROOT, copy: bool | None = None
) -> Path:
    """Tạo workspace tại `ws`. Trả về đường dẫn workspace.

    copy=None: tự động chọn copy khi chạy từ env tạm (uvx/pipx run),
    hoặc symlink khi cài cố định.
    """
    use_copy = is_ephemeral_env(kernel) if copy is None else copy
    ws = ws.expanduser().resolve()
    ws.mkdir(parents=True, exist_ok=True)

    # config.yaml: copy template (không symlink - instance sở hữu file này)
    cfg_src = kernel / "config.yaml"
    cfg_dst = ws / "config.yaml"
    if cfg_src.is_file() and not cfg_dst.exists():
        shutil.copy2(cfg_src, cfg_dst)

    (ws / "README.md").write_text(README_TEXT, encoding="utf-8")
    (ws / ".gitignore").write_text(
        "# Instance data - khong commit\n"
        "07_ANALYTICS/data/\nreports/\n"
        "00_HARNESS_CORE/knowledge_freshness.*\n"
        "08_DECISION_LOG/initiatives.json\n"
        "packs/web-analytics/ga4_event_map.yaml\n"
        "packs/web-analytics/ga4_event_map.draft.yaml\n"
        "*.key\n.env\n",
        encoding="utf-8")
    (ws / "reports").mkdir(exist_ok=True)

    # 07_ANALYTICS: real data/ + eval + files
    _mirror_dir(kernel / "07_ANALYTICS", ws / "07_ANALYTICS", {"data"}, copy=use_copy)
    (ws / "07_ANALYTICS" / "data").mkdir(exist_ok=True)

    # 08_DECISION_LOG: copy skeleton (instance sở hữu nội dung)
    dl_dst = ws / "08_DECISION_LOG"
    dl_dst.mkdir(exist_ok=True)
    for f in (kernel / "08_DECISION_LOG").iterdir():
        if f.is_file() and not (dl_dst / f.name).exists():
            shutil.copy2(f, dl_dst / f.name)

    # 00_HARNESS_CORE: real dir, mirror files trừ output freshness
    _mirror_dir(
        kernel / "00_HARNESS_CORE",
        ws / "00_HARNESS_CORE",
        HARNESS_REAL_FILES,
        copy=use_copy,
    )

    # packs: real dir; web-analytics mirror riêng, còn lại mirror nguyên
    packs_ws = ws / "packs"
    packs_ws.mkdir(exist_ok=True)
    for pack in sorted((kernel / "packs").iterdir()):
        if not pack.is_dir() or pack.name == "__pycache__":
            continue
        if pack.name == "web-analytics":
            _mirror_dir(
                pack, packs_ws / pack.name, WEB_ANALYTICS_REAL_FILES, copy=use_copy
            )
        else:
            _link(pack, packs_ws / pack.name, copy=use_copy)

    # Mirror các thư mục asset còn lại
    for name in DIR_LINKS:
        src = kernel / name
        if src.exists():
            _link(src, ws / name, copy=use_copy)

    # Mirror mọi top-level asset khác chưa xử lý (docs kèm kernel nếu có)
    handled = {"config.yaml", "README.md", "reports", "07_ANALYTICS",
               "08_DECISION_LOG", "00_HARNESS_CORE", "packs", *DIR_LINKS}
    for entry in sorted(kernel.iterdir()):
        if entry.name in handled or entry.name.startswith(".") or entry.name == "__pycache__":
            continue
        if entry.is_dir() and not (ws / entry.name).exists():
            _link(entry, ws / entry.name, copy=use_copy)

    return ws
