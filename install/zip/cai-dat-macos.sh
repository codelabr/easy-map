#!/bin/bash
# Bộ cài easy-map từ gói zip, dành cho macOS.
#
# Không tải hay chạy bất kỳ đoạn mã nào từ internet. Mọi thứ cần chạy đều nằm
# sẵn trong gói: bộ cài Python chính thức của python.org, gói kỹ năng, dữ liệu
# ranh giới. Mạng chỉ cần một lần, để pip tải các thư viện Python từ PyPI.
#
# Thứ tự công việc:
#   1. Gỡ cờ cách ly (quarantine) khỏi các tệp trong gói
#   2. Nhận diện trợ lý AI và hỏi cần cài cho trợ lý nào
#   3. Tìm Python 3.13; chưa có thì mở bộ cài đóng gói sẵn của python.org
#   4. Dựng môi trường Python riêng cho easy-map và cài thư viện
#   5. Chép gói kỹ năng cho từng trợ lý, trỏ lệnh vào môi trường đó
#   6. Kiểm tra dữ liệu ranh giới trong gói
#   7. Chạy thử engine để xác nhận mọi thứ khớp nhau
#
# Chạy lại bao nhiêu lần cũng được: bước nào đã xong thì bỏ qua.
#
#   bash cai-dat-macos.sh [--targets codex,claude] [--quiet] [--home THƯ-MỤC]
#
# --home chỉ dùng khi kiểm thử: thay thư mục tài khoản cho phần chép skill và
# môi trường Python, và không sửa tệp cấu hình shell.

set -uo pipefail

SKILL_NAME="easy-map"
PY_WANT="3.13"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # .../easy-map/cai-dat
ROOT="$(dirname "$HERE")"                                # .../easy-map
SOURCE="$ROOT/skills/$SKILL_NAME"
BOUNDS="$ROOT/shapefiles"
TARGETS=""
QUIET=0
USER_HOME="$HOME"
TEST_MODE=0
TOTAL=7

while [ $# -gt 0 ]; do
  case "$1" in
    --targets) TARGETS="$2"; shift 2 ;;
    --quiet)   QUIET=1; shift ;;
    --home)    USER_HOME="$2"; TEST_MODE=1; shift 2 ;;
    *) printf 'Tham số không rõ: %s\n' "$1"; exit 2 ;;
  esac
done

EASY_DIR="$USER_HOME/.easy-map"
VENV_DIR="$EASY_DIR/venv"
VENV_PY="$VENV_DIR/bin/python"

# --- hiển thị ---------------------------------------------------------------
if [ -t 1 ]; then
  CYAN=$'\033[36m'; GREEN=$'\033[32m'; YELLOW=$'\033[33m'; RED=$'\033[31m'; RESET=$'\033[0m'
else
  CYAN=""; GREEN=""; YELLOW=""; RED=""; RESET=""
fi
step() { printf '\n%s[%s/%s] %s%s\n' "$CYAN" "$1" "$TOTAL" "$2" "$RESET"; }
ok()   { printf '%s  [xong]   %s%s\n' "$GREEN" "$1" "$RESET"; }
info() { printf '           %s\n' "$1"; }
warn() { printf '%s  [lưu ý]  %s%s\n' "$YELLOW" "$1" "$RESET"; }
stop_with() {
  printf '\n%s  [LỖI]    %s%s\n' "$RED" "$1" "$RESET"
  shift
  for hint in "$@"; do printf '%s           %s%s\n' "$YELLOW" "$hint" "$RESET"; done
  printf '\n%sCài đặt CHƯA hoàn tất. Xem mục "Xử lý tình huống" trong tài liệu hướng dẫn.%s\n' "$RED" "$RESET"
  exit 1
}
ask_yes() {
  [ "$QUIET" = 1 ] && return 0
  local answer
  read -r -p "  $1 [C/k] " answer
  case "$answer" in ""|[CcYy]*) return 0 ;; *) return 1 ;; esac
}

# Phiên bản của một trình thông dịch, hoặc rỗng nếu không dùng được.
py_version() {
  "$1" -c 'import sys;print(sys.version.split()[0])' 2>/dev/null
}

printf '\n%s================================================================%s\n' "$CYAN" "$RESET"
printf '%s  CÀI ĐẶT EASY-MAP%s\n' "$CYAN" "$RESET"
printf '%s================================================================%s\n' "$CYAN" "$RESET"
info "Gói cài đặt: $ROOT"
[ "$TEST_MODE" = 1 ] && warn "Chế độ kiểm thử: thư mục tài khoản thay bằng $USER_HOME"

