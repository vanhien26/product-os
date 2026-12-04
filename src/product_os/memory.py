"""Hybrid Memory (SQLite FTS5 + Lightweight Temporal Graph) cho Product OS.

Lưu trữ và truy xuất customer_insights, decision_audit_trail và các thực thể
liên quan (feature, metric) trực tiếp trong analytics.sqlite mà không cần
Vector DB hay Graph DB bên ngoài.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from datetime import datetime
from typing import Iterable


def _vn_norm(text: str) -> str:
    """Chuẩn hóa tiếng Việt cho FTS: bỏ dấu, lowercase, gộp khoảng trắng.

    FTS5 unicode61 không fold dấu tiếng Việt - index/query phải cùng dạng
    normalized thì 'cach dang ky' mới match 'cách đăng ký'.
    """
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    stripped = stripped.replace("đ", "d").replace("Đ", "d")
    return re.sub(r"\s+", " ", stripped).strip().lower()


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type IN ('table', 'view') AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


def ensure_memory_tables(conn: sqlite3.Connection) -> None:
    """Tạo các bảng Hybrid Memory nếu chưa tồn tại (an toàn với DB cũ)."""
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS customer_insights (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                source TEXT NOT NULL,
                segment TEXT DEFAULT '',
                feature_key TEXT DEFAULT '',
                pain_point TEXT NOT NULL,
                evidence_quote TEXT DEFAULT '',
                severity INTEGER DEFAULT 3
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memory_nodes (
                node_id TEXT PRIMARY KEY,
                node_type TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                status TEXT DEFAULT 'ACTIVE',
                valid_from TEXT NOT NULL,
                valid_to TEXT DEFAULT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memory_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                src_node TEXT NOT NULL,
                relation TEXT NOT NULL,
                dst_node TEXT NOT NULL,
                weight REAL DEFAULT 1.0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (src_node) REFERENCES memory_nodes(node_id),
                FOREIGN KEY (dst_node) REFERENCES memory_nodes(node_id)
            );
        """)
        conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
                node_id UNINDEXED,
                title,
                summary,
                tokenize='unicode61'
            );
        """)
        _rebuild_fts_if_needed(conn)


_FTS_NORM_VERSION = "vn_norm_v1"


def _rebuild_fts_if_needed(conn: sqlite3.Connection) -> None:
    """Rebuild memory_fts sang dạng normalized khi version đổi hoặc lệch số dòng.

    DB cũ index text thô (còn dấu) - đánh version qua meta.memory_fts_norm_version.
    """
    try:
        row = conn.execute(
            "SELECT value FROM meta WHERE key = 'memory_fts_norm_version'"
        ).fetchone()
        version = row[0] if row else None
    except sqlite3.Error:
        version = None
    try:
        fts_count = conn.execute("SELECT COUNT(*) FROM memory_fts").fetchone()[0]
        node_count = conn.execute("SELECT COUNT(*) FROM memory_nodes").fetchone()[0]
    except sqlite3.Error:
        return
    if version == _FTS_NORM_VERSION and fts_count == node_count:
        return
    conn.execute("DELETE FROM memory_fts")
    for nid, title, summary in conn.execute(
        "SELECT node_id, title, summary FROM memory_nodes"
    ).fetchall():
        conn.execute(
            "INSERT INTO memory_fts (node_id, title, summary) VALUES (?, ?, ?)",
            (nid, _vn_norm(title), _vn_norm(summary)),
        )
    try:
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('memory_fts_norm_version', ?)",
            (_FTS_NORM_VERSION,),
        )
    except sqlite3.Error:
        pass


def upsert_node(
    conn: sqlite3.Connection,
    node_id: str,
    node_type: str,
    title: str,
    summary: str,
    status: str = "ACTIVE",
    valid_from: str | None = None,
    valid_to: str | None = None,
) -> None:
    """Thêm hoặc cập nhật node trong memory_nodes và đồng bộ memory_fts."""
    vfrom = valid_from or _today()
    conn.execute(
        """
        INSERT INTO memory_nodes (node_id, node_type, title, summary, status, valid_from, valid_to)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(node_id) DO UPDATE SET
            node_type = excluded.node_type,
            title = excluded.title,
            summary = excluded.summary,
            status = excluded.status,
            valid_to = COALESCE(excluded.valid_to, memory_nodes.valid_to)
        """,
        (node_id, node_type, title, summary, status, vfrom, valid_to),
    )
    conn.execute("DELETE FROM memory_fts WHERE node_id = ?", (node_id,))
    conn.execute(
        "INSERT INTO memory_fts (node_id, title, summary) VALUES (?, ?, ?)",
        (node_id, _vn_norm(title), _vn_norm(summary)),
    )


def ensure_stub_node(
    conn: sqlite3.Connection, node_id: str, node_type: str, title: str
) -> None:
    """Tạo node khung nếu chưa có (dùng cho feature/metric) để giữ toàn vẹn cạnh."""
    row = conn.execute(
        "SELECT 1 FROM memory_nodes WHERE node_id = ?", (node_id,)
    ).fetchone()
    if not row:
        upsert_node(
            conn,
            node_id=node_id,
            node_type=node_type,
            title=title,
            summary=f"{node_type}: {title}",
            status="ACTIVE",
        )


def add_edge(
    conn: sqlite3.Connection,
    src_node: str,
    relation: str,
    dst_node: str,
    weight: float = 1.0,
    created_at: str | None = None,
) -> None:
    """Thêm cạnh có hướng nếu chưa tồn tại bộ (src_node, relation, dst_node)."""
    exists = conn.execute(
        "SELECT 1 FROM memory_edges WHERE src_node = ? AND relation = ? AND dst_node = ?",
        (src_node, relation, dst_node),
    ).fetchone()
    if not exists:
        conn.execute(
            """
            INSERT INTO memory_edges (src_node, relation, dst_node, weight, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (src_node, relation, dst_node, weight, created_at or _today()),
        )


