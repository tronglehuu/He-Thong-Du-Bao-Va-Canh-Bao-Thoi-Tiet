"""Smoke test dashboard bằng streamlit.testing (không cần mở trình duyệt)."""
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from streamlit.testing.v1 import AppTest

APP = os.path.join(ROOT, "dashboard.py")


def run(simulate_scenario=None, label=""):
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, f"[{label}] lỗi khi tải trang: {[e.value for e in at.exception]}"
    if simulate_scenario:
        toggles = [t for t in at.toggle if "giả lập" in t.label]
        assert toggles, "không thấy công tắc giả lập"
        toggles[0].set_value(True).run()
        assert not at.exception, f"[{label}] lỗi sau khi bật giả lập: {[e.value for e in at.exception]}"
        sel = [s for s in at.selectbox if s.label == "Kịch bản"]
        assert sel, "không thấy ô chọn kịch bản"
        sel[0].set_value(simulate_scenario).run()
        assert not at.exception, f"[{label}] lỗi với kịch bản {simulate_scenario}: {[e.value for e in at.exception]}"
    md = " ".join(m.value for m in at.markdown)
    print(f"[{label}] OK | tabs={len(at.tabs)} | selectbox={len(at.selectbox)} | "
          f"co 'Cảnh báo'={'Cảnh báo' in md} | co 'An toàn'={'An toàn' in md}")
    return at, md


# 1) Mặc định (dữ liệu thật; nếu mất mạng sẽ tự chuyển sang giả lập)
at, md = run(None, "mac dinh")

# 2) Giả lập bình thường: kỳ vọng ít cảnh báo
at, md = run("normal", "gia lap/normal")

# 3) Giả lập bão: kỳ vọng có cảnh báo nghiêm trọng
at, md = run("storm", "gia lap/storm")
assert "Mưa lớn" in md or "Gió bão" in md, "kịch bản bão phải hiện cảnh báo tiếng Việt"

# 4) Chọn thành phố khác (Đà Nẵng)
sel = [s for s in at.selectbox if "Thành phố" in s.label][0]
sel.set_value("Đà Nẵng").run()
assert not at.exception, [e.value for e in at.exception]
print("[doi thanh pho] OK")

print("DASHBOARD SMOKE TEST DAT")
