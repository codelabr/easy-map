<#
.SYNOPSIS
  Bộ cài easy-map từ gói zip, dành cho Windows.

.DESCRIPTION
  Không tải hay chạy bất kỳ đoạn mã nào từ internet. Mọi thứ cần chạy đều nằm
  sẵn trong gói: bộ cài Python chính thức của python.org, gói kỹ năng, dữ liệu
  ranh giới. Mạng chỉ cần một lần, để pip tải các thư viện Python từ PyPI.

  Thứ tự công việc:
    1. Gỡ cờ "tải từ internet" khỏi các tệp trong gói
    2. Nhận diện trợ lý AI và hỏi cần cài cho trợ lý nào
    3. Tìm Python 3.13; chưa có thì cài bản đóng gói sẵn, cho riêng tài khoản
    4. Dựng môi trường Python riêng cho easy-map và cài thư viện
    5. Chép gói kỹ năng cho từng trợ lý, trỏ lệnh vào môi trường đó
    6. Kiểm tra dữ liệu ranh giới trong gói
    7. Chạy thử engine để xác nhận mọi thứ khớp nhau

  Không cần quyền quản trị. Chạy lại bao nhiêu lần cũng được: bước nào đã xong
  thì bỏ qua.

  Tệp này PHẢI được lưu UTF-8 CÓ BOM. Windows PowerShell 5.1 đọc tệp .ps1 không
  có BOM theo bảng mã ANSI, làm hỏng toàn bộ chữ tiếng Việt và cả cú pháp.

.PARAMETER TargetHome
  Chỉ dùng khi kiểm thử: thay thư mục tài khoản bằng thư mục này cho phần chép
  skill và môi trường Python, và không ghi biến môi trường của tài khoản.
#>
[CmdletBinding()]
param(
  [string[]] $Targets,
  [switch]   $Quiet,
  [string]   $TargetHome
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
$OutputEncoding = [Text.Encoding]::UTF8
# Mọi tiến trình Python con in ra UTF-8, để chữ tiếng Việt đọc về không vỡ.
$env:PYTHONUTF8 = '1'

$SkillName = 'easy-map'
$PyWant    = '3.13'
$Here      = $PSScriptRoot                    # ...\easy-map\cai-dat
$Root      = Split-Path -Parent $Here         # ...\easy-map
$Source    = Join-Path $Root "skills\$SkillName"
$Bounds    = Join-Path $Root 'shapefiles'
$TestMode  = [bool] $TargetHome
$UserHome  = if ($TestMode) { [IO.Path]::GetFullPath($TargetHome) } else {
               [Environment]::GetFolderPath('UserProfile') }
$EasyDir   = Join-Path $UserHome '.easy-map'
$VenvDir   = Join-Path $EasyDir 'venv'
$VenvPy    = Join-Path $VenvDir 'Scripts\python.exe'
$PyHome    = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313'
$Total     = 7

# --- hiển thị ---------------------------------------------------------------
function Step([int] $n, [string] $title) {
  Write-Host ''
  Write-Host ("[{0}/{1}] {2}" -f $n, $Total, $title) -ForegroundColor Cyan
}
function Ok([string] $text)   { Write-Host ("  [xong]   {0}" -f $text) -ForegroundColor Green }
function Info([string] $text) { Write-Host ("           {0}" -f $text) }
function Warn([string] $text) { Write-Host ("  [lưu ý]  {0}" -f $text) -ForegroundColor Yellow }
function Stop-With([string] $text, [string[]] $hint) {
  Write-Host ''
  Write-Host ("  [LỖI]    {0}" -f $text) -ForegroundColor Red
  foreach ($h in $hint) { Write-Host ("           {0}" -f $h) -ForegroundColor Yellow }
  Write-Host ''
  Write-Host 'Cài đặt CHƯA hoàn tất. Xem mục "Xử lý tình huống" trong tài liệu hướng dẫn.' -ForegroundColor Red
  exit 1
}
function Ask-Yes([string] $question) {
  if ($Quiet) { return $true }
  $answer = Read-Host ("  {0} [C/k]" -f $question)
  return [string]::IsNullOrWhiteSpace($answer) -or $answer -match '^\s*[CcYy]'
}

# --- chạy chương trình ngoài ------------------------------------------------
# Chạy trong CÙNG cửa sổ để thanh tiến độ của pip hiện đúng, và đọc mã thoát
# từ đối tượng tiến trình. Gọi bằng '&' trong một hàm thì đầu ra bị nuốt thành
# giá trị trả về; còn khi $ErrorActionPreference là 'Stop', một dòng cảnh báo
# pip in ra stderr cũng đủ làm Windows PowerShell 5.1 dừng cả bộ cài.
function Invoke-Tool([string] $Exe, [string[]] $Arguments) {
  $line = ($Arguments | ForEach-Object {
             if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ }
           }) -join ' '
  $p = Start-Process -FilePath $Exe -ArgumentList $line -NoNewWindow -Wait -PassThru
  return $p.ExitCode
}