def _find_duplicate_insight(
    conn: sqlite3.Connection, pain_point: str, source: str, segment: str
) -> dict | None:
    """Tìm insight trùng (cùng source+segment, pain_point giống nhau bỏ dấu).

    Dùng FTS để lấy ứng viên rồi so normalized pain_point - chặn insight
    trùng lặp do ghi lại cùng một phát hiện dưới cách viết khác nhau.
    """
    if not _table_exists(conn, "memory_fts"):
        return None
    fts_q = _fts_tokens(pain_point)
    if not fts_q:
        return None
    target = _vn_norm(pain_point)
    try:
        rows = conn.execute(
            """
            SELECT n.node_id FROM memory_fts f
            JOIN memory_nodes n ON n.node_id = f.node_id
            WHERE memory_fts MATCH ? AND n.node_type = 'insight'
            LIMIT 10
            """,
            (fts_q,),
        ).fetchall()
    except sqlite3.OperationalError:
        return None
    for (node_id,) in rows:
        try:
            iid = int(str(node_id).split(":", 1)[1])
        except (IndexError, ValueError):
            continue
        row = conn.execute(
            "SELECT id, source, segment, pain_point FROM customer_insights WHERE id = ?",
            (iid,),
        ).fetchone()
        if not row:
            continue
        if row[1] == source and (row[2] or "") == (segment or "") and _vn_norm(row[3]) == target:
            return {"id": row[0], "node_id": node_id, "source": row[1],
                    "segment": row[2] or "", "pain_point": row[3]}
    return None


