# -*- coding: utf-8 -*-
"""Dựng tệp số liệu giả lập: điều trị ARV theo xã/phường và các OPC ở Hải Phòng.

    uv run --with pandas --with openpyxl --with geopandas python tools/generate_haiphong_arv.py

Số liệu là **giả lập**, dựng để tập huấn và để thử vẽ bản đồ. Nó không phải báo
cáo thật và không được dùng thay cho số liệu của cơ quan y tế.

Ba điều neo nó vào thực tế, để tấm bản đồ vẽ ra trông đúng như một tấm thật:

* **Tên xã/phường lấy thẳng từ tệp ranh giới** của bộ công cụ, không gõ tay, nên
  114 dòng khớp 114 đơn vị — sai một dấu là mất một xã trên bản đồ.
* **Tổng số bệnh nhân neo vào con số công bố.** Hải Phòng (trước sáp nhập) có
  6.475 người nhiễm HIV còn sống tại thời điểm 8/2024 và 5.349 người điều trị
  ARV tại 7/2022. Phần Hải Dương cũ không tìm được số công bố nên ước lượng theo
  quy mô dân số và mức lưu hành thấp hơn hẳn. Tổng đặt quanh 7.400.
* **Hình thái dịch đúng hướng.** Dịch HIV ở Hải Phòng tập trung ở khu vực cảng
  và nội thành, gắn với tiêm chích ma tuý; vùng nông thôn phía tây thưa hơn
  nhiều. Mô hình vì vậy giảm dần từ đông sang tây, cộng thêm mức đô thị hoá.

Phân vùng đông–tây là **giả định của mô hình**, không phải ranh giới hành chính
cũ; nó chỉ để tạo ra một dốc không gian hợp lý.
"""

from __future__ import annotations

import glob
import io
import random
import sys
import unicodedata
from pathlib import Path

import geopandas as gpd
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "easy-map" / "scripts"))
from emap import dataio  # noqa: E402

OUT = ROOT / "input" / "hai_phong_dieu_tri_arv.xlsx"
PROVINCE = "Hải Phòng"
SEED = 20260903

#: Kỳ báo cáo in trên đầu bảng.
PERIOD = "Quý III năm 2026"
CUTOFF = "30/9/2026"

# --- mô hình mức lưu hành ---------------------------------------------------
# Số người đang điều trị ARV trên 100.000 dân, theo từng lớp. Nội đô Hải Phòng
# cao gấp nhiều lần vùng nông thôn phía tây, đúng với hình thái dịch gắn với
# tiêm chích ma tuý ở khu vực cảng.
TIERS = {
    "noi_do": (330, 470),        # nội thành Hải Phòng
    "ven_do": (165, 265),        # ven đô, thị trấn, khu công nghiệp
    "nong_thon_dong": (85, 150),  # nông thôn phía đông
    "dao": (55, 90),             # đặc khu đảo
    "do_thi_tay": (70, 115),     # đô thị phía tây (thành phố Hải Dương, Chí Linh)
    "nong_thon_tay": (24, 62),   # nông thôn phía tây
}

NOI_DO = {"Lê Chân", "Ngô Quyền", "Hồng Bàng", "An Biên", "Gia Viên", "Hải An",
          "Đông Hải", "Hưng Đạo", "Kiến An", "Bạch Đằng", "Hòa Bình"}

VEN_DO = {"An Dương", "Hồng An", "An Hải", "Thuỷ Nguyên", "Thiên Hương",
          "Lê Ích Mộc", "Lưu Kiếm", "Nam Triệu", "Phù Liễn", "Dương Kinh",
          "Đồ Sơn", "Nam Đồ Sơn", "Việt Khê", "An Khánh"}

