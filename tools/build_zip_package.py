# -*- coding: utf-8 -*-
"""Dựng gói zip cài đặt easy-map cho Windows và macOS.

    python tools/build_zip_package.py

Ra tệp ``dist/easy-map-<phiên bản>.zip``, để đưa lên Google Drive. Người dùng
tải về, giải nén, nhấp đúp bộ cài — không phải chạy ``irm ... | iex``, cách cài
hay bị phần mềm bảo mật chặn.

Gói chứa sẵn mọi thứ cần chạy trừ các thư viện Python (pip tải lúc cài):

    easy-map/
      CAI-DAT-WINDOWS.bat      CAI-DAT-MACOS.command     DOC-TRUOC.txt
      cai-dat/                 bộ cài hai hệ điều hành + bộ cài Python
      skills/easy-map/         gói kỹ năng
      shapefiles/viet-nam/     ranh giới cấp tỉnh và cấp xã, đã giải nén
      input/                   trống, nơi đặt bảng số liệu
      output/                  trống, nơi nhận bản đồ

Bộ cài Python tải từ python.org lần đầu rồi giữ trong ``dist/python-installers``;
ranh giới lấy từ ``dist/boundaries`` hoặc tải từ bản phát hành GitHub. Mọi tệp
tải về đều được đối chiếu SHA-256 trước khi đóng vào gói.
"""

from __future__ import annotations

import hashlib
import io
import shutil
import ssl
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "install" / "zip"
DIST = ROOT / "dist"
VERSION = "1.0-beta"
TOP = "easy-map"            # thư mục gốc bên trong zip

#: Bộ cài Python 3.13.15 chính thức, phát hành 5/8/2026. Mã băm lấy từ API
#: phát hành của python.org (/api/v2/downloads/release_file/?release=1117).
PYTHON = {
    "python-3.13.15-amd64.exe": (
        "https://www.python.org/ftp/python/3.13.15/python-3.13.15-amd64.exe",
        "edec09c4853aeae9ac36efb8c9f95b6b8e2fee65eee56d9767a8b7c69c574403"),
    "python-3.13.15-macos11.pkg": (
        "https://www.python.org/ftp/python/3.13.15/python-3.13.15-macos11.pkg",
        "3b7eaf7f29825f796e8267024435540ddf1f17fc9a97ad58095daa7a75bfdcd3"),
}

RELEASE = "https://github.com/codelabr/easy-map/releases/latest/download"
BOUNDARIES = ["viet-nam-province.zip", "viet-nam-commune.zip"]

SKILL_PARTS = ["SKILL.md", "scripts", "assets", "references", "agents"]

