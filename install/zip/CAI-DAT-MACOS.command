#!/bin/bash
# Cài đặt easy-map trên macOS. Nhấp đúp vào tệp này.
#
# Tệp này chỉ gọi bộ cài thật (cai-dat/cai-dat-macos.sh) bằng bash, rồi giữ
# cửa sổ Terminal mở để đọc được kết quả. Lần đầu mở, macOS có thể chặn vì tệp
# tải từ internet — xem mục "Chạy bộ cài" trong tài liệu hướng dẫn.
cd "$(dirname "$0")" || exit 1
bash "cai-dat/cai-dat-macos.sh" "$@"
code=$?
echo
read -r -p "Nhấn Enter để đóng cửa sổ này..." _
exit $code