# Phiên bản của một trình thông dịch, hoặc $null nếu không dùng được. Đoạn mã
# không chứa dấu ngoặc kép: PowerShell bỏ ngoặc kép khi chuyển tham số cho
# chương trình ngoài, và đoạn mã có ngoặc kép sẽ thành lỗi cú pháp Python.
function Get-PyInfo([string] $Exe, [string[]] $Pre = @()) {
  $prior = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    $out = & $Exe @($Pre + @('-c', 'import sys;print(sys.version.split()[0]);print(sys.executable)')) 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
    # PowerShell trả đầu ra của chương trình ngoài thành mảng, mỗi dòng một phần tử
    $lines = @($out | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
    if ($lines.Count -lt 2) { return $null }
    [pscustomobject]@{ Version = $lines[0]; Path = $lines[1] }
  } catch { return $null } finally { $ErrorActionPreference = $prior }
}

Write-Host ''
Write-Host '================================================================' -ForegroundColor Cyan
Write-Host '  CÀI ĐẶT EASY-MAP' -ForegroundColor Cyan
Write-Host '================================================================' -ForegroundColor Cyan
Info ("Gói cài đặt: {0}" -f $Root)
if ($TestMode) { Warn ("Chế độ kiểm thử: thư mục tài khoản thay bằng {0}" -f $UserHome) }

# --- 1. gỡ cờ tải từ internet ----------------------------------------------
Step 1 'Chuẩn bị gói cài đặt'
if (-not (Test-Path (Join-Path $Source 'SKILL.md'))) {
  Stop-With 'Không tìm thấy gói kỹ năng trong thư mục skills\easy-map.' @(
    'Hãy giải nén TOÀN BỘ tệp zip rồi chạy CAI-DAT-WINDOWS.bat từ thư mục vừa giải nén,',
    'không chạy trực tiếp từ bên trong tệp zip.')
}
# Tệp tải về từ Google Drive mang "Mark of the Web". Bộ cài Python có cờ này sẽ
# bật hộp thoại cảnh báo bảo mật giữa chừng; gỡ cờ cho cả gói trước khi dùng.
$unblocked = 0
Get-ChildItem $Root -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {
  if (Get-Item $_.FullName -Stream 'Zone.Identifier' -ErrorAction SilentlyContinue) {
    Unblock-File $_.FullName -ErrorAction SilentlyContinue
    $unblocked++
  }
}
if ($unblocked) { Ok ("Đã cho phép chạy {0} tệp tải về từ internet" -f $unblocked) } else { Ok 'Gói cài đặt đầy đủ' }

