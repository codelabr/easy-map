"""Tệp thực hành cho tám tỉnh phía Nam, theo đúng khuôn tệp Thái Nguyên.

**Mọi con số ở đây đều là số bịa.** Không quan sát từ đâu, không ai báo cáo, và
không được dùng cho báo cáo hay quyết định chuyên môn.

Bố cục sao đúng ``thai_nguyen_du_lieu_thuc_hanh.xlsx``: một sheet "Tổng hợp",
năm dòng tiêu đề, bảng bắt đầu ở dòng 6 với bốn cột — Xã/phường, Tỉnh, và hai
cột số liệu. Ba cặp chỉ số chia xoay vòng cho tám tỉnh, để học viên gặp đủ ba
loại, mỗi loại hợp với một kiểu bản đồ khác nhau.

**Số liệu dựng theo dân số thật của từng xã**, đọc từ chính tệp ranh giới, rồi
neo tổng mỗi tỉnh vào mức đã công bố. Bộ sinh của đợt tập huấn trước
(``generate_training_data.py``) bịa dân số mỗi xã trong khoảng 3.000–42.000 bất
kể xã đó ở đâu; làm vậy thì TP. Hồ Chí Minh 14,7 triệu dân lại ra ít người
nhiễm HIV hơn mức thật, còn Cà Mau 2 triệu dân lại ra nhiều hơn — ngược thực
tế, và tấm bản đồ vẽ từ đó dạy sai về hình thái dịch.

Mốc để neo: TP. Hồ Chí Minh (trước sáp nhập) quản lý 52.695 người nhiễm HIV,
trong đó 48.741 người điều trị ARV, tại thời điểm 9/2024; độ bao phủ ARV 92,8%.
Các tỉnh còn lại ước lượng theo quy mô dân số và mức lưu hành thấp hơn hẳn.

Các con số trong một dòng khớp nhau theo đúng thứ tự công việc của chương
trình: số dương tính là một phần của số xét nghiệm, số điều trị ARV là một phần
của số đang quản lý. Một bảng có tỷ lệ không khớp với tử số và mẫu số của chính
nó thì không dạy được gì cho phần kiểm mẫu số của skill.

    uv run --with pandas --with openpyxl --with geopandas \
        python tools/generate_practice_south.py

Ghi vào ``input/``, thư mục không được theo dõi trong git.
"""

from __future__ import annotations

import glob
import importlib.util
import io
import sys
from pathlib import Path

import geopandas as gpd
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "easy-map" / "scripts"))
OUT = ROOT / "input"