#: Tệp chạy được trên macOS: phải mang quyền thực thi bên trong zip, nếu không
#: nhấp đúp CAI-DAT-MACOS.command chỉ mở ra trình soạn thảo văn bản.
EXECUTABLE = {"CAI-DAT-MACOS.command", "cai-dat-macos.sh"}
#: Đuôi dòng: bash chết với CRLF, cmd.exe và PowerShell 5.1 thì cần CRLF.
LF = {".sh", ".command", ".py"}
CRLF = {".bat", ".ps1", ".txt"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(url: str, dest: Path) -> None:
    """Tải về bằng urllib; mạng giám sát TLS thì lùi về curl của hệ thống."""
    print(f"  tải {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    try:
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(url, context=ctx, timeout=120) as r, part.open("wb") as fh:
            shutil.copyfileobj(r, fh, 1 << 20)
    except Exception as exc:  # noqa: BLE001
        print(f"    urllib không tải được ({exc.__class__.__name__}); thử curl")
        subprocess.run(["curl", "-fL", "--ssl-no-revoke", "-o", str(part), url], check=True)
    part.replace(dest)


def python_installers() -> dict[str, Path]:
    cache = DIST / "python-installers"
    out = {}
    for name, (url, digest) in PYTHON.items():
        path = cache / name
        if not path.exists() or sha256(path) != digest:
            download(url, path)
        got = sha256(path)
        if got != digest:
            path.unlink()
            raise SystemExit(f"{name}: SHA-256 không khớp python.org\n  cần {digest}\n  có  {got}")
        print(f"  [đúng mã băm] {name}  {path.stat().st_size / 1e6:.1f} MB")
        out[name] = path
    return out


def boundary_zips() -> list[Path]:
    out = []
    for name in BOUNDARIES:
        path = DIST / "boundaries" / name
        if not path.exists():
            download(f"{RELEASE}/{name}", path)
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            if bad:
                raise SystemExit(f"{name}: tệp hỏng bên trong ({bad})")
        print(f"  [nguyên vẹn]  {name}  {path.stat().st_size / 1e6:.1f} MB")
        out.append(path)
    return out


def ascii_layer_name(member: str) -> str:
    """``viet-nam/province/Việt Nam (tỉnh thành) - 34.shp`` -> ``viet-nam/province/viet-nam-province.shp``.

    Người dùng tự giải nén gói này bằng bất cứ công cụ nào họ có, và tên tệp có
    dấu không sống sót qua mọi công cụ: ``tar.exe`` có sẵn trong Windows 11 (cùng
    thư viện libarchive mà File Explorer dùng để giải nén) **bỏ qua hẳn** các tệp
    mang tên tiếng Việt, im lặng. Người dùng khi đó có đủ mọi thứ trừ ranh giới,
    và chỉ biết khi vẽ không ra bản đồ.

    Bộ máy không đọc tên tệp: mỗi thư mục cấp chứa đúng một bộ, tìm bằng đuôi
    tệp. Tên mới chỉ cần ASCII và giữ chung một gốc cho .shp/.dbf/.shx/.prj/.cpg.
    """
    parts = member.split("/")
    if len(parts) != 3:
        raise SystemExit(f"cấu trúc lạ trong tệp ranh giới: {member}")
    country, tier, filename = parts
    suffix = Path(filename).suffix.lower()
    return f"{country}/{tier}/{country}-{tier}{suffix}"


def normalise(name: str, data: bytes) -> bytes:
    suffix = Path(name).suffix.lower()
    if suffix in LF:
        return data.replace(b"\r\n", b"\n")
    if suffix in CRLF:
        return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return data


class Package:
    """Một tệp zip mà mỗi mục mang quyền truy cập kiểu Unix.

    Trình giải nén của macOS đọc quyền từ ``external_attr`` khi mục được đánh
    dấu tạo trên Unix. Explorer của Windows bỏ qua trường này, nên đặt cho mọi
    mục là an toàn.
    """

    def __init__(self, path: Path):
        self.zip = zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9)
        self.count = 0

    def add_bytes(self, arcname: str, data: bytes, executable: bool = False) -> None:
        # Chốt chặn: không một tên nào ngoài ASCII được lọt vào gói. Xem
        # ascii_layer_name về chuyện tar.exe của Windows bỏ qua tệp tên có dấu.
        if not arcname.isascii():
            raise SystemExit(f"tên tệp không phải ASCII, sẽ mất khi giải nén trên Windows: {arcname}")
        info = zipfile.ZipInfo(f"{TOP}/{arcname}", date_time=(2026, 9, 18, 0, 0, 0))
        info.create_system = 3
        info.external_attr = ((0o755 if executable else 0o644) | 0o100000) << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        self.zip.writestr(info, data)
        self.count += 1

    def add_file(self, arcname: str, path: Path) -> None:
        name = Path(arcname).name
        data = normalise(name, path.read_bytes())
        self.add_bytes(arcname, data, executable=name in EXECUTABLE)

    def add_tree(self, arcroot: str, folder: Path) -> None:
        for path in sorted(folder.rglob("*")):
            if path.is_dir() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            self.add_file(f"{arcroot}/{path.relative_to(folder).as_posix()}", path)

    def close(self) -> None:
        self.zip.close()


def main() -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    print("Kiểm tra nguyên liệu")
    installers = python_installers()
    bounds = boundary_zips()

    out = DIST / f"easy-map-{VERSION}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    print(f"\nĐóng gói {out.relative_to(ROOT)}")
    pkg = Package(out)

    # bộ cài và tệp đọc-tôi
    pkg.add_file("CAI-DAT-WINDOWS.bat", SRC / "CAI-DAT-WINDOWS.bat")
    pkg.add_file("CAI-DAT-MACOS.command", SRC / "CAI-DAT-MACOS.command")
    pkg.add_file("DOC-TRUOC.txt", SRC / "DOC-TRUOC.txt")

    # tài liệu hướng dẫn, để đọc được ngay trong thư mục giải nén kể cả khi mất mạng
    guide_md = ROOT / "docs" / "HUONG-DAN-CAI-DAT-GOI-ZIP.md"
    guide_pdf = ROOT / "docs" / "easy-map-huong-dan-goi-zip.pdf"
    if not guide_pdf.exists():
        raise SystemExit(f"thiếu {guide_pdf.relative_to(ROOT)}; dựng .docx rồi xuất PDF trước")
    if guide_pdf.stat().st_mtime < guide_md.stat().st_mtime:
        print(f"  [lưu ý] {guide_pdf.name} cũ hơn {guide_md.name}: gói sẽ mang bản hướng dẫn cũ")
    pkg.add_file("HUONG-DAN-CAI-DAT.pdf", guide_pdf)
    for name in ["cai-dat-windows.ps1", "cai-dat-macos.sh", "chuan_bi_skill.py", "requirements.txt"]:
        pkg.add_file(f"cai-dat/{name}", SRC / name)
    for name, path in installers.items():
        pkg.add_file(f"cai-dat/python/{name}", path)

    # gói kỹ năng
    skill = ROOT / "skills" / "easy-map"
    for part in SKILL_PARTS:
        path = skill / part
        if path.is_dir():
            pkg.add_tree(f"skills/easy-map/{part}", path)
        elif path.exists():
            pkg.add_file(f"skills/easy-map/{part}", path)

    # ranh giới: giải nén sẵn, để bộ máy đọc được ngay trong thư mục giải nén
    pkg.add_file("shapefiles/README.md", ROOT / "shapefiles" / "README.md")
    for zpath in bounds:
        with zipfile.ZipFile(zpath) as z:
            for item in z.infolist():
                if item.is_dir():
                    continue
                pkg.add_bytes(f"shapefiles/{ascii_layer_name(item.filename)}", z.read(item))

    # hai thư mục làm việc, mỗi thư mục một tệp đọc-tôi để nó tồn tại sau khi giải nén
    pkg.add_file("input/README.txt", SRC / "input-README.txt")
    pkg.add_file("output/README.txt", SRC / "output-README.txt")
    pkg.close()

    size = out.stat().st_size / 1e6
    print(f"  {pkg.count} tệp, {size:.1f} MB")
    print(f"  SHA-256 {sha256(out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
