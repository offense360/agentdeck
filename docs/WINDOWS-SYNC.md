# 집·회사 Windows 두 PC 설치·업데이트

두 PC 모두 **https://github.com/offense360/agentdeck 의 `main`**을 사용합니다.
이 브랜치에는 D200 HID 쓰기 실패 시 재연결 수정과 화면에 표시된 알림 대상으로 이동하는 수정이 함께 들어 있습니다.
원본 `jakeparkcolde/agentdeck`의 PR 병합을 기다리지 않고 이 통합본을 사용할 수 있습니다.

## 공통 환경

- Windows 10/11, Git, **Python 3.12** (`py -3.12`로 실행 가능) 또는 uv
- D200H 기준. D200은 설치 후 `config.json`의 `device.model`을 `d200`으로 변경
- `requirements-windows.lock.txt`: 이 PC에서 검증한 hidapi·Pillow·certifi·websockets 버전 고정
- `config.windows.example.json`: 한국어 화면, 로컬 훅 수집, This PC 머신, 홈 앱 바로가기, 60분 후 바다 화면보호기, 소리 끔
- 홈 바로가기 앱(Windows Terminal·Herdr·Rex·Baalda·Orca)은 필요한 것만 각 PC에 별도 설치합니다. 설치 경로가 다르면 `config.json`의 `home_apps`를 조정하세요.

공통 설정의 경로는 `~`를 사용합니다. Windows 표시 언어와 관계없이 화면은 한국어로 고정됩니다. 영어로 쓰려면 두 PC의 `ui_lang`을 `en`으로 바꾸세요.

## 새 PC에 설치

Ulanzi Studio와 직접 실행 중인 대시보드를 종료한 뒤 PowerShell에서 실행합니다.
경로는 두 PC에서 달라도 됩니다.

```powershell
git clone --branch main https://github.com/offense360/agentdeck.git
cd agentdeck
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-windows.ps1 -UseSharedConfig
```

스크립트가 Python 3.12 가상환경과 고정 패키지를 준비하고, 공통 설정을 적용하고,
Claude 훅·statusline 및 기존 Codex 설정이 있으면 notify 연결을 설치합니다.
로그온 자동 실행 작업(`agentdeck-dashboard`)을 등록하고 시작합니다.
Codex나 Claude가 아직 설치되지 않았다면 해당 도구를 설치·로그인한 뒤 스크립트를 다시 실행하세요.
로그인·인증 정보는 각 PC에서 준비합니다.

## 두 PC를 최신 main으로 업데이트

각 PC의 저장소 폴더에서 같은 명령을 실행합니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-windows.ps1 -Update -UseSharedConfig
```

본인 포크를 가리키는 원격(`origin` 또는 `fork`)을 찾아 `main`을 fast-forward로 업데이트합니다.
대시보드 작업을 중지한 다음 패키지·설정·훅을 적용하고 다시 시작합니다.
소스에 미커밋 변경이 있거나 로컬 `main`이 원격에서 갈라졌다면 중단합니다.
다른 폴더의 대시보드가 이미 작업으로 등록돼 있다면 그 폴더에서 `scripts/install-task.ps1 -Uninstall`을 먼저 실행하세요.

`-UseSharedConfig`는 현재 설정을 `config.json.<시각>.bak`에 백업한 뒤 공통 설정으로 교체합니다.
PC별 설정을 유지하려면 이 옵션을 빼세요. 새로 설치해 설정 파일이 없을 때는 항상 공통 설정을 복사합니다.
시작하지 않고 준비만 하려면 `-NoStart`를 추가합니다.

이전 로컬 작업 브랜치에서 이동할 때는 먼저 `main`으로 전환하세요.

```powershell
git switch main
```

추적 대상도 포크의 `main`으로 등록되므로 덱의 업데이트 기능이 같은 저장소를 사용합니다.
덱에서 업데이트하면 고정 패키지를 설치한 뒤 Windows 작업 스케줄러가 약 1분 후 다시 시작합니다.
덱 업데이트는 기존 `config.json`을 유지합니다. 공통 설정 변경까지 적용하려면 위 PowerShell 명령을 쓰세요.

## 두 PC의 일치 여부 확인

설치 마지막에 커밋과 설정 SHA256, Python·패키지 버전이 출력됩니다. 아래 명령으로 다시 확인할 수도 있습니다.

```powershell
git rev-parse HEAD
git rev-parse '@{u}'
Get-FileHash .\config.json -Algorithm SHA256
.\.venv\Scripts\python.exe --version
Get-ScheduledTask -TaskName agentdeck-dashboard | Select-Object TaskName, State
Get-Content "$env:USERPROFILE\.cache\d200\dashboard.log" -Tail 30
```

두 PC의 커밋·설정 SHA256이 같으면 소스와 설정이 같습니다. 업데이트 시점이 다르면 커밋을 비교한 뒤 뒤처진 PC에서 다시 업데이트하세요.
Python은 같은 3.12 계열을 사용하며 패키지는 lock 파일의 같은 버전으로 설치됩니다.
가상환경 자체, `config.json`, 백업, Claude/Codex 인증 파일과 세션 상태는 Git에 올리지 않습니다.
각 PC에서 실행 중인 세션과 사용량·기기 상태에 따라 실제 화면 내용은 달라집니다.
