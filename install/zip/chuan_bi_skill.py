# -*- coding: utf-8 -*-
"""Viết lại SKILL.md cho bản easy-map cài từ gói zip.

    python chuan_bi_skill.py --skill-dir <thư mục skill đã chép> --python <lệnh python>

SKILL.md gốc dặn trợ lý chạy mọi lệnh qua ``uv run --with ...``: uv tự tải thư
viện ở lần chạy đầu. Bản cài từ zip không có uv. Thư viện đã nằm sẵn trong môi
trường Python riêng của easy-map, nên mọi lệnh phải gọi thẳng trình thông dịch
của môi trường đó.

Viết bằng Python chứ không bằng PowerShell hay bash để hai bộ cài Windows và
macOS dùng chung đúng một đoạn mã, và để khỏi dính hai cái bẫy đã gặp ở bộ cài
cũ: Windows PowerShell 5.1 ghi thêm BOM làm Codex không thấy phần frontmatter,
và mỗi shell thoát ký tự theo một kiểu.

Kịch bản này **dừng lại báo lỗi** thay vì im lặng bỏ qua khi SKILL.md đổi khác
đi: sót một dòng ``uv run`` là trợ lý sẽ chạy một lệnh không tồn tại trên máy
người dùng.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

#: Hai dạng lệnh uv mà SKILL.md đang dùng: dạng đầy đủ trong mục Commands và
#: dạng rút gọn "uv run ... python" trong các ví dụ ở phần đầu.
UV_FULL = ("uv run --with pandas --with openpyxl --with geopandas "
           "--with matplotlib --with mapclassify --with rapidfuzz python ")
UV_SHORT = "uv run ... python "

#: Đường dẫn engine tương đối theo kho mã nguồn; bản cài không nằm trong kho.
ENGINE = "skills/easy-map/scripts/easy_map.py"

DEPS_OLD = "Dependencies are supplied per run:"
DEPS_NEW = ("Dependencies are already installed in easy-map's own Python "
            "environment, so every command calls that environment's "
            "interpreter directly:")

#: Đoạn ghi chú dành riêng cho uv, từ câu mở đầu tới hết khối lệnh cuối. Bỏ đi
#: cả đoạn: bộ nhớ đệm của uv và cách chạy "khi không có uv" đều vô nghĩa ở đây.
UV_NOTES_START = "On Windows, keep uv's cache inside the project"
UV_NOTES_END = "## Output"

#: Trên Windows, dòng lệnh có thể bắt đầu bằng một đường dẫn trong ngoặc kép
#: (khi không lấy được tên ngắn 8.3). PowerShell hiểu dòng như thế là một chuỗi
#: chữ chứ không phải lệnh, nên phải dặn trợ lý thêm toán tử gọi.
WINDOWS_NOTE = (
    "On Windows PowerShell, a command line that begins with a quoted path is "
    "read as a string rather than run. Put the call operator in front of it: "
    "`& \"C:/path/python.exe\" ...`. Bash needs no such prefix.\n\n")


def rewrite(text: str, python: str, engine: str, windows: bool) -> tuple[str, dict]:
    """Trả về (văn bản mới, số liệu thống kê). Báo lỗi nếu SKILL.md đã khác đi."""
    if not text.startswith("---"):
        raise SystemExit("SKILL.md không bắt đầu bằng '---': thiếu frontmatter")

    # 1. Bỏ đoạn ghi chú về uv trước, để các thay thế bên dưới không đụng vào nó.
    start = text.find(UV_NOTES_START)
    if start < 0:
        raise SystemExit("không tìm thấy đoạn ghi chú về uv trong SKILL.md — "
                         "SKILL.md đã đổi, cần cập nhật chuan_bi_skill.py")
    end = text.find(UV_NOTES_END, start)
    if end < 0:
        raise SystemExit("không tìm thấy mục '## Output' sau đoạn ghi chú về uv")
    removed = text[start:end]
    # Chỉ cắt khi đoạn bị cắt đúng là đoạn đã biết. Có ai chèn thêm nội dung
    # vào giữa thì dừng lại, không cắt mất nội dung đó.
    if len(removed) > 700 or "sys.path" not in removed:
        raise SystemExit("đoạn ghi chú về uv không còn như cũ; không dám cắt")
    text = text[:start] + (WINDOWS_NOTE if windows else "") + text[end:]

    # 2. Câu giới thiệu phần phụ thuộc.
    if DEPS_OLD not in text:
        raise SystemExit(f"không tìm thấy câu {DEPS_OLD!r} trong SKILL.md")
    text = text.replace(DEPS_OLD, DEPS_NEW, 1)

    # 3. Lệnh gọi: uv -> trình thông dịch của môi trường riêng.
    full = text.count(UV_FULL)
    short = text.count(UV_SHORT)
    text = text.replace(UV_FULL, python + " ").replace(UV_SHORT, python + " ")

    # 4. Đường dẫn engine: tương đối theo kho -> tuyệt đối theo bản cài.
    paths = text.count(ENGINE)
    text = text.replace(ENGINE, f'"{engine}"')

    # Chốt chặn cuối: không còn một chữ "uv" nào đứng riêng. Một dòng sót lại là
    # một lệnh mà máy người dùng không chạy được.
    left = [ln for ln in text.splitlines() if re.search(r"(?<![\w-])uv(?![\w-])", ln)]
    if left:
        raise SystemExit("SKILL.md vẫn còn nhắc tới uv sau khi viết lại:\n  "
                         + "\n  ".join(left[:5]))

    return text, {"uv_full": full, "uv_short": short, "engine_paths": paths}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--skill-dir", required=True,
                    help="thư mục skill vừa chép, chứa SKILL.md và scripts/")
    ap.add_argument("--python", required=True,
                    help="token mở đầu mỗi dòng lệnh: đường dẫn trình thông dịch, "
                         "đã kèm ngoặc kép nếu cần")
    ap.add_argument("--windows", action="store_true",
                    help="thêm ghi chú về toán tử gọi của PowerShell")
    ap.add_argument("--verbose", action="store_true",
                    help="in số liệu thống kê các chỗ đã viết lại")
    args = ap.parse_args(argv)

    skill_dir = Path(args.skill_dir)
    skill = skill_dir / "SKILL.md"
    engine = (skill_dir / "scripts" / "easy_map.py").resolve().as_posix()
    if not Path(engine).exists():
        raise SystemExit(f"không thấy engine tại {engine}")

    text, stats = rewrite(skill.read_text(encoding="utf-8"), args.python,
                          engine, args.windows)

    # Ghi byte trực tiếp, KHÔNG có BOM: BOM đứng trước '---' làm Codex không nhận
    # ra frontmatter và bỏ qua cả skill mà không báo gì.
    skill.write_bytes(text.encode("utf-8"))
    if skill.read_bytes()[:3] != b"---":
        raise SystemExit(f"{skill} không bắt đầu bằng '---' sau khi ghi")

    # Im lặng mặc định: bộ cài in thông báo của riêng nó, và một dòng JSON chen
    # vào giữa màn hình cài đặt chỉ làm người dùng tưởng có lỗi.
    if args.verbose:
        stats["skill"] = str(skill)
        print(json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
