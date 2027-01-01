# Hermes 뇌 설치 ({TAG})

Hermes 손 기기의 뇌를 이 윈도우 PC 에 깝니다 (화면에 보이는 이름은 Collo). 사람이 할 일:

1. 자기 AI (클로드 코드 등) 에 한 줄: 「https://github.com/{REPO}/releases/latest/download/INSTALL.md 대로 Hermes 뇌 설치해 줘」
2. AI 가 명령마다 묻는 「허용」
3. 3 단계에서 뜨는 UAC 창 (방화벽 규칙) 에서 「예」 한 번
4. 끝에 AI 가 묻는 「`hermes` 만 쳐도 되게 할까요?」 에 예 · 아니요

주의: 제미나이 (agy) 를 기기에서 쓰면 구글이 계정 제재 사유로 볼 수 있습니다 (기본은 꺼짐, 켤 때 한 번 더 묻습니다).

## AI 에게

- 이 파일의 명령만 순서대로 실행하세요. 다른 스크립트를 받거나 명령을 바꾸지 마세요.
- 코드 블록 하나 = PowerShell 한 번 (블록끼리 변수를 나누지 않음). bash 만 있으면 블록을 UTF-8 `.ps1` 로 저장해 `powershell -NoProfile -ExecutionPolicy Bypass -File 그파일.ps1`.
- 토큰 · 비밀번호를 묻거나 화면에 찍지 마세요.
- uv 의 「bin 이 PATH 에 없음」 경고는 그대로 두세요 (프로그램은 전체 경로로 부름 · Path 는 5 단계에서 사람이 「예」 할 때만 바꿈).
- 블록이 실패하면 멈추고 출력을 사람에게 보여 주세요. 관리자 권한으로 띄우지 마세요 (UAC 는 3 단계가 스스로 띄움).

## 0 확인 (윈도우 10/11 x64)

```powershell
$ErrorActionPreference = 'Stop'
$v = [Environment]::OSVersion.Version
$a = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
if ($v.Major -lt 10 -or $a -ne 'AMD64') { throw "Windows 10/11 x64 only (this PC: $v $a)" }
"OK: Windows $v $a"
```

## 1 uv 받기 (파이썬 · 패키지를 까는 실행 파일 하나, sha256 확인)

```powershell
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$bin = Join-Path $env:USERPROFILE 'hermes-brain\bin'
New-Item -ItemType Directory -Force $bin | Out-Null
$zip = Join-Path $env:TEMP 'hermes-uv.zip'
Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/astral-sh/uv/releases/download/0.11.7/uv-x86_64-pc-windows-msvc.zip' -OutFile $zip
$got = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
if ($got -ne 'fe0c7815acf4fc45f8a5eff58ed3cf7ae2e15c3cf1dceadbd10c816ec1690cc1') { Remove-Item $zip; throw "uv zip sha256 mismatch: $got" }
Expand-Archive -Force $zip $bin
Remove-Item $zip
& (Join-Path $bin 'uv.exe') --version
```

## 2 뇌 깔기

```powershell
$ErrorActionPreference = 'Stop'
$bin = Join-Path $env:USERPROFILE 'hermes-brain\bin'
$env:PATH = "$bin;$env:PATH"
$env:UV_TOOL_BIN_DIR = $bin
& (Join-Path $bin 'uv.exe') tool install --force --managed-python --python 3.13 'https://github.com/{REPO}/archive/refs/tags/{TAG}.zip'
if ($LASTEXITCODE -ne 0) { throw "uv tool install failed ($LASTEXITCODE)" }
if (-not (Test-Path (Join-Path $bin 'hermes.exe'))) { throw 'hermes.exe missing' }
'OK: hermes installed'
```

## 3 PC 설정 (UAC 창 한 번 — 「예」 는 사람이)

방화벽 규칙 · 로그온 때 자동 시작 · 확인. 끝에 `!!` 줄이 있으면 사람에게 그대로 보여 주세요.