# --- 1. gỡ cờ cách ly ---------------------------------------------------------
step 1 "Chuẩn bị gói cài đặt"
[ -f "$SOURCE/SKILL.md" ] || stop_with "Không tìm thấy gói kỹ năng trong thư mục skills/easy-map." \
  "Hãy giải nén TOÀN BỘ tệp zip rồi chạy CAI-DAT-MACOS.command từ thư mục vừa giải nén."
# Tệp tải từ internet mang cờ com.apple.quarantine; bộ cài Python mang cờ này sẽ
# bị Gatekeeper hỏi lại giữa chừng. Gỡ cho cả gói trước khi dùng.
xattr -dr com.apple.quarantine "$ROOT" 2>/dev/null || true
ok "Gói cài đặt đầy đủ"

# --- 2. trợ lý AI -------------------------------------------------------------
step 2 "Tìm trợ lý AI trên máy"
present() {  # $1 = lệnh, $2 = thư mục cấu hình
  command -v "$1" >/dev/null 2>&1 || [ -d "$USER_HOME/$2" ]
}
HAS_CODEX=0; HAS_CLAUDE=0
if present codex .codex; then HAS_CODEX=1; ok "Tìm thấy ChatGPT desktop"; else info "Chưa thấy ChatGPT desktop"; fi
if present claude .claude; then HAS_CLAUDE=1; ok "Tìm thấy Claude Code"; else info "Chưa thấy Claude Code"; fi

if [ -z "$TARGETS" ]; then
  if [ "$HAS_CODEX" = 0 ] && [ "$HAS_CLAUDE" = 0 ]; then
    warn "Chưa thấy ChatGPT desktop hay Claude Code trên máy."
    info "easy-map cần một trong hai trợ lý này (xem mục 2 của tài liệu hướng dẫn)."
    ask_yes "Vẫn cài sẵn cho cả hai để dùng sau khi cài trợ lý?" ||
      stop_with "Chưa có trợ lý AI nào để cài kỹ năng." "Cài ChatGPT desktop và mở phần Codex một lần, hoặc cài Claude Code, rồi chạy lại bộ cài này."
    TARGETS="codex,claude"
  elif [ "$HAS_CODEX" = 1 ] && [ "$HAS_CLAUDE" = 1 ] && [ "$QUIET" = 0 ]; then
    printf '\n  Cài kỹ năng cho trợ lý nào?\n    1) ChatGPT desktop\n    2) Claude Code\n    3) Cả hai\n'
    read -r -p "  Nhập số rồi nhấn Enter (để trống = cả hai): " answer
    case "$answer" in
      1) TARGETS="codex" ;;
      2) TARGETS="claude" ;;
      *) TARGETS="codex,claude" ;;
    esac
  else
    TARGETS=""
    [ "$HAS_CODEX" = 1 ] && TARGETS="codex"
    [ "$HAS_CLAUDE" = 1 ] && TARGETS="${TARGETS:+$TARGETS,}claude"
  fi
fi
info "Sẽ cài cho: $TARGETS"

# --- 3. python ----------------------------------------------------------------
step 3 "Kiểm tra Python $PY_WANT"
# Chỉ nhận đúng 3.13: bộ thư viện ghim trong requirements.txt đã được kiểm thử
# trên 3.13, và pandas 3 / numpy 2.5 không còn chạy trên Python cũ hơn.
# /usr/bin/python3 của macOS là bản 3.9 kèm Command Line Tools, và gọi nó khi
# chưa cài CLT sẽ bật hộp thoại chặn cả bộ cài — nên không bao giờ hỏi tới nó.
BASE_PY=""
VENV_OK=0
if [ -x "$VENV_PY" ]; then
  v="$(py_version "$VENV_PY")"
  case "$v" in "$PY_WANT".*) VENV_OK=1 ;; esac
fi

if [ "$VENV_OK" = 1 ]; then
  ok "Môi trường của easy-map đã có sẵn (Python $v)"