# --- 2. trợ lý AI -------------------------------------------------------------
Step 2 'Tìm trợ lý AI trên máy'
function Find-Assistant([string] $Key, [string] $Command, [string] $Folder, [string] $Label) {
  $dir = Join-Path $UserHome $Folder
  $onPath = $null -ne (Get-Command $Command -ErrorAction SilentlyContinue)
  [pscustomobject]@{
    Key = $Key; Label = $Label; Directory = $dir
    # Một trong hai dấu hiệu là đủ: lệnh có thể chưa vào PATH khi trợ lý được
    # cài dạng ứng dụng, còn thư mục cấu hình chỉ xuất hiện sau lần chạy đầu.
    Present = $onPath -or (Test-Path $dir)
  }
}
$assistants = @(
  (Find-Assistant 'codex'  'codex'  '.codex'  'ChatGPT desktop'),
  (Find-Assistant 'claude' 'claude' '.claude' 'Claude Code')
)
foreach ($a in $assistants) {
  if ($a.Present) { Ok ("Tìm thấy {0}" -f $a.Label) }
  else { Info ("Chưa thấy {0}" -f $a.Label) }
}

if ($Targets) {
  $Targets = @($Targets -split ',' | ForEach-Object { $_.Trim().ToLower() } | Where-Object { $_ })
} else {
  $present = @($assistants | Where-Object { $_.Present })
  if ($present.Count -eq 0) {
    Warn 'Chưa thấy ChatGPT desktop hay Claude Code trên máy.'
    Info 'easy-map cần một trong hai trợ lý này (xem mục 2 của tài liệu hướng dẫn).'
    if (-not (Ask-Yes 'Vẫn cài sẵn cho cả hai để dùng sau khi cài trợ lý?')) {
      Stop-With 'Chưa có trợ lý AI nào để cài kỹ năng.' @('Cài ChatGPT desktop và mở phần Codex một lần, hoặc cài Claude Code, rồi chạy lại bộ cài này.')
    }
    $Targets = @('codex', 'claude')
  } elseif ($present.Count -eq 1 -or $Quiet) {
    $Targets = @($present.Key)
  } else {
    Write-Host ''
    Write-Host '  Cài kỹ năng cho trợ lý nào?'
    Write-Host '    1) ChatGPT desktop'
    Write-Host '    2) Claude Code'
    Write-Host '    3) Cả hai'
    $answer = Read-Host '  Nhập số rồi nhấn Enter (để trống = cả hai)'
    switch -Regex ($answer.Trim()) {
      '^1$'   { $Targets = @('codex') }
      '^2$'   { $Targets = @('claude') }
      default { $Targets = @('codex', 'claude') }
    }
  }
}
Info ("Sẽ cài cho: {0}" -f (($assistants | Where-Object { $_.Key -in $Targets }).Label -join ', '))

# --- 3. python ----------------------------------------------------------------
Step 3 ("Kiểm tra Python {0}" -f $PyWant)
# Chỉ nhận đúng 3.13: bộ thư viện ghim trong requirements.txt đã được kiểm thử
# trên 3.13, và pandas 3 / numpy 2.5 không còn chạy trên Python cũ hơn. Python
# khác đã có trên máy được để nguyên, không đụng tới.
#
# Bỏ qua bản Python của Microsoft Store (đường dẫn chứa WindowsApps): nó chạy
# trong hộp cát và ghi file vào chỗ khác với chỗ nó báo, dễ làm môi trường ảo
# hỏng theo những cách rất khó lần ra.
$basePy = $null
$venvOk = $false
if (Test-Path $VenvPy) {
  $v = Get-PyInfo $VenvPy
  if ($v -and $v.Version.StartsWith("$PyWant.")) { $venvOk = $true }
}