#: Hai đặc khu đảo, tách riêng khỏi các lớp trên.
#: Bạch Long Vĩ chưa ghi nhận ca nhiễm HIV nào, nên để bằng 0 — khác hẳn với
#: "chưa có số liệu", và bản đồ phân biệt đúng hai thứ đó. Cát Hải là đảo du
#: lịch, không mang hình thái dịch của khu vực cảng nội thành.
DAO = {"Bạch Long Vĩ": 0.0, "Cát Hải": None}

DO_THI_TAY = {"Hải Dương", "Thành Đông", "Lê Thanh Nghị", "Tân Hưng", "Việt Hòa",
              "Tứ Minh", "Thạch Khôi", "Ái Quốc", "Nam Đồng", "Chí Linh",
              "Chu Văn An", "Trần Hưng Đạo", "Lê Đại Hành", "Nguyễn Trãi",
              "Trần Nhân Tông", "Kinh Môn", "Nhị Chiểu"}

#: Đường chia đông – tây. Không phải một kinh tuyến thẳng: khối đô thị Hải Phòng
#: thò xuống tây nam ở Vĩnh Bảo và Tiên Lãng (kinh độ ~106,46 ở vĩ độ 20,68),
#: trong khi ở phía bắc vùng Kinh Môn – Kim Thành lại lấn sang đông tới ~106,60.
#: Một lát cắt thẳng đứng xếp nhầm cả hai huyện phía nam sang vùng thưa dịch.
def chia_dong_tay(lat: float) -> float:
    return 106.46 + 0.5 * (lat - 20.68)

# --- 16 phòng khám ngoại trú -------------------------------------------------
# Chỉ đặt ở phường trung tâm và ở bệnh viện tuyến thành phố/khu vực, đúng như
# cách mạng lưới OPC được tổ chức trên thực tế.
#
# **Mỗi cơ sở nằm ở một xã/phường khác nhau.** Đây là ràng buộc của cấu trúc
# tệp, không phải của thực tế: cả hai bảng nằm chung một sheet nên mỗi xã chỉ
# được một dòng. Hai xã cùng tên bị công cụ gộp lại và **cộng dồn** số bệnh
# nhân ARV của xã đó, tức là đếm đôi. Vì vậy hai trung tâm y tế vốn đặt cùng
# phường với bệnh viện lớn được chuyển sang hai phường trung tâm liền kề.
OPC = [
    ("Bệnh viện Hữu nghị Việt Tiệp", "Bệnh viện thành phố", "Lê Chân", 2005, True),
    ("Bệnh viện Trẻ em Hải Phòng", "Bệnh viện thành phố", "Ngô Quyền", 2006, True),
    ("Bệnh viện Bệnh nhiệt đới Hải Dương", "Bệnh viện khu vực", "Hải Dương", 2008, True),
    ("Trung tâm Y tế An Biên", "Trung tâm Y tế", "An Biên", 2007, False),
    ("Trung tâm Y tế Gia Viên", "Trung tâm Y tế", "Gia Viên", 2007, False),
    ("Trung tâm Y tế Hồng Bàng", "Trung tâm Y tế", "Hồng Bàng", 2008, False),
    ("Trung tâm Y tế Hải An", "Trung tâm Y tế", "Hải An", 2010, False),
    ("Trung tâm Y tế Kiến An", "Trung tâm Y tế", "Kiến An", 2009, False),
    ("Trung tâm Y tế Thuỷ Nguyên", "Trung tâm Y tế", "Thuỷ Nguyên", 2009, False),
    ("Trung tâm Y tế An Dương", "Trung tâm Y tế", "An Dương", 2011, False),
    ("Trung tâm Y tế An Lão", "Trung tâm Y tế", "An Lão", 2012, False),
    ("Trung tâm Y tế Kiến Thụy", "Trung tâm Y tế", "Kiến Thụy", 2012, False),
    ("Trung tâm Y tế Vĩnh Bảo", "Trung tâm Y tế", "Vĩnh Bảo", 2013, False),
    ("Trung tâm Y tế Tiên Lãng", "Trung tâm Y tế", "Tiên Lãng", 2013, False),
    ("Trung tâm Y tế Chí Linh", "Trung tâm Y tế", "Chí Linh", 2011, False),
    ("Trung tâm Y tế Kinh Môn", "Trung tâm Y tế", "Kinh Môn", 2014, False),
]