else
  for c in "/Library/Frameworks/Python.framework/Versions/$PY_WANT/bin/python$PY_WANT" \
           "/opt/homebrew/bin/python$PY_WANT" "/usr/local/bin/python$PY_WANT" \
           "$(command -v "python$PY_WANT" 2>/dev/null || true)"; do
    [ -n "$c" ] && [ -x "$c" ] || continue
    v="$(py_version "$c")"
    case "$v" in "$PY_WANT".*) BASE_PY="$c"; break ;; esac
  done

  if [ -n "$BASE_PY" ]; then
    ok "Tìm thấy Python $v"
    info "$BASE_PY"
  else
    PKG="$(ls "$HERE"/python/python-"$PY_WANT"*-macos*.pkg 2>/dev/null | head -1)"
    [ -n "$PKG" ] || stop_with "Máy chưa có Python 3.13 và gói cài đặt thiếu bộ cài Python." \
      "Tải lại gói zip và giải nén đầy đủ."
    info "Chưa có Python $PY_WANT. Sẽ mở bộ cài chính thức của python.org: $(basename "$PKG")"
    info "Bấm Tiếp tục / Đồng ý / Cài đặt, nhập mật khẩu máy Mac khi được hỏi,"
    info "rồi ĐÓNG cửa sổ bộ cài Python khi xong. Bộ cài easy-map sẽ tự chạy tiếp."
    ask_yes "Mở bộ cài Python ngay bây giờ?" ||
      stop_with "easy-map không chạy được khi chưa có Python." "Chạy lại bộ cài khi sẵn sàng."
    # open -W: chờ tới khi cửa sổ Installer đóng lại. Dùng bộ cài có giao diện
    # thay vì 'sudo installer' vì người dùng quen nhập mật khẩu vào hộp thoại
    # hơn là gõ vào Terminal mà không thấy ký tự nào hiện ra.
    open -W "$PKG"
    BASE_PY="/Library/Frameworks/Python.framework/Versions/$PY_WANT/bin/python$PY_WANT"
    v="$(py_version "$BASE_PY")"
    case "$v" in
      "$PY_WANT".*) ok "Đã cài Python $v" ;;
      *) stop_with "Chưa thấy Python $PY_WANT sau khi đóng bộ cài." \
           "Có thể bộ cài bị huỷ giữa chừng. Nhấp đúp tệp trong cai-dat/python để cài lại," \
           "rồi chạy lại CAI-DAT-MACOS.command." ;;
    esac
  fi
fi

# --- 4. môi trường riêng + thư viện ---------------------------------------
step 4 "Dựng môi trường Python riêng và cài thư viện"
if [ "$VENV_OK" = 0 ]; then
  mkdir -p "$EASY_DIR"
  rm -rf "$VENV_DIR"
  "$BASE_PY" -m venv "$VENV_DIR" && [ -x "$VENV_PY" ] ||
    stop_with "Không tạo được môi trường Python riêng." "$VENV_DIR"
  ok "Đã tạo môi trường tại $VENV_DIR"
fi

info "Đang tải và cài thư viện (khoảng 130 MB, cần mạng; lần sau chạy lại sẽ nhanh)..."
"$VENV_PY" -m pip install --upgrade pip --disable-pip-version-check --no-input
# --only-binary: chỉ nhận bản đã biên dịch sẵn. Không có dòng này, một thư viện
# thiếu bản dựng sẵn sẽ bị biên dịch từ mã nguồn và thất bại với một thông báo
# về trình biên dịch C mà người dùng không thể làm gì được.
"$VENV_PY" -m pip install --only-binary=:all: --disable-pip-version-check --no-input \
  -r "$HERE/requirements.txt" ||
  stop_with "Không cài được thư viện Python." \
    "Thường do mạng: máy không vào được pypi.org, hoặc mạng cơ quan chặn/giám sát kết nối." \
    "Kiểm tra kết nối internet rồi chạy lại CAI-DAT-MACOS.command." \
    "Nếu dùng mạng cơ quan, nhờ bộ phận IT cho phép truy cập pypi.org và files.pythonhosted.org."
[ "$("$VENV_PY" -c 'import pandas, openpyxl, xlrd, geopandas, pyogrio, shapely, matplotlib, mapclassify, rapidfuzz; print(1)' 2>/dev/null)" = 1 ] ||
  stop_with "Thư viện đã cài nhưng không nạp được." "Chạy lại bộ cài."
ok "Đã cài đủ thư viện"

# --- 5. chép gói kỹ năng ------------------------------------------------------
step 5 "Cài kỹ năng easy-map cho trợ lý"
PY_TOKEN="$VENV_PY"
case "$PY_TOKEN" in *" "*) PY_TOKEN="\"$PY_TOKEN\"" ;; esac

