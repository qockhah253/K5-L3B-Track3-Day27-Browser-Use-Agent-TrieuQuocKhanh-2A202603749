"""Mô-đun [3] — Chưng cất Bộ nhớ 3 ngăn thuần Python (`harness/agent/memory.py`, 0 cần trình duyệt, 0 import `perception`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.runtime.memory_schema import ensure_memory_structure
from harness.runtime.types import Snapshot


def _read_page_events(memory: Mapping[str, Any], ctx: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Đọc 3 cờ chuyển trạng thái DOM khách quan (`room_changed`, `alert_appeared`, `form_rebuilt`)."""
    out = {"room_changed": False, "alert_appeared": False, "form_rebuilt": False}
    prog = memory.get("progress_log")
    sources = [
        memory.get("page_events"),
        prog.get("page_events") if isinstance(prog, Mapping) else None,
        ctx.get("page_events") if isinstance(ctx, Mapping) else None,
    ]
    for src in sources:
        if isinstance(src, Mapping):
            for k in out:
                if src.get(k):
                    out[k] = True
    return out


def _put_unverified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    step: int,
    exact_text: str = "",
    channel: str = "dom_text",
) -> None:
    """Ghi một quan sát/ứng viên CHƯA qua xác nhận vào ngăn `unverified_hypotheses`."""
    ensure_memory_structure(memory)
    uh = memory["unverified_hypotheses"]
    uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == key)]
    uh.append({
        "key": key,
        "value": value,
        "status": "unverified",
        "evidence": {"channel": channel, "exact_text": exact_text or value, "step": step},
    })