#: Các cột số nhưng không được cộng vào dòng TỔNG CỘNG.
KHONG_CONG = {"Vĩ độ", "Kinh độ", "Năm bắt đầu hoạt động"}

# --- màu sắc bảng ------------------------------------------------------------
INK = "FF1B1B1B"
BLUE = "FF005EAA"
HEAD_FILL = PatternFill("solid", fgColor="FFDCE6F1")
TOTAL_FILL = PatternFill("solid", fgColor="FFF2F2F2")
HAIR = Side(style="thin", color="FFB7C3CC")
BOX = Border(left=HAIR, right=HAIR, top=HAIR, bottom=HAIR)


def tier_of(name: str, lon: float, lat: float) -> str:
    """Lớp mức lưu hành của một xã/phường."""
    if name in NOI_DO:
        return "noi_do"
    if name in VEN_DO:
        return "ven_do"
    if name in DO_THI_TAY:
        return "do_thi_tay"
    if name in DAO:
        return "dao"
    if lon >= chia_dong_tay(lat):
        return "nong_thon_dong"
    return "nong_thon_tay"


def communes() -> pd.DataFrame:
    """114 xã/phường của Hải Phòng, tên lấy đúng từ tệp ranh giới."""
    root = dataio.shapefile_root(ROOT)
    layer = glob.glob(str(root / "viet-nam" / "commune" / "*.shp"))
    if not layer:
        raise SystemExit("không tìm thấy lớp ranh giới cấp xã")
    gdf = gpd.read_file(layer[0])
    hp = gdf[gdf["ten_tinh"].str.strip() == PROVINCE].copy()
    point = hp.geometry.representative_point()
    hp["lon"] = point.x
    hp["lat"] = point.y
    hp["ten_xa"] = hp["ten_xa"].str.strip()
    return hp[["ten_xa", "loai", "dan_so", "lon", "lat"]].reset_index(drop=True)


def build(hp: pd.DataFrame) -> pd.DataFrame:
    rng = random.Random(SEED)
    rows = []
    for _, r in hp.iterrows():
        tier = tier_of(r["ten_xa"], r["lon"], r["lat"])
        low, high = TIERS[tier]
        rate = rng.uniform(low, high)
        pop = int(r["dan_so"])
        # Không đặt sàn tối thiểu. Một sàn dù nhỏ, đặt lên đơn vị ít dân, sinh
        # ra tỷ lệ trên 100.000 dân cao vọt và đẩy nó lên nhóm màu đậm nhất:
        # Bạch Long Vĩ 686 dân, chỉ cần 3 người là thành 437/100.000.
        override = DAO.get(r["ten_xa"])
        n = 0 if override == 0.0 else round(pop * rate / 100_000)
        # nữ chiếm khoảng một phần tư số bệnh nhân, dao động theo từng nơi
        nu = round(n * rng.uniform(0.18, 0.31))
        # trẻ dưới 15 tuổi rất ít, phần lớn xã không có ca nào
        nhi = rng.choices([0, 0, 0, 0, 1, 1, 2], k=1)[0] if n > 40 else 0
        moi = max(0, round(n * rng.uniform(0.004, 0.021)))
        rows.append({
            "Tỉnh/Thành phố": PROVINCE,
            "Xã/Phường": r["ten_xa"],
            "Loại đơn vị": r["loai"],
            "Dân số": pop,
            "Số người đang điều trị ARV": n,
            "Trong đó: nữ": nu,
            "Trong đó: dưới 15 tuổi": nhi,
            "Số mới đưa vào điều trị trong kỳ": moi,
            "Tỷ lệ điều trị trên 100.000 dân": round(n / pop * 100_000, 1),
            "_tier": tier,
            "_lon": r["lon"],
            "_lat": r["lat"],
        })
    return pd.DataFrame(rows)