IFS=',' read -ra CHOSEN <<< "$TARGETS"
for key in "${CHOSEN[@]}"; do
  case "$key" in
    codex)  dir="$USER_HOME/.codex";  label="ChatGPT desktop" ;;
    claude) dir="$USER_HOME/.claude"; label="Claude Code" ;;
    *) continue ;;
  esac
  dest="$dir/skills/$SKILL_NAME"
  rm -rf "$dest"
  mkdir -p "$dest"
  for part in SKILL.md scripts assets references agents; do
    [ -e "$SOURCE/$part" ] && cp -R "$SOURCE/$part" "$dest/"
  done
  find "$dest" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
  "$VENV_PY" "$HERE/chuan_bi_skill.py" --skill-dir "$dest" --python "$PY_TOKEN" >/dev/null ||
    stop_with "Không chuẩn bị được kỹ năng cho $label." "$dest"
  ok "Đã cài cho $label"
  info "$dest"
done

# --- 6. ranh giới hành chính -------------------------------------------------
step 6 "Kiểm tra dữ liệu ranh giới"
layers="$(find "$BOUNDS" -maxdepth 3 -type f \( -name '*.shp' -o -name '*.geojson' -o -name '*.json' -o -name '*.kml' \) 2>/dev/null | wc -l | tr -d ' ')"
[ "$layers" -gt 0 ] || stop_with "Thư mục shapefiles trong gói không có dữ liệu ranh giới." \
  "Tải lại gói zip và giải nén đầy đủ."
# KHÔNG ghi đường dẫn này vào tệp khởi động của shell. Người dùng làm việc ngay
# trong thư mục easy-map, và bộ máy tự tìm shapefiles/ trong thư mục làm việc.
# Một đường dẫn ghi thêm chỉ chết đi khi thư mục bị chuyển chỗ -- và bộ máy cố ý
# từ chối đường dẫn đã chết (tests/test_run_folder.py). Không ghi thì chỉ cần
# trỏ lại project là đủ. Dòng export cũ do lần cài trước ghi mà nay đã chết thì
# dọn đi, vì nó chặn đúng chỗ ấy.
if [ "$TEST_MODE" = 0 ]; then
  for profile in "$HOME/.zshrc" "$HOME/.bash_profile"; do
    [ -f "$profile" ] || continue
    old="$(sed -n 's/^export EASY_MAP_SHAPEFILES="\(.*\)"$/\1/p' "$profile" | tail -1)"
    if [ -n "$old" ] && [ ! -d "$old" ]; then
      tmp="$(mktemp)"
      grep -v '^export EASY_MAP_SHAPEFILES=' "$profile" > "$tmp" && cat "$tmp" > "$profile"
      rm -f "$tmp"
      ok "Đã bỏ đường dẫn ranh giới cũ không còn tồn tại: $old"
    fi
  done
fi
# Chỉ trong tiến trình này, để bước 7 kiểm tra đúng bộ ranh giới của gói.
export EASY_MAP_SHAPEFILES="$BOUNDS"
ok "$layers lớp ranh giới tại $BOUNDS"

# --- 7. chạy thử --------------------------------------------------------------
step 7 "Chạy thử easy-map"
summary="$("$VENV_PY" "$SOURCE/scripts/easy_map.py" list --project-root "$ROOT" --messages vi 2>/dev/null |
  "$VENV_PY" -c '
import sys, json
d = json.load(sys.stdin)
for name, c in (d.get("country") or {}).items():
    tiers = ["%s %s" % (t["unit_count"], t["folder"]) for t in c.get("tiers", [])]
    print(name + ": " + ", ".join(tiers))
' 2>/dev/null)"
[ -n "$summary" ] || stop_with "easy-map không chạy được lệnh kiểm tra." \
  "Chạy lại bộ cài; nếu vẫn lỗi, gửi ảnh chụp cửa sổ này."
while IFS= read -r l; do ok "$l"; done <<< "$summary"

printf '\n%s================================================================%s\n' "$GREEN" "$RESET"
printf '%s  CÀI ĐẶT HOÀN TẤT%s\n' "$GREEN" "$RESET"
printf '%s================================================================%s\n\n' "$GREEN" "$RESET"
printf '  Bước tiếp theo với ChatGPT desktop:\n'
printf '    1. Thoát hẳn ChatGPT desktop (⌘Q) rồi mở lại, chọn Codex ở menu góc trên bên trái.\n'
printf '    2. Tạo project gắn với thư mục dưới đây (tài liệu hướng dẫn, mục 5):\n'
printf '         %s\n' "$ROOT"
printf '    3. Trong project, đính kèm tệp Excel và nêu yêu cầu, ví dụ:\n'
printf '         Vẽ bản đồ tỷ lệ điều trị ARV theo tỉnh từ tệp này.\n\n'
printf '  Dùng Claude Code: mở cửa sổ Terminal MỚI, gõ  cd "%s"  rồi gõ  claude\n' "$ROOT"
exit 0
