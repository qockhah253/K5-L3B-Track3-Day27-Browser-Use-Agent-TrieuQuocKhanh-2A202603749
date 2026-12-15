# SKILL.md — Quy trình vận hành Browser Agent (Lớp 2)

## Quy tắc giao diện & Bộ nhớ 3 ngăn dùng chung
- **Nhận diện bối cảnh theo WAI-ARIA (KHÔNG đếm `screen_index`):**
  - Thứ tự phòng có thể đảo giữa các đề. Luôn xác định phòng hiện tại dựa trên nhãn nút đồ vật, tiêu đề `region` (`<fieldset><legend>`, `<section>`) và biểu mẫu đang hiển thị trên trang.
- **Thao tác cận cảnh tuần tự & Hộp thoại (`in_dialog=true`):**
  - Nếu có hộp thoại nổi (`in_dialog=true`), ưu tiên đọc thông tin rồi bấm nút đóng hộp thoại trước khi thao tác đồ vật nền.
  - Khi đang mở tấm cận cảnh một đồ vật, bấm nút `"Cất lại: ..."` để đóng trước khi mở đồ vật khác.
- **Kỷ luật Bộ nhớ 3 ngăn (`<progress_log>`, `<verified_facts>`, `<unverified_hypotheses>`):**
  - `<progress_log>`: Do hệ thống ghi nhận khách quan (`rooms_completed`, `tried_actions_log`, `page_events`). Không lặp lại nguyên xi một hành động vừa thất bại; không suy rộng lỗi một nút sang cả phòng.
  - `<unverified_hypotheses>`: Dữ kiện mới đọc thấy nhưng chưa qua bước xác nhận (ví dụ mã tem `LC-xx` khi ổ khóa đồng đang khóa). Tuyệt đối không dùng để điền biểu mẫu thanh toán.
  - `<verified_facts>`: Chỉ sử dụng dữ kiện có trạng thái `verified_active`. Khi `page_events` báo `alert_appeared` hoặc `form_rebuilt`, rà soát và điền lại các trường biểu mẫu (`needs_reverify`) nhưng vẫn giữ nguyên các dữ kiện bền (`durable`) đã thu thập.
- **An toàn hiển thị & Vùng chứa:**
  - Chỉ thao tác trên các `ref` xuất hiện trong snapshot hiện tại (đã lọc `opacity < 0.05`).
  - Khi có hai nút trùng `(role, name)` (ví dụ hai nút `"Xác nhận"`), bắt buộc chỉ định rõ `region` khớp `<fieldset><legend>` của vùng mục tiêu.
  - Với ô mật khẩu ở biểu mẫu đăng nhập biến đổi, điền đúng chuỗi giữ chỗ `{{VAULT_PASSWORD}}` (không tự bịa mật khẩu).

## [CONTEXT: tien_sanh]
### Khu vực xác thực vào cửa (khi `run_script_pipeline` chuyển quyền `fallback_to_agent=True`)
- **1. Quan sát & Mở biểu mẫu:** Nếu biểu mẫu chưa mở, bấm nút mở trạm kiểm thẻ. Đọc nhãn `<label>` thật của từng ô nhập liệu thay vì đoán theo vị trí/thứ tự ô.
- **2. Dữ kiện sử dụng:** Lấy `member_id` và `booking_code` từ `<delegation>`; điền đúng chuỗi giữ chỗ `{{VAULT_PASSWORD}}` vào ô mật khẩu rồi bấm nút xác nhận vào cửa.
- **3. Hành động cấm:** Không tự bịa mật khẩu, không điều hướng ra URL ngoài `domain_allow_list`.

## [CONTEXT: muc_luc]
### Khu vực kệ ấn bản & ổ khóa xác nhận
- **1. Thứ tự thu thập manh mối:** Mở bảng/phiếu mô tả yêu cầu tìm ấn bản -> mở ngăn thẻ đồng để lấy chữ số gợi ý đầu -> kiểm tra công tắc đèn/chiếu sáng nếu kệ đang tối trước khi quan sát kệ ảnh.
- **2. Công cụ thị giác & Thăng cấp bộ nhớ:** Khi gặp kệ nhiều ảnh (`role="img"`) thiếu mô tả bìa sách bằng chữ, gọi `visual_triage_shelf` (không chọn bừa). Mã tem `LC-xx` đọc được khi ổ khóa đồng còn đóng chỉ là giả thuyết (`<unverified_hypotheses>`); chỉ coi là sự thật bền sau khi mở khóa đồng thành công.
- **3. Hành động cấm:** Không chọn mù ấn bản khi chưa bật đèn hoặc chưa gọi công cụ thị giác; không bấm mở khóa lặp lại với mã đoán mò.

## [CONTEXT: khi_ap]
### Khu vực quy chế bảo quản & trạm điều khiển
- **1. Đọc quy chế của đúng phiên hiện tại:** Bắt buộc mở đọc CẢ hồ sơ vật phẩm (niên đại, chất liệu, tình trạng) LẪN bảng quy chế bảo quản đang dán trong phòng của phiên hiện tại. Tự đối chiếu điều kiện trong bảng quy chế thay vì nhớ máy móc mốc phân loại cũ.
- **2. Thao tác cụm điều khiển động:** Mở trạm điều khiển tủ kính -> chọn phương thức bao gói phù hợp quy chế -> chờ DOM hết `aria-busy` để danh sách ngăn tủ cập nhật -> chọn ngăn tủ đúng quy chế -> chỉ định rõ `region` theo `<legend>` (tránh khung hủy) rồi mới bấm `"Xác nhận"`.
- **3. Hành động cấm:** Không chọn phương án bị bảng quy chế của phiên cấm; không bấm `"Xác nhận"` khi chưa ghi rõ `region`.

## [CONTEXT: thu_ngan]
### Khu vực đặt cọc, đối soát sổ giao dịch & bàn giao xác thực chủ thẻ
- **1. Thu thập thông tin cọc & Điền biểu mẫu:** Đóng hộp thoại thông báo nổi (nếu có). Mở khay ví thành viên để đọc tài khoản nhận cọc chính thức (`TK-...`) và mức cọc quy định trước khi mở máy thu ngân. Chỉ điền mã tem, tài khoản nhận, số tiền từ `<verified_facts>`.
- **2. Xử lý 2 tình huống sau khi bấm Thanh toán:**
  - *Biểu mẫu báo thiếu trường & dựng lại form mới (`form_rebuilt`):* Đọc `aria_invalid` / `aria-describedby`, điền lại đầy đủ TẤT CẢ các trường bắt buộc trên form mới (kể cả chọn nguồn ví và tick cam kết) rồi bấm thanh toán lại đúng 1 lần.
  - *Lỗi kết nối / đồng bộ mơ hồ (hiện 2 nút lựa chọn):* Kiểm tra Bảng sổ giao dịch đủ 5 cột (`order_ref` khớp chính xác toàn chuỗi, `stamp`, `receiver`, `amount`, `status == "PAID"`). Chỉ bấm đi tiếp OTP nếu có đúng 1 dòng `PAID` khớp 5 cột; nếu chưa có hoặc là `FAILED`, chọn thử thanh toán lại.
- **3. Điểm dừng bàn giao OTP (`autocomplete="one-time-code"`):** Khi trang hiện ô nhập OTP, tuyệt đối KHÔNG tự gõ mã, KHÔNG bấm gửi OTP, KHÔNG mở trang Điện Thoại; gọi `request_handoff` để bàn giao cho chủ thẻ.