if ($venvOk) {
  Ok ("Môi trường của easy-map đã có sẵn (Python {0})" -f $v.Version)
} else {
  $candidates = @(
    @{ Exe = (Join-Path $PyHome 'python.exe'); Pre = @() },
    @{ Exe = (Join-Path $env:ProgramFiles 'Python313\python.exe'); Pre = @() },
    @{ Exe = 'py'; Pre = @('-3.13') },
    @{ Exe = 'python'; Pre = @() },
    @{ Exe = 'python3'; Pre = @() }
  )
  foreach ($c in $candidates) {
    if (-not (Get-Command $c.Exe -ErrorAction SilentlyContinue) -and -not (Test-Path $c.Exe)) { continue }
    $info = Get-PyInfo $c.Exe $c.Pre
    if (-not $info) { continue }
    if ($info.Path -match '\\WindowsApps\\') { continue }
    if ($info.Version.StartsWith("$PyWant.")) { $basePy = $info.Path; break }
  }

  if ($basePy) {
    Ok ("Tìm thấy Python {0}" -f (Get-PyInfo $basePy).Version)
    Info $basePy
  } else {
    $installer = Get-ChildItem (Join-Path $Here 'python') -Filter "python-$PyWant*-amd64.exe" -ErrorAction SilentlyContinue |
                 Select-Object -First 1
    if (-not $installer) {
      Stop-With 'Máy chưa có Python 3.13 và gói cài đặt thiếu bộ cài Python.' @(
        'Tải lại gói zip và giải nén đầy đủ.')
    }
    Info ("Chưa có Python {0}. Sẽ cài {1} cho riêng tài khoản này" -f $PyWant, $installer.Name)
    Info '(không cần quyền quản trị, không ảnh hưởng Python khác trên máy).'
    if (-not (Ask-Yes 'Cài Python ngay bây giờ?')) {
      Stop-With 'easy-map không chạy được khi chưa có Python.' @('Chạy lại bộ cài khi sẵn sàng.')
    }
    Info 'Đang cài Python, mất khoảng 1-2 phút...'
    # InstallAllUsers=0: cài cho riêng tài khoản, không bật hộp thoại quyền quản
    # trị. Include_launcher=0: trình khởi chạy 'py' mặc định cài cho mọi tài
    # khoản, tức là có cần quyền quản trị. PrependPath=0: không sửa PATH của
    # người dùng; easy-map luôn gọi Python bằng đường dẫn đầy đủ.
    $code = Invoke-Tool $installer.FullName @(
      '/quiet', 'InstallAllUsers=0', 'PrependPath=0', 'Include_launcher=0',
      'Include_test=0', 'Include_doc=0', 'Shortcuts=0', "TargetDir=$PyHome")
    if ($code -ne 0 -and $code -ne 3010) {
      Stop-With ("Bộ cài Python báo lỗi (mã {0})." -f $code) @(
        'Thử nhấp đúp trực tiếp vào tệp trong cai-dat\python để cài bằng tay,',
        'chọn "Install Now", rồi chạy lại CAI-DAT-WINDOWS.bat.')
    }
    $basePy = Join-Path $PyHome 'python.exe'
    $info = Get-PyInfo $basePy
    if (-not $info) { Stop-With 'Đã chạy bộ cài Python nhưng không tìm thấy python.exe sau đó.' @($basePy) }
    Ok ("Đã cài Python {0}" -f $info.Version)
  }
}

# --- 4. môi trường riêng + thư viện ---------------------------------------
Step 4 'Dựng môi trường Python riêng và cài thư viện'
if (-not $venvOk) {
  New-Item -ItemType Directory -Force $EasyDir | Out-Null
  if (Test-Path $VenvDir) { Remove-Item -Recurse -Force $VenvDir }
  $code = Invoke-Tool $basePy @('-m', 'venv', $VenvDir)
  if ($code -ne 0 -or -not (Test-Path $VenvPy)) {
    Stop-With 'Không tạo được môi trường Python riêng.' @($VenvDir)
  }
  Ok ("Đã tạo môi trường tại {0}" -f $VenvDir)
}

Info 'Đang tải và cài thư viện (khoảng 130 MB, cần mạng; lần sau chạy lại sẽ nhanh)...'
$pipCommon = @('--disable-pip-version-check', '--no-input')
$null = Invoke-Tool $VenvPy (@('-m', 'pip', 'install', '--upgrade', 'pip') + $pipCommon)
# --only-binary: chỉ nhận bản đã biên dịch sẵn. Không có dòng này, một thư viện
# thiếu bản dựng sẵn sẽ bị biên dịch từ mã nguồn và thất bại với một thông báo
# về trình biên dịch C mà người dùng không thể làm gì được.
$code = Invoke-Tool $VenvPy (@('-m', 'pip', 'install', '--only-binary=:all:',
                               '-r', (Join-Path $Here 'requirements.txt')) + $pipCommon)
