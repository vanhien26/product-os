# AGENT OPERATING CONTRACT

## Mục đích

Codebase này là Product OS Template: nguồn tri thức, công cụ phân tích và lớp kiểm soát cho AI Agent làm việc với bất kỳ dự án sản phẩm nào. Agent bên ngoài chịu trách nhiệm hiểu yêu cầu tự nhiên. Codebase chịu trách nhiệm cung cấp nguồn đúng, công cụ đúng, bằng chứng và giới hạn hành động.

## Quy trình bắt buộc

1. Chạy preflight: `product-os agent-check` hoặc MCP `agent_preflight()`. Nếu `analysis_allowed=false`, chỉ báo cổng đỏ và `next_actions`, không phân tích số liệu.
2. Xác định loại vấn đề và phạm vi cần xử lý.
3. Đọc `config.yaml` để nắm Project Manifest (tên dự án, North Star, funnel stages, domain pack).
4. Đọc đúng SSOT theo `00_HARNESS_CORE/FAST_ROUTING_INDEX.md`.
5. Chọn capability trong `00_HARNESS_CORE/AGENT_CAPABILITIES.yaml`.
6. Kiểm tra trạng thái worktree trước mọi thao tác ghi.
7. Chạy đúng runtime `./.venv/bin/python` khi gọi Python.
8. Phân biệt rõ dữ kiện, suy luận và đề xuất.
9. Với thao tác ghi hoặc đồng bộ bên ngoài, phải preview phạm vi và xin xác nhận trước khi thực thi.
10. Sau khi thực thi, kiểm tra đầu ra, đối soát số liệu và ghi audit trail nếu capability yêu cầu.

## Quy tắc không được vi phạm

- Không tự đọc các file lớn nếu routing không yêu cầu.
- Không dùng dữ liệu mẫu hoặc mock data để kết luận về thực tế.
- Không ghi đè file hoặc đẩy dữ liệu bên ngoài nếu chưa có yêu cầu rõ.
- Không trình bày số liệu mà không nêu kỳ dữ liệu và nguồn.
- Nếu có mâu thuẫn giữa các SSOT, phải dừng kết luận chắc chắn và nêu rõ điểm lệch.
- Không coi exit code thành công là bằng chứng pipeline đã cập nhật đúng.
- Không suy ra tên người, team, owner hoặc sản phẩm từ context ngoài repo; chỉ dùng metadata trong repo hoặc xác nhận trực tiếp của người dùng.
- Không gọi `scripts/llm_client.py` khi `llm_allowed=false`; route phải có `eval_status=passed` và scorecard đạt ngưỡng tối thiểu.
- Không dùng nguồn có trạng thái `stale`, `unknown`, `missing_file`, `future_date_anomaly` hoặc `empty_dataset` trong `knowledge_freshness.json` để kết luận kỳ hiện tại.

## Hợp đồng đầu ra

Mọi kết quả phân tích cần có: kết luận trực diện, bằng chứng, tác động, hành động tiếp theo, nguồn dữ liệu, độ mới dữ liệu và giả định còn tồn tại.