def clinics(data: pd.DataFrame) -> pd.DataFrame:
    """16 OPC, toạ độ lấy từ chính tệp ranh giới nên chắc chắn nằm trong xã."""
    rng = random.Random(SEED + 1)
    at = data.set_index("Xã/Phường")
    total = int(data["Số người đang điều trị ARV"].sum())

    # Ràng buộc của cấu trúc một sheet: hai cơ sở cùng xã sẽ thành hai dòng
    # trùng địa danh, và số bệnh nhân ARV của xã đó bị cộng đôi khi vẽ.
    xa_list = [xa for _, _, xa, _, _ in OPC]
    trung = {x for x in xa_list if xa_list.count(x) > 1}
    if trung:
        raise SystemExit(f"hai OPC cùng một xã/phường, sẽ bị đếm đôi: {sorted(trung)}")

    # Trọng số phân bổ bệnh nhân: bệnh viện tuyến thành phố quản lý nhiều hơn
    # hẳn một trung tâm y tế, và cơ sở ở nội đô nhiều hơn ở huyện xa.
    weights = []
    for name, tuyen, xa, _, _ in OPC:
        w = {"Bệnh viện thành phố": 3.1, "Bệnh viện khu vực": 2.3,
             "Trung tâm Y tế": 1.0}[tuyen]
        if at.loc[xa, "_tier"] == "noi_do":
            w *= 1.55
        elif at.loc[xa, "_tier"] in ("do_thi_tay", "nong_thon_tay"):
            w *= 0.72
        weights.append(w * rng.uniform(0.9, 1.12))

    share = [w / sum(weights) for w in weights]
    counts = [max(60, round(total * s)) for s in share]
    # chốt lại cho tổng của hai sheet khớp nhau
    counts[0] += total - sum(counts)

    rows = []
    for (name, tuyen, xa, nam, nhi), n in zip(OPC, counts):
        # xê dịch nhẹ quanh điểm đại diện của xã: mỗi cơ sở một chỗ riêng mà
        # vẫn nằm trong địa giới
        jitter = 0.0035
        rows.append({
            "Xã/Phường": xa,
            "Tên phòng khám ngoại trú": name,
            "Tuyến": tuyen,
            "Vĩ độ": round(at.loc[xa, "_lat"] + rng.uniform(-jitter, jitter), 6),
            "Kinh độ": round(at.loc[xa, "_lon"] + rng.uniform(-jitter, jitter), 6),
            "Số bệnh nhân OPC đang quản lý": n,
            "Điều trị trẻ em": "Có" if nhi else "Không",
            "Năm bắt đầu hoạt động": nam,
        })
    return pd.DataFrame(rows)


# --- ghi ra Excel ------------------------------------------------------------
def head_block(ws, title: str, note: str, width: int) -> int:
    """Khối tiêu đề nhiều dòng ở đầu sheet. Trả về số dòng đã dùng."""
    ws["A1"] = "SỞ Y TẾ THÀNH PHỐ HẢI PHÒNG"
    ws["A1"].font = Font(name="Times New Roman", size=11, bold=True, color=INK)
    ws["A2"] = "TRUNG TÂM KIỂM SOÁT BỆNH TẬT THÀNH PHỐ"
    ws["A2"].font = Font(name="Times New Roman", size=11, color=INK)

    ws.merge_cells(start_row=4, start_column=1, end_row=4, end_column=width)
    ws["A4"] = title
    ws["A4"].font = Font(name="Times New Roman", size=14, bold=True, color=BLUE)
    ws["A4"].alignment = Alignment(horizontal="center")

    ws.merge_cells(start_row=5, start_column=1, end_row=5, end_column=width)
    ws["A5"] = f"Kỳ báo cáo: {PERIOD} — số liệu chốt ngày {CUTOFF}"
    ws["A5"].font = Font(name="Times New Roman", size=11, italic=True, color="FF6B7780")
    ws["A5"].alignment = Alignment(horizontal="center")

    ws["A7"] = note
    ws["A7"].font = Font(name="Times New Roman", size=10, italic=True, color="FF6B7780")
    return 8          # dòng tiêu đề cột