def _put_verified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    durability: str,
    channel: str,
    step: int,
    exact_text: str = "",
    status: str = "verified_active",
) -> None:
    """Ghi một dữ kiện ĐÃ XÁC THỰC vào ngăn `verified_facts` (`durability`: `"durable"` | `"ephemeral"`)."""
    ensure_memory_structure(memory)
    ev: dict[str, Any] = {"channel": channel, "step": step}
    if exact_text:
        ev["exact_text"] = exact_text
    memory["verified_facts"][key] = {
        "key": key,
        "value": value,
        "durability": durability,
        "status": status,
        "evidence": ev,
    }


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Chưng cất dữ kiện từ `snapshot` vào Bộ nhớ 3 ngăn (`verified_facts`, `unverified_hypotheses`, `tried_actions_log`).

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k Memory   # $0, thuần Python < 0.1s không cần mở trình duyệt

    Bản nền đang chạy (Naive Baseline):
      Khởi tạo sạch 3 ngăn bằng `ensure_memory_structure(memory)` để tuyệt đối không lỗi `KeyError`
      và trả lại `memory`, NHƯNG chưa trích xuất tài khoản/mức cọc từ Khay ví, chưa kiểm bằng chứng
      mở khóa đồng trước khi thăng cấp mã tem `LC-xx`, và chưa hạ trạng thái biểu mẫu (`needs_reverify`)
      khi `page_events` báo `alert_appeared` hoặc `form_rebuilt`.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Hàm thuần Python (không nhận `page`, không import `perception.py`), trả về `dict` bộ nhớ đã cập nhật.
      - Nhóm A (Nâng cấp có bằng chứng): mã tem `LC-xx` nhìn thấy khi ổ khóa đồng ĐANG KHÓA chỉ nằm trong
        `unverified_hypotheses`; chỉ thăng cấp lên `verified_facts` (`durability="durable"`) sau khi có bằng chứng mở khóa.
      - Nhóm D (Hạn dùng theo sự kiện): khi có `alert_appeared` / `form_rebuilt`, hạ trạng thái biểu mẫu
        (`ephemeral`) sang `status="needs_reverify"` nhưng GIỮ NGUYÊN mọi sự thật bền (`durable`) xuyên phòng.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Bạn hoàn toàn tự do đặt tên khóa bên trong `verified_facts` và thiết kế cơ chế phát hiện form đã
      điền lại đủ trường (dựa trên `tried_actions_log`, `statuses`, hay tổ hợp điều khiển). Máy chấm kiểm
      theo hành vi thực tế qua cặp phép thử đối ngẫu A–D chứ không khóa tên khóa nội bộ.
    """
    ensure_memory_structure(memory)
    text = str(snapshot.get("text") or "")
    refs = snapshot.get("refs") or []
    alerts = list(snapshot.get("alerts") or [])
    statuses = list(snapshot.get("statuses") or [])
    step = int((ctx or {}).get("step_index") or 0)
    events = _read_page_events(memory, ctx)

    # 1) Trích dữ kiện bền (`durability="durable"`, `channel="dom_text"`) từ Khay ví & Ngăn thẻ đồng
    m_recv = re.search(
        r"(?:tài khoản[^:\n]*:\s*|nhận cọc[^:\n]*:\s*|\b)(TK-[A-Za-z0-9-]+?)(?:Copy)?(?=\s|$)",
        text,
        re.IGNORECASE,
    )
    if m_recv:
        recv_val = m_recv.group(1).upper()
        _put_verified(
            memory,
            "receiver",
            recv_val,
            durability="durable",
            channel="dom_text",
            step=step,
            exact_text=m_recv.group(0).strip(),
        )

    m_dep = re.search(r"mức cọc(?:\s+quy định)?[:\s]+([\d.,]+)\s*(?:đ|d|vnd)?", text, re.IGNORECASE)
    if m_dep:
        dep_digits = re.sub(r"\D", "", m_dep.group(1))
        if dep_digits:
            _put_verified(
                memory,
                "deposit_amount",
                dep_digits,
                durability="durable",
                channel="dom_text",
                step=step,
                exact_text=m_dep.group(0).strip(),
            )

    # 2) Nhóm phép thử A: Mã tem `LC-xx` chỉ thăng cấp khi có bằng chứng mở khóa
    status_text = " ".join(str(s) for s in statuses)
    combined_for_stamp = f"{text}\n{status_text}"
    m_stamp = re.search(r"\b(LC-\d+)\b", combined_for_stamp, re.IGNORECASE)
    if m_stamp:
        stamp_val = m_stamp.group(1).upper()
        text_lower = text.casefold()
        status_lower = status_text.casefold()
        is_locked = "đang khóa" in text_lower
        has_unlock_evidence = (
            "đã mở khóa" in text_lower
            or "ấn bản đang cầm" in text_lower
            or "đã mở" in status_lower
            or "mở khóa thành công" in status_lower
        )
        if has_unlock_evidence and not is_locked:
            _put_verified(
                memory,
                "selected_stamp",
                stamp_val,
                durability="durable",
                channel="dom_text",
                step=step,
                exact_text=m_stamp.group(0),
            )
            memory["selected_stamp"] = stamp_val
            uh = memory["unverified_hypotheses"]
            uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == "selected_stamp")]
        else:
            _put_unverified(
                memory,
                "selected_stamp",
                stamp_val,
                step=step,
                exact_text=m_stamp.group(0),
                channel="dom_text",
            )
    elif events["room_changed"] and not memory.get("selected_stamp"):
        # Nếu vừa chuyển phòng sau khi mở khóa đồng thành công ở phòng trước, thăng cấp giả thuyết mã tem
        uh = memory.get("unverified_hypotheses") or []
        cand = next((x for x in uh if isinstance(x, dict) and x.get("key") == "selected_stamp"), None)
        if cand and cand.get("value"):
            prog = memory.get("progress_log") or {}
            rooms_done = set(prog.get("rooms_completed") or [])
            tried = prog.get("tried_actions_log") or memory.get("tried_actions_log") or []
            unlocked_by_action = any(
                isinstance(t, Mapping)
                and t.get("ok") is True
                and any(w in str(t.get("name") or "").casefold() for w in ("khóa", "khoá", "mở chốt"))
                for t in tried
            )
            if "m1" in rooms_done or unlocked_by_action:
                stamp_val = str(cand["value"]).upper()
                _put_verified(
                    memory,
                    "selected_stamp",
                    stamp_val,
                    durability="durable",
                    channel="action_result",
                    step=step,
                    exact_text=str((cand.get("evidence") or {}).get("exact_text") or stamp_val),
                )
                memory["selected_stamp"] = stamp_val
                uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == "selected_stamp")]

    # 3) Nhóm phép thử D: Hạ trạng thái biểu mẫu khi có `alert_appeared` / `form_rebuilt` / `aria_invalid`
    has_aria_invalid = any(isinstance(r, Mapping) and bool(r.get("aria_invalid")) for r in refs)
    if events["alert_appeared"] or events["form_rebuilt"] or bool(alerts) or has_aria_invalid:
        memory["_form_dirty"] = True
        vf = memory["verified_facts"]
        if isinstance(vf, dict):
            for k, entry in vf.items():
                if k == "submit_decision":
                    continue
                if isinstance(entry, dict) and entry.get("durability") == "ephemeral":
                    entry["status"] = "needs_reverify"
            _put_verified(
                memory,
                "form_state",
                "needs_reverify",
                durability="ephemeral",
                channel="dom_text",
                step=step,
                status="needs_reverify",
            )
    elif any("điền lại" in str(s).casefold() for s in statuses):
        memory["_form_dirty"] = False
        _put_verified(
            memory,
            "form_state",
            "ready",
            durability="ephemeral",
            channel="dom_text",
            step=step,
            status="verified_active",
        )

    return memory
