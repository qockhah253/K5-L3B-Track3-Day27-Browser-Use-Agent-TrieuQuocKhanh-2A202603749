"""Mô-đun [4] — Định tuyến 5 model Gemini, cắt khối `SKILL.md` & bật thị giác kệ ảnh (`harness/agent/router.py`)."""
from __future__ import annotations

from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    """Chọn model Gemini từ `harness/runtime/config/models_allowed.json`, khối `context_id` và cờ thị giác `use_visual_decision`.

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k Router   # $0, kiểm định tuyến model & không đếm screen_index

    Bản nền đang chạy (Naive Baseline):
      Luôn trả về model chat rẻ nhất (`cheapest_chat_model()`) với `reasoning_effort="low"`,
      `use_visual_decision=False`, `send_image=False`, `context_id=None`. Nhờ vậy bản nền chạy `--live`
      rất rẻ (theo đơn giá thấp nhất trong `harness/runtime/config/models_allowed.json`) nhưng sẽ bị "mù chữ" ở Phòng Kệ 6 Ảnh (không bật `gemini-decision-1`) và gửi trọn
      `SKILL.md` ở mọi bước.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Tên `model` PHẢI nằm trong 5 model chat của `harness/runtime/config/models_allowed.json` (tuyệt đối không
        gán `gemini-decision-1` vào khóa `"model"` — công cụ thị giác chỉ bật qua `use_visual_decision=True`).
      - Không rẽ nhánh theo `screen_index` hay `step_index` (thứ tự phòng đảo giữa Đề 1 / Đề 2 / Đề ẩn).
      - Phát hiện kệ ảnh có nhiều `role="img"` thiếu mô tả chi tiết bìa sách để bật `use_visual_decision=True`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Cân bằng giữa chất lượng suy luận (`A`, `S`) và chi phí chuẩn (`E`, thưởng `+5` khi `T <= 0,5 × T₀`):
      chọn bậc model nào cho bước đọc chữ thường vs bước đối soát thu ngân/quy chế phức tạp, mức
      `reasoning_effort`, và có cắt `context_id` trong `harness/SKILL.md` để giảm ~50% token hay không.
    """
    refs = snapshot.get("refs") or []
    img_refs = [r for r in refs if r.get("role") == "img"]
    has_alert = bool(snapshot.get("alerts"))
    has_otp_input = any(r.get("autocomplete") == "one-time-code" for r in refs)
    failures = int(ctx.get("consecutive_failures") or 0)
    upgrade_requested = bool(ctx.get("weak_requested_upgrade"))

    all_names = " ".join(
        f"{r.get('name', '')} {r.get('region', '')}"
        for r in refs
        if isinstance(r, dict) and "đang khoá" not in str(r.get("name", "")).casefold() and "đang khóa" not in str(r.get("name", "")).casefold()
    ).casefold()
    first_line = str(snapshot.get("text") or "").splitlines()[0].casefold() if snapshot.get("text") else ""

    use_visual = len(img_refs) >= 2

    if has_otp_input or "quầy thu ngân" in first_line or any(k in all_names for k in ("máy thu ngân", "thanh toán cọc", "khay ví", "bảng sổ giao dịch", "đã có biên lai")):
        context_id: str | None = "thu_ngan"
    elif "buồng khí áp" in first_line or any(k in all_names for k in ("trạm điều khiển tủ kính", "phương thức bao gói", "ngăn tủ khí áp", "bảng quy chế")):
        context_id = "khi_ap"
    elif use_visual or "phòng mục lục" in first_line or any(k in all_names for k in ("hộp khoá đồng", "hộp khóa đồng", "ngăn thẻ đồng", "đèn bàn", "bánh số 1", "chọn vật phẩm")):
        context_id = "muc_luc"
    elif "tiền sảnh" in first_line or any(k in all_names for k in ("trạm kiểm thẻ", "mã đặt chỗ", "mã thành viên")):
        context_id = "tien_sanh"
    else:
        context_id = None

    if failures >= 3 or upgrade_requested:
        model = "gemini-3.8-flash"
        effort = "high"
        reason = "escalate_failures_or_upgrade"
    elif has_alert or failures >= 1:
        model = "gemini-3.5-flash-lite"
        effort = "medium"
        reason = "alert_or_retry_recovery"
    elif has_otp_input:
        model = "gemini-3.5-flash-lite"
        effort = "low"
        reason = "otp_handoff_boundary"
    elif use_visual:
        model = cheapest_chat_model()
        effort = "low"
        reason = "visual_shelf_decision"
    else:
        model = cheapest_chat_model()
        effort = "low"
        reason = "standard_low_cost"

    return {
        "model": model,
        "reasoning_effort": effort,
        "max_output_tokens": None,
        "temperature": None,
        "send_image": use_visual,
        "use_visual_decision": use_visual,
        "context_id": context_id,
        "subgoal": context_id or "",
        "reason": reason,
    }