def sheet(ws, frame: pd.DataFrame, title: str, note: str, widths: dict,
          total_label: str | None = None) -> None:
    cols = list(frame.columns)
    head = head_block(ws, title, note, len(cols))

    for c, name in enumerate(cols, start=1):
        cell = ws.cell(row=head, column=c, value=name)
        cell.font = Font(name="Times New Roman", size=10.5, bold=True, color=INK)
        cell.fill = HEAD_FILL
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
    ws.row_dimensions[head].height = 34

    for r, (_, row) in enumerate(frame.iterrows(), start=head + 1):
        for c, name in enumerate(cols, start=1):
            cell = ws.cell(row=r, column=c, value=row[name])
            cell.font = Font(name="Times New Roman", size=10.5, color=INK)
            cell.border = BOX
            if isinstance(row[name], (int, float)):
                cell.alignment = Alignment(horizontal="right")
                cell.number_format = "#,##0.0" if isinstance(row[name], float) else "#,##0"

    last = head + len(frame)
    if total_label:
        last += 1
        ws.cell(row=last, column=1, value=total_label).font = Font(
            name="Times New Roman", size=10.5, bold=True, color=INK)
        for c, name in enumerate(cols, start=1):
            cell = ws.cell(row=last, column=c)
            cell.fill = TOTAL_FILL
            cell.border = BOX
            if c > 3 and pd.api.types.is_numeric_dtype(frame[name]):
                # Cộng dồn chỉ có nghĩa với các cột đếm. Tỷ lệ phải tính lại từ
                # tử và mẫu; toạ độ và năm hoạt động thì cộng vào là vô nghĩa.
                if name.startswith("Tỷ lệ") or name in KHONG_CONG:
                    continue
                cell.value = int(frame[name].sum())
                cell.font = Font(name="Times New Roman", size=10.5, bold=True, color=INK)
                cell.number_format = "#,##0"
                cell.alignment = Alignment(horizontal="right")

    foot = last + 2
    ws.cell(row=foot, column=1,
            value="Ghi chú: số liệu trong tệp này là số liệu GIẢ LẬP, "
                  "dựng để tập huấn và thử nghiệm phần mềm.").font = Font(
        name="Times New Roman", size=10, italic=True, color="FFC00000")

    for letter, w in widths.items():
        ws.column_dimensions[letter].width = w
    ws.freeze_panes = ws.cell(row=head + 1, column=1)


def notes_sheet(ws, total: int, n_xa: int) -> None:
    ws["A1"] = "GIẢI THÍCH SỐ LIỆU"
    ws["A1"].font = Font(name="Times New Roman", size=14, bold=True, color=BLUE)

    lines = [
        ("Nguồn gốc", "Số liệu GIẢ LẬP, sinh bằng tools/generate_haiphong_arv.py. "
                      "Không phải báo cáo thật, không dùng thay số liệu của cơ quan y tế."),
        ("Phạm vi", f"{n_xa} xã, phường và đặc khu của thành phố Hải Phòng "
                    "theo địa giới sau sáp nhập năm 2025."),
        ("Tổng số bệnh nhân", f"{total:,} người đang điều trị ARV."),
        ("Cơ sở của con số", "Neo vào số công bố: Hải Phòng trước sáp nhập có 6.475 "
                             "người nhiễm HIV còn sống (8/2024) và 5.349 người điều trị "
                             "ARV (7/2022). Phần Hải Dương cũ ước lượng theo dân số."),
        ("Hình thái phân bố", "Cao nhất ở nội thành và khu vực cảng, giảm dần về "
                              "phía tây — đúng hướng với hình thái dịch gắn với "
                              "tiêm chích ma tuý ở Hải Phòng."),
        ("Mạng lưới OPC", "16 phòng khám ngoại trú, chỉ đặt tại phường trung tâm và "
                          "bệnh viện tuyến thành phố hoặc khu vực."),
        ("Toạ độ OPC", "Lấy từ điểm đại diện của chính xã/phường trong tệp ranh giới, "
                       "xê dịch nhẹ. Là toạ độ hợp lý về vị trí, KHÔNG phải địa chỉ thật."),
        ("Khớp giữa hai sheet", "Tổng số bệnh nhân của 16 OPC bằng đúng tổng số "
                                "bệnh nhân của các xã, phường."),
    ]
    for i, (key, text) in enumerate(lines, start=3):
        ws.cell(row=i, column=1, value=key).font = Font(
            name="Times New Roman", size=10.5, bold=True, color=INK)
        cell = ws.cell(row=i, column=2, value=text)
        cell.font = Font(name="Times New Roman", size=10.5, color=INK)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[i].height = 30
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 96


