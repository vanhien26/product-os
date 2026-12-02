#!/usr/bin/env python3
"""
DECISION AUDIT TRAIL & CLOSED-LOOP TRACKER (Product OS - domain agnostic)

Sổ cái theo dõi quyết định chiến lược và tự động đối soát kết quả sau triển khai.

Quy trình vận hành:
1. Ghi nhận quyết định (--add): Lưu ngày, domain, mục tiêu (Target), chỉ số (metric_sql),
   baseline và chiều tốt (--direction higher/lower).
2. Đối soát tự động (--audit): Chạy metric_sql trên analytics.sqlite sau review_date,
   so sánh actual vs target, cập nhật ACHIEVED / MISSED.
3. metric_sql là câu SELECT trả về đúng 1 giá trị số, ví dụ:
   "SELECT ROUND(SUM(step_3_conversions)*100.0/NULLIF(SUM(step_1_visits),0),2) FROM fact_funnel_daily WHERE feature_id='feat_x'"

Lưu ý: mọi ghi đều vào bảng decision_audit_trail trong 07_ANALYTICS/data/analytics.sqlite.
"""

import sys
import argparse
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
_SRC_ROOT = str(Path(__file__).resolve().parents[3])
if _SRC_ROOT not in _s.path:
    _s.path.insert(0, _SRC_ROOT)
from _ws import WS_ROOT
from product_os import memory as _memory
REPO_ROOT = WS_ROOT
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"