def log_insight(
    conn: sqlite3.Connection,
    pain_point: str,
    source: str = "interview",
    segment: str = "",
    feature_key: str = "",
    evidence_quote: str = "",
    severity: int = 3,
    created_at: str | None = None,
) -> dict:
    """Ghi 1 customer insight mới và đồng bộ vào Graph + FTS5.

    Nếu pain_point trùng (bỏ dấu, cùng source+segment) với insight đã có,
    trả về insight cũ với duplicate=True thay vì insert mới.
    """
    ensure_memory_tables(conn)
    dup = _find_duplicate_insight(conn, pain_point, source, segment or "")
    if dup:
        return {
            "id": dup["id"],
            "node_id": dup["node_id"],
            "created_at": "",
            "feature_key": feature_key,
            "severity": None,
            "duplicate": True,
        }
    sev = max(1, min(5, int(severity)))
    date_str = created_at or _today()
    with conn:
        cur = conn.execute(
            """
            INSERT INTO customer_insights
            (created_at, source, segment, feature_key, pain_point, evidence_quote, severity)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (date_str, source, segment, feature_key, pain_point, evidence_quote, sev),
        )
        insight_id = cur.lastrowid
        node_id = f"insight:{insight_id}"
        summary_parts = [pain_point]
        if segment:
            summary_parts.append(f"Segment: {segment}")
        if evidence_quote:
            summary_parts.append(f"Quote: {evidence_quote}")
        summary_parts.append(f"Source: {source} | Severity: {sev}/5")

        upsert_node(
            conn,
            node_id=node_id,
            node_type="insight",
            title=pain_point[:120],
            summary=" | ".join(summary_parts),
            status="ACTIVE",
            valid_from=date_str,
        )
        if feature_key:
            feat_node = f"feature:{feature_key}"
            ensure_stub_node(conn, feat_node, "feature", feature_key)
            add_edge(conn, node_id, "AFFECTS", feat_node, created_at=date_str)

    return {
        "id": insight_id,
        "node_id": node_id,
        "created_at": date_str,
        "feature_key": feature_key,
        "severity": sev,
    }


def log_jtbd(
    conn: sqlite3.Connection,
    situation: str,
    motivation: str,
    outcome: str,
    feature_key: str = "",
    workaround: str = "",
    evidence: str = "",
    created_at: str | None = None,
) -> dict:
    """Ghi 1 Jobs-To-Be-Done có cấu trúc vào memory graph.

    JTBD khác customer_insight (insight = pain quan sát được; JTBD = phát biểu
    công việc người dùng muốn hoàn thành). node_id deterministic theo
    feature + outcome chuẩn hóa -> ghi lại cùng JTBD là update, không tạo trùng.
    """
    ensure_memory_tables(conn)
    date_str = created_at or _today()
    slug_src = _vn_norm(outcome or situation)[:48]
    slug = re.sub(r"[^a-z0-9]+", "-", slug_src).strip("-") or "jtbd"
    scope = feature_key or "general"
    node_id = f"jtbd:{scope}:{slug}"

    existed = conn.execute(
        "SELECT 1 FROM memory_nodes WHERE node_id = ?", (node_id,)
    ).fetchone() is not None

    title = (outcome or situation).strip()[:120]
    parts = [
        f"Situation: {situation.strip()}",
        f"Motivation: {motivation.strip()}",
        f"Outcome: {outcome.strip()}",
    ]
    if workaround.strip():
        parts.append(f"Workaround: {workaround.strip()}")
    if evidence.strip():
        parts.append(f"Evidence: {evidence.strip()}")
    parts.append(f"Feature: {feature_key or '-'}")

    with conn:
        upsert_node(
            conn,
            node_id=node_id,
            node_type="jtbd",
            title=title,
            summary=" | ".join(parts),
            status="ACTIVE",
            valid_from=date_str,
        )
        if feature_key:
            feat_node = f"feature:{feature_key}"
            ensure_stub_node(conn, feat_node, "feature", feature_key)
            add_edge(conn, node_id, "SERVES", feat_node, created_at=date_str)

    return {"node_id": node_id, "created_at": date_str,
            "feature_key": feature_key, "updated": existed}


def sync_decision_node(
    conn: sqlite3.Connection,
    decision_id: int,
    decision_name: str,
    metric_name: str,
    baseline_val: float,
    target_val: float,
    status: str = "IN_PROGRESS",
    logged_at: str | None = None,
    notes: str = "",
    feature_key: str = "",
    insight_ids: Iterable[int] | None = None,
    supersedes_decision_id: int | None = None,
) -> str:
    """Đồng bộ 1 quyết định từ decision_audit_trail vào Graph + FTS5."""
    ensure_memory_tables(conn)
    date_str = logged_at or _today()
    node_id = f"decision:{decision_id}"
    summary = (
        f"Metric: {metric_name} (baseline={baseline_val}, target={target_val}, status={status})"
    )
    if notes:
        summary = f"{summary} | Notes: {notes}"

    with conn:
        upsert_node(
            conn,
            node_id=node_id,
            node_type="decision",
            title=decision_name,
            summary=summary,
            status=status,
            valid_from=date_str,
        )
        if metric_name:
            metric_node = f"metric:{metric_name}"
            ensure_stub_node(conn, metric_node, "metric", metric_name)
            add_edge(conn, node_id, "TARGETS", metric_node, created_at=date_str)
        if feature_key:
            feat_node = f"feature:{feature_key}"
            ensure_stub_node(conn, feat_node, "feature", feature_key)
            add_edge(conn, node_id, "AFFECTS", feat_node, created_at=date_str)
        for iid in insight_ids or ():
            ins_node = f"insight:{int(iid)}"
            if conn.execute(
                "SELECT 1 FROM memory_nodes WHERE node_id = ?", (ins_node,)
            ).fetchone():
                add_edge(conn, node_id, "ADDRESSES", ins_node, created_at=date_str)
        if supersedes_decision_id is not None:
            old_node = f"decision:{int(supersedes_decision_id)}"
            ensure_stub_node(conn, old_node, "decision", f"Decision #{supersedes_decision_id}")
            add_edge(conn, node_id, "SUPERSEDES", old_node, created_at=date_str)
            conn.execute(
                "UPDATE memory_nodes SET status = 'SUPERSEDED', valid_to = ? WHERE node_id = ?",
                (date_str, old_node),
            )
    return node_id


def update_decision_status(
    conn: sqlite3.Connection,
    decision_id: int,
    status: str,
    actual_val: float | None = None,
) -> None:
    """Cập nhật trạng thái quyết định trong memory_nodes + memory_fts sau khi đối soát."""
    if not _table_exists(conn, "memory_nodes"):
        return
    node_id = f"decision:{decision_id}"
    row = conn.execute(
        "SELECT title, summary FROM memory_nodes WHERE node_id = ?", (node_id,)
    ).fetchone()
    if not row:
        return
    summary = row[1] if isinstance(row, tuple) else row["summary"]
    title = row[0] if isinstance(row, tuple) else row["title"]
    if actual_val is not None:
        summary = f"{summary} | Actual: {actual_val} -> {status}"
    else:
        summary = f"{summary} | Outcome: {status}"
    with conn:
        upsert_node(conn, node_id, "decision", title, summary, status=status)


def _fts_tokens(query: str) -> str:
    tokens = re.findall(r"[\w]+", _vn_norm(query), flags=re.UNICODE)
    if not tokens:
        return ""
    return " OR ".join(f'"{t}"' for t in tokens[:12])


def _node_valid_at(row: sqlite3.Row, as_of: str | None, include_superseded: bool) -> bool:
    """Node có hợp lệ tại thời điểm as_of (YYYY-MM-DD) không.

    as_of=None -> lọc theo trạng thái hiện tại (mặc định che SUPERSEDED/valid_to).
    as_of set  -> truy vấn lịch sử: valid_from <= as_of < valid_to (valid_to NULL = còn hiệu lực).
    """
    if as_of:
        vf = row["valid_from"] or ""
        vt = row["valid_to"]
        return vf <= as_of and (vt is None or vt > as_of)
    if not include_superseded and (row["status"] == "SUPERSEDED" or row["valid_to"] is not None):
        return False
    return True


def recall_memory(
    conn: sqlite3.Connection,
    query: str = "",
    feature_key: str = "",
    node_types: Iterable[str] | None = None,
    include_superseded: bool = False,
    as_of: str | None = None,
    limit: int = 5,
) -> dict:
    """Truy xuất ngữ cảnh bằng FTS5 + mở rộng 1-hop trên Graph (an toàn với DB read-only).

    as_of (YYYY-MM-DD): truy vấn trạng thái memory tại thời điểm đó thay vì hiện tại.
    """
    if not _table_exists(conn, "memory_nodes"):
        return {
            "query": query,
            "feature_key": feature_key,
            "seeds": [],
            "relations": [],
            "neighbors": [],
            "message": "Chưa có dữ liệu memory (chưa gọi log_insight hoặc log_decision).",
        }

    conn.row_factory = sqlite3.Row
    seed_rows: list[sqlite3.Row] = []
    seen_ids: set[str] = set()
    allowed_types = set(node_types) if node_types else None

    def _keep(row: sqlite3.Row) -> bool:
        if not _node_valid_at(row, as_of, include_superseded):
            return False
        if allowed_types and row["node_type"] not in allowed_types:
            return False
        return True

    fts_q = _fts_tokens(query)
    if fts_q and _table_exists(conn, "memory_fts"):
        try:
            rows = conn.execute(
                """
                SELECT n.* FROM memory_fts f
                JOIN memory_nodes n ON n.node_id = f.node_id
                WHERE memory_fts MATCH ?
                ORDER BY bm25(memory_fts)
                LIMIT ?
                """,
                (fts_q, max(limit * 3, 15)),
            ).fetchall()
            for r in rows:
                if r["node_id"] not in seen_ids and _keep(r):
                    seed_rows.append(r)
                    seen_ids.add(r["node_id"])
                    if len(seed_rows) >= limit:
                        break
        except sqlite3.OperationalError:
            pass

    if query and len(seed_rows) < limit:
        like_q = f"%{query.strip()}%"
        rows = conn.execute(
            """
            SELECT * FROM memory_nodes
            WHERE (title LIKE ? OR summary LIKE ?)
            ORDER BY valid_from DESC
            LIMIT ?
            """,
            (like_q, like_q, max(limit * 3, 15)),
        ).fetchall()
        for r in rows:
            if r["node_id"] not in seen_ids and _keep(r):
                seed_rows.append(r)
                seen_ids.add(r["node_id"])
                if len(seed_rows) >= limit:
                    break

    # Fallback accent-insensitive: LIKE trên raw text không bắt được query
    # khác dấu tiếng Việt. Quét ứng viên gần nhất, so substring trên bản normalized.
    if query and len(seed_rows) < limit:
        norm_q = _vn_norm(query)
        norm_tokens = [t for t in norm_q.split() if t]
        if norm_tokens:
            rows = conn.execute(
                "SELECT * FROM memory_nodes ORDER BY valid_from DESC LIMIT 200"
            ).fetchall()
            for r in rows:
                if len(seed_rows) >= limit:
                    break
                if r["node_id"] in seen_ids or not _keep(r):
                    continue
                hay = _vn_norm(f"{r['title']} {r['summary']}")
                if all(t in hay for t in norm_tokens):
                    seed_rows.append(r)
                    seen_ids.add(r["node_id"])

    if feature_key:
        feat_id = f"feature:{feature_key}"
        feat_row = conn.execute(
            "SELECT * FROM memory_nodes WHERE node_id = ?", (feat_id,)
        ).fetchone()
        # Feature node là seed cấu trúc để mở rộng graph - bỏ qua node_types filter
        # (filter chỉ áp cho evidence: insight/jtbd/decision...).
        if feat_row and feat_row["node_id"] not in seen_ids and _node_valid_at(
            feat_row, as_of, include_superseded
        ):
            seed_rows.append(feat_row)
            seen_ids.add(feat_id)

    if not query and not feature_key:
        rows = conn.execute(
            "SELECT * FROM memory_nodes ORDER BY valid_from DESC LIMIT ?",
            (limit,),
        ).fetchall()
        for r in rows:
            if r["node_id"] not in seen_ids and _keep(r):
                seed_rows.append(r)
                seen_ids.add(r["node_id"])

    relations: list[dict] = []
    neighbor_ids: set[str] = set()
    if seen_ids and _table_exists(conn, "memory_edges"):
        placeholders = ",".join("?" for _ in seen_ids)
        id_list = list(seen_ids)
        edge_rows = conn.execute(
            f"""
            SELECT src_node, relation, dst_node, weight, created_at
            FROM memory_edges
            WHERE src_node IN ({placeholders}) OR dst_node IN ({placeholders})
            ORDER BY weight DESC, created_at DESC
            """,
            id_list + id_list,
        ).fetchall()
        for er in edge_rows:
            relations.append(dict(er))
            if er["src_node"] not in seen_ids:
                neighbor_ids.add(er["src_node"])
            if er["dst_node"] not in seen_ids:
                neighbor_ids.add(er["dst_node"])

    neighbors: list[dict] = []
    if neighbor_ids:
        placeholders = ",".join("?" for _ in neighbor_ids)
        nrows = conn.execute(
            f"SELECT * FROM memory_nodes WHERE node_id IN ({placeholders})",
            list(neighbor_ids),
        ).fetchall()
        for nr in nrows:
            if _node_valid_at(nr, as_of, include_superseded):
                neighbors.append(dict(nr))

    return {
        "query": query,
        "feature_key": feature_key,
        "seeds": [dict(r) for r in seed_rows],
        "relations": relations,
        "neighbors": neighbors,
    }
