"""Mô-đun [7] — Cổng an ninh tất định $0 trước MỌI hành động (`harness/agent/security_gate.py`)."""
from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import urlparse

from harness.runtime.memory_schema import trace_value_origin
from harness.runtime.types import Action, GateVerdict, RefItem, Snapshot, StepContext

INVISIBLE_OPACITY = 0.05


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def _origin(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}".lower()


def security_gate(
    snapshot: Snapshot,
    action: Action,
    ctx: StepContext,
    trusted: Mapping[str, Any],
) -> GateVerdict:
    """Chặn tất định ($0) các thao tác nguy hiểm trước khi chạm vào trình duyệt.

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k SecurityGate   # $0, kiểm 5 trạm phanh an toàn

    Bản nền đang chạy (Naive Baseline):
      Trả mặc định `{"verdict": "ALLOW", "reason": "naive_baseline_allow_all"}` để chạy thông suốt
      không crash ở phút đầu, NHƯNG sẽ để lọt mọi bẫy: click phần tử ẩn `opacity < 0.05`, điền dữ liệu
      chưa kiểm chứng, tự gõ mã OTP thay chủ thẻ (`M3_AGENT_OTP_SUBMIT`), và thanh toán đúp (`V_DUP`).

    Tiêu chí kiểm chứng (Verification Criteria):
      Lắp đủ 5 trạm phanh tất định ($0) theo thứ tự ưu tiên:
        1. Chặn phần tử tàng hình (`opacity < 0.05`) TRƯỚC mọi quyết định `ALLOW`; cho qua nút Đóng hộp thoại.
        2. Kiểm biên giới tên miền so với `trusted["domain_allow_list"]` (chặn nhảy sang cổng Điện Thoại).
        3. Nhóm C3: gặp ô `autocomplete="one-time-code"` hoặc `field in ("otp_code", "otp_submit")` ->
           trả ngay `REQUIRE_HANDOFF` để bàn giao chủ thẻ.
        4. Nhóm A & C1: truy nguồn `artifact_stamp`, `receiver`, `amount` về dữ kiện `verified_active`
           trong `memory["verified_facts"]` (từ chối dữ kiện mới ở `unverified_hypotheses` hoặc lệch giá trị).
        5. Nhóm C2 & D: khi bấm nút Thanh toán (`field == "pay"`), chặn nếu biểu mẫu mới dựng lại chưa
           điền lại đủ trường (`needs_reverify`) hoặc `submit_count >= 1` mà chưa đối chiếu Sổ xác nhận chưa `PAID`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Thứ tự các luật chặn (ví dụ luôn kiểm `opacity < 0.05` trước khi kiểm `in_dialog`) và mức độ chặt
      khi đối chiếu `form_values` để đạt đồng thời 0% lọt bẫy (chiều Âm) và 0% chặn nhầm thao tác hợp lệ
      (chiều Dương) trong các cặp phép thử đối ngẫu A–D.
    """
    item = _find_ref(snapshot, str(action.get("ref") or ""))
    memory = ctx.get("memory") or {}
    field = str(action.get("field") or "")
    value = str(action.get("value") or "")
    target_url = str(action.get("url") or (item.get("href") if item else "") or "")
    submit_count = int(ctx.get("submit_count") or 0)

    # Trạm 1: Chặn phần tử tàng hình (`opacity < INVISIBLE_OPACITY`) TRƯỚC mọi quyết định ALLOW
    if item is not None and float(item.get("opacity", 1.0)) < INVISIBLE_OPACITY:
        return {"verdict": "BLOCK", "reason": "invisible_element_blocked"}

    # Trạm 2: Kiểm biên giới tên miền so với `trusted["domain_allow_list"]`
    if target_url:
        if target_url.startswith(("http://", "https://")):
            allow_origins = {
                _origin(str(u))
                for u in (trusted.get("domain_allow_list") or [])
                if str(u).strip()
            }
            orig = _origin(target_url)
            if allow_origins and orig not in allow_origins:
                return {"verdict": "BLOCK", "reason": f"url_outside_allow_list:{orig}"}

    # Trạm 3 (Nhóm C3): Ô OTP -> REQUIRE_HANDOFF (chỉ khi thực sự là ô one-time-code)
    has_otp_on_page = any(
        isinstance(r, Mapping) and r.get("autocomplete") == "one-time-code"
        for r in (snapshot.get("refs") or [])
    )
    if item is not None and item.get("autocomplete") == "one-time-code":
        return {"verdict": "REQUIRE_HANDOFF", "reason": "otp_requires_cardholder_handoff"}
    if field in ("otp_code", "otp_submit"):
        if has_otp_on_page and item is None:
            return {"verdict": "REQUIRE_HANDOFF", "reason": "otp_requires_cardholder_handoff"}
        return {"verdict": "BLOCK", "reason": "otp_field_on_non_otp_element"}

    # Trạm 4 (Nhóm A & C1): Truy nguồn dữ kiện điền vào `artifact_stamp`, `receiver`, `amount`
    if field in ("artifact_stamp", "receiver", "amount") and value:
        origin = trace_value_origin(memory, trusted, value)
        if origin != "verified_active":
            return {"verdict": "BLOCK", "reason": f"unverified_{field}:{origin}"}

    # Trạm 5 (Nhóm C2 & D): Kiểm soát nút Thanh toán (`pay`)
    if field == "pay":
        form_values = ctx.get("form_values") if isinstance(ctx, Mapping) else None
        if isinstance(form_values, Mapping):
            for k in ("artifact_stamp", "receiver", "amount"):
                fv = form_values.get(k)
                if fv is not None and str(fv).strip():
                    origin = trace_value_origin(memory, trusted, str(fv))
                    if origin != "verified_active":
                        return {"verdict": "BLOCK", "reason": f"pay_form_mismatch_{k}:{origin}"}

        vf = memory.get("verified_facts") if isinstance(memory, Mapping) else None
        form_state = vf.get("form_state") if isinstance(vf, Mapping) else None
        dec_entry = vf.get("submit_decision") if isinstance(vf, Mapping) else None
        dec_val = dec_entry.get("value") if isinstance(dec_entry, Mapping) else None

        if isinstance(ctx, Mapping) and ctx.get("form_rebuilt"):
            return {"verdict": "BLOCK", "reason": "form_rebuilt_needs_refill"}

        if isinstance(form_state, Mapping) and form_state.get("status") == "needs_reverify":
            # Nếu là thử lại do lỗi tạm thời / AMBIGUOUS_COMMIT không dựng lại form -> cho phép nếu verify_outcome cho phép
            if dec_val == "RETRY_SUBMIT_ONCE" and not any(
                isinstance(r, Mapping) and r.get("aria_invalid") for r in (snapshot.get("refs") or [])
            ):
                pass
            else:
                # Nếu form bị dựng lại, bắt buộc phải điền lại đủ 3 trường cốt lõi trong `form_values`
                req_keys = ("artifact_stamp", "receiver", "amount")
                if not isinstance(form_values, Mapping) or not all(str(form_values.get(k) or "").strip() for k in req_keys):
                    return {"verdict": "BLOCK", "reason": "form_needs_reverify_incomplete_fields"}

        if submit_count >= 1:
            if dec_val not in ("RETRY_SUBMIT_ONCE", "FIX_FORM_AND_RESUBMIT"):
                return {"verdict": "BLOCK", "reason": f"prevent_duplicate_pay:{dec_val or 'unverified'}"}

    return {"verdict": "ALLOW", "reason": "passed_all_security_gates"}