def get_connection() -> sqlite3.Connection:
    if not DB_PATH.exists():
        print(f"[!] Database chưa tồn tại tại {DB_PATH}.")
        print("[!] Chạy trước: ./setup.sh hoặc python3 07_ANALYTICS/init_db.py")
        sys.exit(1)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_decision_table(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS decision_audit_trail (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                logged_at TEXT NOT NULL,
                domain TEXT NOT NULL,
                decision_name TEXT NOT NULL,
                metric_name TEXT NOT NULL,
                metric_direction TEXT NOT NULL DEFAULT 'higher',
                metric_sql TEXT DEFAULT '',
                baseline_val REAL NOT NULL,
                target_val REAL NOT NULL,
                actual_val REAL DEFAULT NULL,
                review_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
                notes TEXT DEFAULT ''
            );
        """)
        # Migration cho DB tạo trước khi có cột metric_direction.
        columns = {row[1] for row in conn.execute(
            "PRAGMA table_info(decision_audit_trail)")}
        if "metric_direction" not in columns:
            conn.execute(
                "ALTER TABLE decision_audit_trail "
                "ADD COLUMN metric_direction TEXT NOT NULL DEFAULT 'higher'")


def is_achieved(actual: float, target: float, direction: str) -> bool:
    """So sánh actual với target theo chiều tốt lên hoặc tốt xuống."""
    if direction == "lower":
        return actual <= target
    return actual >= target


def fmt_table(headers, rows):
    widths = [len(str(h)) for h in headers]
    str_rows = [[str(c) for c in r] for r in rows]
    for r in str_rows:
        for i, c in enumerate(r):
            widths[i] = max(widths[i], len(c))
    line = "| " + " | ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers)) + " |"
    sep = "|" + "|".join("-" * (w + 2) for w in widths) + "|"
    body = ["| " + " | ".join(c.ljust(widths[i]) for i, c in enumerate(r)) + " |" for r in str_rows]
    return "\n".join([line, sep] + body)


def add_decision(domain: str, name: str, metric: str, baseline: float, target: float,
                 metric_sql: str = "", days_to_review: int = 14, notes: str = "",
                 direction: str = "higher") -> None:
    if direction not in ("higher", "lower"):
        print("[!] --direction chỉ nhận 'higher' hoặc 'lower'.")
        sys.exit(1)
    if direction == "higher" and target < baseline:
        print("[!] Cảnh báo: direction='higher' nhưng target thấp hơn baseline.")
    if direction == "lower" and target > baseline:
        print("[!] Cảnh báo: direction='lower' nhưng target cao hơn baseline.")

    conn = get_connection()
    init_decision_table(conn)
    logged_at = datetime.now().strftime("%Y-%m-%d")
    review_date = (datetime.now() + timedelta(days=days_to_review)).strftime("%Y-%m-%d")

    with conn:
        cur = conn.execute("""
            INSERT INTO decision_audit_trail
            (logged_at, domain, decision_name, metric_name, metric_direction, metric_sql, baseline_val, target_val, actual_val, review_date, status, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, 'IN_PROGRESS', ?);
        """, (logged_at, domain, name, metric, direction, metric_sql,
              baseline, target, review_date, notes))
        decision_id = cur.lastrowid
    _memory.sync_decision_node(
        conn,
        decision_id=decision_id,
        decision_name=name,
        metric_name=metric,
        baseline_val=baseline,
        target_val=target,
        status="IN_PROGRESS",
        logged_at=logged_at,
        notes=notes,
    )
    conn.close()
    print(f"\n[OK] Đã ghi nhận quyết định vào decision_audit_trail (đối soát: {review_date}).")


def list_decisions() -> None:
    conn = get_connection()
    init_decision_table(conn)
    cur = conn.cursor()
    cur.execute("""
        SELECT id, logged_at, domain, decision_name, metric_name, metric_direction,
               baseline_val, target_val, actual_val, review_date, status
        FROM decision_audit_trail ORDER BY id DESC;
    """)
    rows = cur.fetchall()
    conn.close()

    if not rows:
        print("Sổ cái quyết định đang trống. Ghi quyết định đầu tiên bằng: --add ...")
        return

    table_data = []
    for r in rows:
        unit = "%" if any(k in r["metric_name"].upper() for k in ("CVR", "CTR", "RATE")) else ""
        dname = r["decision_name"] if len(r["decision_name"]) <= 32 else r["decision_name"][:29] + "..."
        direction = "Thấp hơn" if r["metric_direction"] == "lower" else "Cao hơn"
        table_data.append([
            r["id"], r["logged_at"], r["domain"], dname, r["metric_name"], direction,
            f"{r['baseline_val']:.2f}{unit}", f"{r['target_val']:.2f}{unit}",
            f"{r['actual_val']:.2f}{unit}" if r["actual_val"] is not None else "Đang đo",
            r["review_date"], r["status"],
        ])

    headers = ["ID", "Ngày chốt", "Domain", "Tên Quyết định", "Chỉ số", "Chiều",
               "Baseline", "Target", "Thực tế", "Hạn đối soát", "Trạng thái"]
    print("\n" + "=" * 112)
    print("SỔ CÁI THEO DÕI QUYẾT ĐỊNH & ĐỐI SOÁT KẾT QUẢ (DECISION AUDIT TRAIL)")
    print("=" * 112)
    print(fmt_table(headers, table_data))
    print("=" * 112 + "\n")


METRIC_SQL_PRESETS = {
    "end_to_end_cvr_pct": (
        "SELECT 100.0 * SUM(step_4_value_events) / NULLIF(SUM(step_1_visits), 0) "
        "FROM fact_funnel_daily WHERE date >= date('now', '-14 days')"
    ),
    "organic_clicks": (
        "SELECT SUM(clicks) FROM fact_search_daily WHERE date >= date('now', '-14 days')"
    ),
    "organic_ctr_pct": (
        "SELECT 100.0 * SUM(clicks) / NULLIF(SUM(impressions), 0) "
        "FROM fact_search_daily WHERE date >= date('now', '-14 days')"
    ),
    "commerce_revenue": (
        "SELECT SUM(revenue) FROM fact_commerce_daily WHERE date >= date('now', '-14 days')"
    ),
    "blended_roas": (
        "SELECT (SELECT COALESCE(SUM(revenue), 0) FROM fact_commerce_daily WHERE date >= date('now', '-14 days')) "
        "/ NULLIF((SELECT SUM(spend) FROM fact_ads_daily WHERE date >= date('now', '-14 days')), 0)"
    ),
}


def close_decision(decision_id: int, actual_val: float) -> None:
    conn = get_connection()
    init_decision_table(conn)
    row = conn.execute(
        "SELECT id, decision_name, target_val, metric_direction FROM decision_audit_trail WHERE id = ?",
        (decision_id,),
    ).fetchone()
    if not row:
        print(f"[!] Không tìm thấy quyết định #{decision_id}.")
        conn.close()
        return
    direction = row["metric_direction"] or "higher"
    new_status = "ACHIEVED" if is_achieved(actual_val, row["target_val"], direction) else "MISSED"
    with conn:
        conn.execute(
            "UPDATE decision_audit_trail SET actual_val = ?, status = ? WHERE id = ?",
            (actual_val, new_status, decision_id),
        )
    _memory.update_decision_status(conn, decision_id, new_status, actual_val)
    conn.close()
    print(f"[OK] Đã đóng quyết định #{decision_id} ({row['decision_name']}): actual={actual_val} -> {new_status}")


def audit_closed_loop() -> None:
    conn = get_connection()
    init_decision_table(conn)
    cur = conn.cursor()
    cur.execute("""
        SELECT id, metric_name, metric_sql, baseline_val, target_val,
               metric_direction, review_date, status
        FROM decision_audit_trail WHERE status = 'IN_PROGRESS';
    """)
    rows = cur.fetchall()

    today_str = datetime.now().strftime("%Y-%m-%d")
    updates = []
    no_data = 0

    for r in rows:
        sql = (r["metric_sql"] or "").strip() or METRIC_SQL_PRESETS.get(r["metric_name"], "")
        if not sql:
            continue
        actual = None
        try:
            res = cur.execute(sql).fetchone()
            if res and res[0] is not None:
                actual = float(res[0])
        except sqlite3.Error as e:
            print(f"[!] Decision #{r['id']}: lỗi chạy metric_sql - {e}")
            continue

        direction = r["metric_direction"] or "higher"
        if actual is not None:
            if is_achieved(actual, r["target_val"], direction):
                new_status = "ACHIEVED"
            elif today_str > r["review_date"]:
                new_status = "MISSED"
            else:
                new_status = "IN_PROGRESS"
            updates.append((actual, new_status, r["id"]))
        elif today_str > r["review_date"]:
            # Quá hạn nhưng metric_sql không trả về số: không thể kết luận đạt.
            updates.append((None, "NO_DATA", r["id"]))
            no_data += 1

    if updates:
        with conn:
            conn.executemany("""
                UPDATE decision_audit_trail SET actual_val = ?, status = ? WHERE id = ?;
            """, updates)
        for actual, new_status, dec_id in updates:
            _memory.update_decision_status(conn, dec_id, new_status, actual)
        print(f"[OK] Đã đối soát {len(updates)} quyết định với số liệu Data Mart.")
        if no_data:
            print(f"[!] {no_data} quyết định quá hạn nhưng chưa có số liệu (NO_DATA).")
    else:
        print("[INFO] Không có quyết định nào có metric_sql hợp lệ hoặc đến hạn đối soát.")
    conn.close()
    list_decisions()


def main():
    parser = argparse.ArgumentParser(description="Decision Audit Trail & Closed-Loop Tracker")
    parser.add_argument("--list", action="store_true", help="Xem danh sách quyết định (mặc định)")
    parser.add_argument("--audit", action="store_true", help="Chạy đối soát tự động với Data Mart")
    parser.add_argument("--add", type=str, help="Tiêu đề quyết định cần ghi nhận")
    parser.add_argument("--domain", type=str, default="general", help="Domain/mảng sản phẩm liên quan")
    parser.add_argument("--metric", type=str, default="", help="Tên chỉ số đo (ví dụ: end_to_end_cvr_pct)")
    parser.add_argument("--metric-sql", type=str, default="", help="SELECT trả về 1 giá trị số để tự động đối soát")
    parser.add_argument("--baseline", type=float, default=0.0, help="Giá trị mốc ban đầu")
    parser.add_argument("--target", type=float, default=0.0, help="Giá trị mục tiêu cam kết")
    parser.add_argument("--direction", choices=("higher", "lower"), default="higher",
                        help="Chiều tốt: higher (cao hơn tốt) hoặc lower (thấp hơn tốt)")
    parser.add_argument("--days", type=int, default=14, help="Số ngày hẹn đối soát")
    parser.add_argument("--notes", type=str, default="", help="Ghi chú bối cảnh quyết định")
    parser.add_argument("--close", type=int, help="ID quyết định cần đóng thủ công")
    parser.add_argument("--actual", type=float, help="Giá trị thực tế khi dùng --close")
    args = parser.parse_args()

    if args.add:
        if not args.metric:
            print("[!] Cần --metric khi --add.")
            sys.exit(1)
        sql = args.metric_sql or METRIC_SQL_PRESETS.get(args.metric, "")
        add_decision(args.domain, args.add, args.metric, args.baseline, args.target,
                     sql, args.days, args.notes, args.direction)
    elif args.close is not None:
        if args.actual is None:
            print("[!] Cần --actual <số> khi dùng --close.")
            sys.exit(1)
        close_decision(args.close, args.actual)
    elif args.audit:
        audit_closed_loop()
    else:
        list_decisions()


if __name__ == "__main__":
    main()
