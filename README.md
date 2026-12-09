# MJG 데스크톱 친구들

바탕화면에서 원하는 친구를 골라 함께 지내는 비공식 팬 프로젝트예요. 친구들은 화면 아래에서 콩콩 뛰고, 가끔 휴식 한마디를 건네거나 서로 대화하며 특별 장면에 모여요.

## 다운로드와 실행

### Windows

1. [최신 릴리스](https://github.com/genie4youu/mjg-desktop-friends/releases/latest)에서 **mjg-desktop-friends-windows-x64.zip**을 내려받아요.
2. ZIP을 **모두 압축 풀기**로 풀고 폴더 안의 **MjgFriends.exe**를 더블클릭해요. 실행 파일 옆의 `_internal` 폴더도 함께 둬요.
3. 켜고 싶은 친구를 고른 뒤 **켜기**를 눌러요.

대상은 Windows 10/11 64비트 PC예요. 실행에 필요한 Python과 Tk가 배포본에 들어 있어요.

### macOS

1. Mac의 **이 Mac에 관하여**에서 칩 또는 프로세서를 확인해요.
2. 칩에 맞는 ZIP을 내려받아요.
   - [Apple Silicon(M 시리즈)용 ZIP](https://github.com/genie4youu/mjg-desktop-friends/releases/download/v0.1.1/mjg-desktop-friends-macos-arm64.zip)
   - [Intel Mac용 ZIP](https://github.com/genie4youu/mjg-desktop-friends/releases/download/v0.1.1/mjg-desktop-friends-macos-x86_64.zip)
3. ZIP을 풀고 **MjgFriends.app**을 더블클릭한 뒤 친구를 골라요. Python을 따로 설치할 필요는 없어요.

현재 macOS 배포본은 Apple 공증 없이 빌드했어요. 내려받은 앱을 처음 열 때 Gatekeeper가 실행을 제한하면 [Apple의 앱 열기 안내](https://support.apple.com/ko-kr/102445)를 확인해 주세요.

## 친구들과 놀기

- 클릭하면 쓰다듬고, 더블클릭하면 간식을 줘요. 끌어올렸다 놓으면 통통 튕겨요.
- 우클릭하면 공 던지기, 재우기, 캐릭터 바꾸기, 얌전 모드, 모두 종료를 고를 수 있어요. Mac에서는 Control-클릭으로도 같은 메뉴를 열 수 있어요.
- **우클릭 → 장면 미리보기 → 토벌**에서 일반 몬스터, 별똥별 셋, 아노코, 고블린 넷, 풍뎅이, 세이렌을 볼 수 있어요. 일부 장면에는 친구 두 명 이상과 치이카와·하치와레·우사기·랏코 중 한 명이 필요해요.
- 보통 작업 창을 최대화해도 친구들이 창 위에 있어요. 전체 화면 앱을 보고 있으면 잠시 숨고, 돌아오면 다시 나타나요.
- 오류 로그는 Windows의 `%LOCALAPPDATA%\MjgDesktopFriends\friends_error.log`, Mac의 `~/Library/Logs/MjgDesktopFriends/friends_error.log`에 있어요. 오류가 발생하면 생성돼요.

## 소스 실행과 빌드

### Windows

Windows x64에서 tkinter가 포함된 Python 3.14로 `python friends.pyw`를 실행할 수 있어요. 배포 ZIP을 만들려면 같은 환경에서 다음 명령을 실행해요.

```powershell
python -m pip install -r requirements-build.txt
python build_windows.py
```

`dist/mjg-desktop-friends-windows-x64.zip`에 배포본이 만들어져요.

### macOS

[python.org의 macOS용 Python 3.14](https://www.python.org/downloads/macos/)로 저장소 폴더에서 아래 명령을 실행해요.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-macos.txt
python friends.pyw
```

같은 환경에서 `python build_macos.py`를 실행하면 `dist/`에 현재 Python 아키텍처용 ZIP이 만들어져요.

## 크레딧

- 원작 **치이카와**와 캐릭터는 나가노의 작품이에요. 이 앱은 공식 제품과 별개의 팬 작업이고, 그림은 이 프로젝트를 위해 제작한 스프라이트예요.
- 세이렌 장면의 허밍은 이 앱을 위해 만든 소리예요.
- 말풍선 글꼴 Gaegu의 라이선스는 [fonts/OFL.txt](fonts/OFL.txt)에 있어요.
