@echo off
rem ------------------------------------------------------------------
rem  Cai dat easy-map tren Windows. Nhap dup vao tep nay.
rem
rem  Tep nay chi goi bo cai that (cai-dat\cai-dat-windows.ps1) voi
rem  -ExecutionPolicy Bypass cho rieng lan chay nay: nhap dup mot tep .ps1
rem  chi mo ra Notepad, con chay no thang thi bi chinh sach thuc thi chan.
rem  Khong thay doi thiet lap bao mat nao cua may.
rem
rem  Chi dung ky tu ASCII: cmd.exe doc tep .bat theo bang ma OEM.
rem ------------------------------------------------------------------
title Cai dat easy-map
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0cai-dat\cai-dat-windows.ps1" %*
set "EXITCODE=%ERRORLEVEL%"
echo.
pause
exit /b %EXITCODE%