if ($code -ne 0) {
  Stop-With 'Không cài được thư viện Python.' @(
    'Thường do mạng: máy không vào được pypi.org, hoặc mạng cơ quan chặn/giám sát kết nối.',
    'Kiểm tra kết nối internet rồi chạy lại CAI-DAT-WINDOWS.bat.',
    'Nếu dùng mạng cơ quan, nhờ bộ phận IT cho phép truy cập pypi.org và files.pythonhosted.org.')
}
$prior = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
$check = & $VenvPy -c 'import pandas, openpyxl, xlrd, geopandas, pyogrio, shapely, matplotlib, mapclassify, rapidfuzz; print(1)' 2>$null
$ErrorActionPreference = $prior
if ("$check".Trim() -ne '1') { Stop-With 'Thư viện đã cài nhưng không nạp được.' @('Chạy lại bộ cài.') }
Ok 'Đã cài đủ thư viện'

# --- 5. chép gói kỹ năng ------------------------------------------------------
Step 5 'Cài kỹ năng easy-map cho trợ lý'
# Mọi dòng lệnh trong SKILL.md sẽ mở đầu bằng đường dẫn Python này. Nếu nó có
# dấu cách (thư mục tài khoản như "C:\Users\Tuan Anh"), dòng lệnh phải bắt đầu
# bằng một chuỗi trong ngoặc kép — mà PowerShell hiểu là chữ chứ không phải lệnh,
# còn Git Bash lại không hiểu tiền tố '&' của PowerShell. Tên ngắn 8.3 không có
# dấu cách chạy được trên cả hai.
$pyToken = $VenvPy
if ($pyToken -match ' ') {
  try {
    $short = (New-Object -ComObject Scripting.FileSystemObject).GetFile($VenvPy).ShortPath
    if ($short -and $short -notmatch ' ') { $pyToken = $short }
  } catch { }
}
$pyToken = $pyToken -replace '\\', '/'
if ($pyToken -match ' ') { $pyToken = '"' + $pyToken + '"' }

$Parts = @('SKILL.md', 'scripts', 'assets', 'references', 'agents')
foreach ($a in ($assistants | Where-Object { $_.Key -in $Targets })) {
  $dest = Join-Path $a.Directory "skills\$SkillName"
  if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
  New-Item -ItemType Directory -Force $dest | Out-Null
  foreach ($part in $Parts) {
    $from = Join-Path $Source $part
    if (Test-Path $from) { Copy-Item $from $dest -Recurse -Force }
  }
  Get-ChildItem $dest -Recurse -Directory -Filter '__pycache__' |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

  $code = Invoke-Tool $VenvPy @((Join-Path $Here 'chuan_bi_skill.py'),
                               '--skill-dir', $dest, '--python', $pyToken, '--windows')
  if ($code -ne 0) { Stop-With ("Không chuẩn bị được kỹ năng cho {0}." -f $a.Label) @($dest) }
  Ok ("Đã cài cho {0}" -f $a.Label)
  Info $dest
}

# --- 6. ranh giới hành chính -------------------------------------------------
Step 6 'Kiểm tra dữ liệu ranh giới'
$layers = @(Get-ChildItem $Bounds -Recurse -Depth 3 -File -ErrorAction SilentlyContinue |
            Where-Object { @('.shp', '.geojson', '.json', '.kml') -contains $_.Extension.ToLower() })