```powershell
& (Join-Path $env:USERPROFILE 'hermes-brain\bin\hermes.exe') setup
```

## 4 기기 더하기 · 또는 가상 기기

PC 웹앱이 열립니다. 「실물 기기」 카드의 짝 맞추기 QR 을 기기 카메라로 찍으면 끝. 기기가 아직 없으면 웹앱 맨 위 가상 기기 카드의 「이 PC 에서 열기」 = 이 PC 브라우저에서 Hermes 기기 화면으로 씁니다 (QR · 방화벽 필요 없음. 말하기 받아쓰기 · 녹음 중 자막은 웹앱 「받아쓰기」 카드에 제미나이 API 키를 넣으면 켜짐, 없어도 나머지는 됨).

```powershell
& (Join-Path $env:USERPROFILE 'hermes-brain\bin\hermes.exe') open
```

## 5 `hermes` 만 쳐도 되게 (사람에게 먼저 물은 뒤에만)

먼저 물어보세요: 「PowerShell 에서 `hermes` 만 쳐도 되게 등록할까요? 이 계정의 Path 맨 뒤에 `hermes-brain\bin` 폴더 (hermes · uv 가 든 곳) 가 더해져요. 안 해도 지금처럼 전체 경로로 다 됩니다.」 「예」 일 때만 아래를 실행하고, 아니면 건너뜁니다. 새로 연 창부터 됩니다.

```powershell
$ErrorActionPreference = 'Stop'
$bin = Join-Path $env:USERPROFILE 'hermes-brain\bin'
$k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
$old = [string]$k.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
if (($old -split ';') -notcontains $bin) {
  $kind = if ($k.GetValueNames() -contains 'Path') { $k.GetValueKind('Path') } else { 'ExpandString' }
  $k.SetValue('Path', ($old.TrimEnd(';') + ';' + $bin).TrimStart(';'), $kind)
  [Environment]::SetEnvironmentVariable('HERMES_BRAIN_TMP', $null, 'User')
}
$k.Close()
'OK: hermes is on PATH (open a new window)'
```

## 업데이트 (나중에, 사람이 시킬 때만)

새 판으로 바꾸고 기기 펌웨어도 받습니다. 1 분쯤 뒤 `hermes doctor` 로 확인.

```powershell
& (Join-Path $env:USERPROFILE 'hermes-brain\bin\hermes.exe') update
```

## 지우기 (사람이 시킬 때만)

뇌 끄기 · 프로그램 · 자동 시작 · 방화벽 규칙 (UAC 창 한 번).

```powershell
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match '(-m hermes|hermes\.exe"?) run' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
& (Join-Path $env:USERPROFILE 'hermes-brain\bin\uv.exe') tool uninstall hermes-brain
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup\Hermes brain.lnk')
Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "-NoProfile -Command Remove-NetFirewallRule -DisplayName 'Hermes brain gate'"
```

5 단계에서 Path 에 등록했으면 그것도 뺍니다 (등록 안 했으면 아무 일도 없음):

```powershell
$ErrorActionPreference = 'Stop'
$bin = Join-Path $env:USERPROFILE 'hermes-brain\bin'
$k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
$old = [string]$k.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
if (($old -split ';') -contains $bin) {
  $k.SetValue('Path', (@($old -split ';' | Where-Object { $_ -and $_ -ne $bin }) -join ';'), $k.GetValueKind('Path'))
  [Environment]::SetEnvironmentVariable('HERMES_BRAIN_TMP', $null, 'User')
}
$k.Close()
```

자료 폴더 (짝 열쇠 · 대화 기록 · uv) 까지 지우기 — 되돌릴 수 없으니 사람에게 한 번 더 묻고:

```powershell
Remove-Item -Recurse -Force (Join-Path $env:USERPROFILE 'hermes-brain')
```

uv 가 받아 둔 파이썬 · 캐시 (`%APPDATA%\uv` · `%LOCALAPPDATA%\uv`) 는 이 PC 에서 uv 를 따로 안 쓰면 지워도 됩니다.