def _sibling(name: str):
    """Nạp bộ sinh cũ như một mô-đun, để dùng lại đúng cách trình bày bảng."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


training = _sibling("generate_training_data")
settled = training.settled

#: Tên tỉnh viết đúng như tệp ranh giới viết, để tệp thực hành không phải nhờ
#: tới bộ ghép tên mới tìm được tỉnh của chính nó. Con số là số người nhiễm HIV
#: đang được quản lý mà bộ sinh neo tổng của tỉnh vào — bịa, nhưng đặt theo quy
#: mô dân số và mức lưu hành đã biết của từng vùng.
PROVINCES = [
    ("Đồng Nai", "dong_nai", 8_000),
    ("TP. Hồ Chí Minh", "ho_chi_minh", 60_000),
    ("Tây Ninh", "tay_ninh", 5_500),
    ("Cần Thơ", "can_tho", 6_500),
    ("An Giang", "an_giang", 8_500),
    ("Đồng Tháp", "dong_thap", 5_000),
    ("Vĩnh Long", "vinh_long", 5_000),
    ("Cà Mau", "ca_mau", 3_200),
]

#: Ba cặp chỉ số, chia xoay vòng. Trái: nhãn in trên bảng. Phải: khoá trong
#: bảng số liệu mà mô hình dựng ra.
PAIRS = [
    (("Số người được xét nghiệm HIV", "tested"), ("Số ca dương tính", "positive")),
    (("Số người nhiễm HIV còn sống", "in_care"), ("Số người đang điều trị ARV", "on_art")),
    (("Số người được tiếp cận cộng đồng", "reached"),
     ("Số người được xét nghiệm HIV", "tested_outreach")),
]

PERIOD = "6 tháng đầu năm 2026"
MADE_ON = "20/08/2026"

#: Phần dân số trong nhóm 15–49 tuổi, nhóm mà chương trình đếm.
ADULT_SHARE = 0.52


def weights(rows: list[dict]) -> list[float]:
    """Trọng số phân bổ người nhiễm HIV cho từng xã.

    Theo dân số trưởng thành, nhân thêm cho phường và đặc khu: dịch HIV ở phía
    Nam tập trung ở đô thị, nên một phường nội thành phải nặng hơn một xã nông
    thôn cùng dân số. Hệ số dao động theo tên xã để hai xã giống nhau về dân số
    không ra đúng một con số.
    """
    out = []
    for r in rows:
        adults = r["dan_so"] * ADULT_SHARE
        do_thi = 1.55 if r["loai"] in ("Phường", "Đặc khu") else 1.0
        out.append(adults * do_thi * settled(r["key"], 0.65, 1.55, 20))
    return out


def figures(province: str, target: int, rows: list[dict]) -> list[dict]:
    """Số liệu của cả tỉnh, tổng người nhiễm HIV neo vào ``target``."""
    w = weights(rows)
    total = sum(w) or 1.0
    out = []
    for r, share in zip(rows, w):
        key = r["key"]
        adults = max(500, int(r["dan_so"] * ADULT_SHARE))

        # người nhiễm HIV đang quản lý: chia tổng của tỉnh theo trọng số
        in_care = max(3, round(target * share / total))
        # bao phủ ARV quanh mức 92%, như TP. Hồ Chí Minh đã công bố
        on_art = round(in_care * settled(key, 0.86, 0.97, 21))

        # xét nghiệm trong 6 tháng: một phần dân số trưởng thành
        tested = max(20, round(adults * settled(key, 0.015, 0.05, 22)))
        # tỷ lệ dương tính: cao ở đô thị, thấp ở nông thôn
        rate = settled(key, 0.004, 0.012, 23) if r["loai"] in ("Phường", "Đặc khu") \
            else settled(key, 0.001, 0.006, 23)
        positive = max(0, round(tested * rate))

        # tiếp cận cộng đồng: một phần quần thể nguy cơ cao ước tính
        key_pop = max(20, round(adults * settled(key, 0.004, 0.012, 24)))
        reached = round(key_pop * settled(key, 0.45, 0.88, 25))
        # Xét nghiệm trong chính số được tiếp cận, nên luôn nhỏ hơn cột bên trái.
        # Cột "tested" ở trên đếm mọi nguồn xét nghiệm của cả xã, lớn hơn hẳn số
        # được tiếp cận; ghép hai cột đó vào một bảng thì tỷ lệ ra trên 100% và
        # dạy ngược chiều của luồng công việc.
        tested_outreach = round(reached * settled(key, 0.52, 0.85, 26))

        out.append({"Xã/phường": r["ten_xa"], "in_care": in_care, "on_art": on_art,
                    "tested": tested, "positive": positive, "reached": reached,
                    "tested_outreach": tested_outreach})
    return out


def build(province: str, slug: str, rows: list[dict], pair) -> tuple[Path, list[str]]:
    (label_a, key_a), (label_b, key_b) = pair
    book = Workbook()
    book.remove(book.active)

    table = [{"Xã/phường": r["Xã/phường"], label_a: r[key_a], label_b: r[key_b]}
             for r in rows]
    table.sort(key=lambda r: r["Xã/phường"])

    # Cột "Tỉnh" do sheet_of tự điền từ tham số province, không lấy từ dòng dữ
    # liệu. Quên truyền tham số này thì cột tỉnh ra rỗng, và bản đồ cấp xã mất
    # thứ duy nhất phân biệt được các xã trùng tên ở hai tỉnh khác nhau.
    training.sheet_of(
        book, "Tổng hợp", table, ["Xã/phường", "Tỉnh", label_a, label_b],
        header_row=6, province=province,
        preamble=[
            ("SỞ Y TẾ " + province.upper(), training.SUB),
            ("TRUNG TÂM KIỂM SOÁT BỆNH TẬT", training.SUB),
            ("", training.SUB),
            (f"BÁO CÁO CHƯƠNG TRÌNH PHÒNG, CHỐNG HIV/AIDS - {province.upper()}",
             training.TITLE),
            (f"Kỳ báo cáo: {PERIOD}   -   Ngày lập: {MADE_ON}", training.SUB),
        ])

    path = OUT / f"{slug}_du_lieu_thuc_hanh.xlsx"
    book.save(path)
    return path, [label_a, label_b]


def main() -> int:
    out = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    from emap import dataio

    root = dataio.shapefile_root(ROOT)
    layer = glob.glob(str(root / "viet-nam" / "commune" / "*.shp"))
    if not layer:
        print("không tìm thấy lớp ranh giới cấp xã", file=out)
        return 1
    frame = gpd.read_file(layer[0], columns=["ten_tinh", "ten_xa", "loai", "dan_so"])
    for column in ("ten_tinh", "ten_xa", "loai"):
        frame[column] = frame[column].astype(str).str.strip()

    OUT.mkdir(parents=True, exist_ok=True)
    print(f"{len(PROVINCES)} tệp thực hành, ghi vào {OUT.relative_to(ROOT)}\n", file=out)
    print(f"  {'tệp':<38}{'xã':>5}{'dân số':>12}  cột số liệu", file=out)

    for index, (province, slug, target) in enumerate(PROVINCES):
        part = frame[frame["ten_tinh"] == province]
        if part.empty:
            print(f"  {slug}: không thấy xã nào của {province}", file=out)
            continue
        rows = [{"ten_xa": r.ten_xa, "loai": r.loai, "dan_so": int(r.dan_so or 0),
                 "key": f"{province}/{r.ten_xa}"} for r in part.itertuples()]
        path, labels = build(province, slug, figures(province, target, rows),
                             PAIRS[index % len(PAIRS)])
        print(f"  {path.name:<38}{len(rows):>5}{sum(r['dan_so'] for r in rows):>12,}  "
              f"{' · '.join(labels)}", file=out)

    out.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