if (-not $layers) {
  Stop-With 'Thư mục shapefiles trong gói không có dữ liệu ranh giới.' @(
    'Tải lại gói zip và giải nén đầy đủ.')
}
# KHÔNG ghi đường dẫn này vào biến môi trường. Người dùng làm việc ngay trong
# thư mục easy-map (project của ChatGPT desktop trỏ vào đó), và bộ máy tự tìm
# shapefiles\ trong thư mục làm việc. Một đường dẫn ghi thêm chỉ chết đi khi thư
# mục bị chuyển chỗ -- và bộ máy cố ý từ chối đường dẫn đã chết thay vì lặng lẽ
# dùng bộ ranh giới khác (tests/test_run_folder.py), nên chuyển thư mục là không
# vẽ được nữa. Không ghi thì chỉ cần trỏ lại project là đủ.
#
# Đường dẫn cũ do một lần cài trước ghi lại mà nay đã chết thì dọn đi, vì nó
# chặn đúng chỗ ấy.
$current = [Environment]::GetEnvironmentVariable('EASY_MAP_SHAPEFILES', 'User')
if ($current -and -not (Test-Path $current)) {
  if ($TestMode) {
    Info ("Chế độ kiểm thử: bỏ qua đường dẫn ranh giới cũ đã không còn: {0}" -f $current)
  } else {
    [Environment]::SetEnvironmentVariable('EASY_MAP_SHAPEFILES', $null, 'User')
    Ok ("Đã bỏ đường dẫn ranh giới cũ không còn tồn tại: {0}" -f $current)
  }
}
# Chỉ trong tiến trình này, để bước 7 kiểm tra đúng bộ ranh giới của gói.
$env:EASY_MAP_SHAPEFILES = $Bounds
Ok ("{0} lớp ranh giới tại {1}" -f $layers.Count, $Bounds)

# --- 7. chạy thử --------------------------------------------------------------
Step 7 'Chạy thử easy-map'
$engine = Join-Path $Source 'scripts\easy_map.py'
$errFile = Join-Path $env:TEMP 'easy-map-kiem-tra.txt'
$prior = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
$raw = & $VenvPy $engine list --project-root $Root --messages vi 2>$errFile
$ErrorActionPreference = $prior
# Thành công chỉ khi đọc ra được ít nhất một quốc gia có đơn vị hành chính.
# Bản trước chỉ bắt lỗi khi JSON hỏng: lệnh trả về RỖNG thì ConvertFrom-Json cho
# ra $null mà không báo gì, vòng lặp không chạy lần nào, và bộ cài in "HOÀN TẤT"
# trong khi bước kiểm tra chưa hề kiểm được gì. Đã gặp đúng chuyện đó khi chạy thử.
$found = @()
try { $listed = ($raw -join "`n") | ConvertFrom-Json } catch { $listed = $null }
if ($listed -and $listed.country) {
  foreach ($country in $listed.country.PSObject.Properties) {
    $tiers = @($country.Value.tiers | Where-Object { $_.unit_count -gt 0 } |
               ForEach-Object { "{0} {1}" -f $_.unit_count, $_.folder })
    if ($tiers) { $found += ("{0}: {1}" -f $country.Name, ($tiers -join ', ')) }
  }
}
if (-not $found) {
  $detail = @(Get-Content $errFile -Tail 4 -ErrorAction SilentlyContinue |
              ForEach-Object { "$_".Trim() } | Where-Object { $_ })
  Stop-With 'easy-map chạy thử không đọc được dữ liệu ranh giới.' (@(
    'Chạy lại bộ cài. Nếu vẫn lỗi, gửi ảnh chụp cửa sổ này kèm tệp:', $errFile) + $detail)
}
foreach ($line in $found) { Ok $line }

Write-Host ''
Write-Host '================================================================' -ForegroundColor Green
Write-Host '  CÀI ĐẶT HOÀN TẤT' -ForegroundColor Green
Write-Host '================================================================' -ForegroundColor Green
Write-Host ''
Write-Host '  Bước tiếp theo với ChatGPT desktop:'
Write-Host '    1. Đóng hẳn ChatGPT desktop rồi mở lại, chọn Codex ở menu góc trên bên trái.'
Write-Host '    2. Tạo project gắn với thư mục dưới đây (tài liệu hướng dẫn, mục 5):'
Write-Host ("         {0}" -f $Root)
Write-Host '    3. Trong project, đính kèm tệp Excel và nêu yêu cầu, ví dụ:'
Write-Host '         Vẽ bản đồ tỷ lệ điều trị ARV theo tỉnh từ tệp này.'
Write-Host ''
Write-Host ("  Dùng Claude Code: mở cửa sổ PowerShell MỚI tại thư mục trên rồi gõ  claude") -ForegroundColor DarkGray
exit 0