def main() -> int:
    log = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    hp = communes()
    data = build(hp)
    opc = clinics(data)

    # Một sheet duy nhất: mỗi lệnh vẽ chỉ đọc được một sheet, nên bảng OPC phải
    # nằm cùng chỗ với bảng xã/phường. Ghép theo tên xã, 98 xã không có OPC để
    # trống các cột cơ sở — trống chứ không phải 0, vì "không có phòng khám"
    # khác "phòng khám quản lý 0 bệnh nhân".
    public = data.drop(columns=["_tier", "_lon", "_lat"]).copy()
    public = public.merge(opc, on="Xã/Phường", how="left")
    public.insert(public.columns.get_loc("Tỷ lệ điều trị trên 100.000 dân") + 1,
                  "Có phòng khám ngoại trú",
                  public["Tên phòng khám ngoại trú"].notna().map({True: "Có",
                                                                 False: "Không"}))
    public.insert(0, "STT", range(1, len(public) + 1))
    if len(public) != len(data):
        raise SystemExit("phép ghép làm thay đổi số dòng — có tên xã bị trùng")

    wb = Workbook()
    sheet(wb.active, public,
          "BÁO CÁO ĐIỀU TRỊ ARV THEO XÃ, PHƯỜNG VÀ MẠNG LƯỚI "
          "PHÒNG KHÁM NGOẠI TRÚ HIV",
          "Đơn vị tính: người. Toạ độ theo hệ WGS-84. "
          "Các cột từ 'Có phòng khám ngoại trú' trở đi chỉ có giá trị ở "
          "những xã, phường đặt phòng khám.",
          {"A": 6, "B": 15, "C": 20, "D": 12, "E": 11, "F": 14, "G": 11,
           "H": 13, "I": 15, "J": 14, "K": 13, "L": 36, "M": 20, "N": 12,
           "O": 12, "P": 15, "Q": 13, "R": 14},
          total_label="TỔNG CỘNG")
    wb.active.title = "Số liệu ARV và OPC"

    notes_sheet(wb.create_sheet("Ghi chú"),
                int(public["Số người đang điều trị ARV"].sum()), len(data))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)

    total = int(public["Số người đang điều trị ARV"].sum())
    print(f"đã ghi {OUT.relative_to(ROOT)}", file=log)
    print(f"  {len(public)} xã/phường, tổng {total:,} người điều trị ARV", file=log)
    print(f"  {len(opc)} OPC ở {opc['Xã/Phường'].nunique()} xã/phường khác nhau, "
          f"tổng {int(opc['Số bệnh nhân OPC đang quản lý'].sum()):,} "
          f"bệnh nhân đang quản lý", file=log)
    for tier in TIERS:
        part = data[data["_tier"] == tier]
        if len(part):
            print(f"  {tier:<16} {len(part):>3} xã  "
                  f"{int(part['Số người đang điều trị ARV'].sum()):>6,} người",
                  file=log)
    log.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
