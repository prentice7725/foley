# Foley

게임 효과음 폴더를 내 컴퓨터에서 검색하고, 비슷한 소리를 지도에서 골라 듣는 도구입니다. 원본 파일을 옮기거나 이름을 바꿀 필요가 없습니다.

**English** · A local sound effects browser with a Korean UI. With Python 3.10 x64 installed, run `python foley.py` and choose a folder. For optional CPU-based audio search and the similarity map, run `Setup-AI.cmd` on Windows. Bring your own audio. No cloud API key is needed.

## 처음 실행하기

Windows에서 Python 3.10 64비트와 Chrome으로 테스트했습니다. 터미널에서 `python --version`이 동작하는지 확인하세요.

1. 저장소를 내려받고 ZIP이면 압축을 풉니다.
2. **Start.cmd**를 열고 효과음 폴더를 선택합니다. 다음 실행부터는 마지막 폴더가 열립니다.
3. 브라우저에서 파일명을 검색하고 행을 클릭해 들어 보세요. 종료할 때는 터미널에서 Ctrl+C를 누릅니다.

| 하고 싶은 일 | 실행 방법 |
| --- | --- |
| 다른 라이브러리 선택 | 서버 종료 후 **ChooseFolder.cmd** |
| 파일명·태그 검색, 즐겨찾기, UCS 분류 | **Start.cmd**만으로 시작 가능 |
| 소리 분석, 유사음 찾기, 한국어·영어 문장 검색 | **Setup-AI.cmd**로 현재 폴더의 첫 분석 실행 |
| 지도에서 점을 클릭해 미리 듣기 | AI 설치 후 **SoundMap.cmd** |

AI 설치는 프로젝트 안에 가상환경을 만들고, 패키지와 모델 약 1,055 MiB를 내려받습니다. 모델 파일은 [목록](assets/models.json)의 크기와 SHA-256으로 확인합니다. CPU로 분석하므로 대규모 라이브러리는 첫 실행에 시간이 걸립니다. 같은 폴더는 이후 Start.cmd로 열면 분석 결과를 재사용합니다. 새 폴더는 기본 모드로 시작하며, AI 환경을 설치했다면 SoundMap.cmd로 해당 폴더도 분석할 수 있습니다.

## 터미널에서 실행하기

```powershell
python foley.py --basic
python foley.py "D:\Audio Library" --basic --index-only
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe foley.py --choose --ai
```

- `--map`은 AI 분석을 포함합니다. `--rescan --ai`로 실패한 분석을 다시 시도합니다.
- `--no-browser`로 브라우저 자동 실행을 끕니다. 기본 주소는 `http://127.0.0.1:18763/`이며 `--port 18764`로 바꿀 수 있습니다.
- 폴더를 생략하면 환경변수 `FOLEY_ROOT`, 마지막 폴더, 선택 창 순으로 확인합니다.
- 기본판에는 Python 표준 라이브러리만 필요합니다. 테스트는 `python -m unittest discover -s tests`로 실행합니다. 테스트 음원은 임시 폴더에 합성합니다.

## 분류와 재생

WAV, MP3, M4A, OGG, FLAC, AIF, AIFF, Opus를 찾습니다. 재생은 브라우저와 코덱에 따라 달라집니다. AI 모드에서는 SoundFile로 읽고, 추가 포맷이 필요하면 FFmpeg 실행 파일을 PATH에 등록하세요.

기본판은 UCS CatID, 파일명, 폴더명과 팩의 목록을 참고합니다. 팩 폴더에 `tracklist.csv` 또는 `file list.xlsx`가 있다면 A열의 파일명과 B열의 설명을 읽습니다. AI판은 YAMNet과 CLAP으로 실제 소리도 분석합니다. 한국어 문장 검색은 로컬 번역 모델을 이용합니다. 분류는 추정이며 지도에서 점 사이의 거리는 유사도를 근사합니다.

## 내 데이터는 어디에 있나요?

- 서버는 127.0.0.1에서만 열립니다. 음원과 검색어는 외부 서비스로 보내지 않습니다. 신뢰할 수 있는 로컬 폴더를 선택하세요.
- 모델과 색인은 Windows의 `%LOCALAPPDATA%\Foley`에 저장합니다. 환경변수 `FOLEY_HOME`으로 위치를 바꿀 수 있습니다. 모델은 공유하며 색인은 폴더 경로별로 구분합니다.
- 즐겨찾기와 직접 지정한 분류는 브라우저의 로컬 저장소에 폴더별로 기록합니다. 다른 브라우저, 포트 또는 폴더 경로에서는 별도로 관리됩니다.
- 저장소에는 효과음, 개인 색인, 모델 가중치가 없습니다. Git은 허용한 소스와 에셋만 기본 추적하므로 새 파일 유형을 추가할 때 .gitignore를 확인하세요.

외부 리소스와 출처는 [THIRD_PARTY.md](THIRD_PARTY.md)에 정리했습니다. 프로젝트 자체 코드에 적용할 라이선스는 아직 정하지 않았습니다.

## 오분류 검토함

왼쪽 **오분류 검토함**에서 자동 분류와 실제 소리의 CLAP 분석이 크게 엇갈린 항목과 미분류 파일을 확인합니다. 후보는 오류가 확정된 파일이 아닙니다. 목록에 없는 파일은 **전체** 탭에서 검색하세요.

1. 파일을 눌러 듣고 **기존 유지**를 누르거나, UCS 분류를 검색해 **분류 적용**을 누릅니다. 일반 플레이어의 태그 수정 창에서도 UCS를 지정할 수 있습니다.
2. AI 모드는 직접 지정한 분류를 예시로 삼아 CLAP과 음색·스펙트럼·시간 특성이 함께 비슷한 파일을 찾습니다. 예시당 최대 40개를 비교 대상으로 삼고 서로 다른 추천이 비슷한 점수를 받으면 보류합니다.
3. **학습 추천**에서 기준음과 번갈아 들어 보세요. 유사도는 두 소리의 근접도를 나타내며 정답 확률은 아닙니다. 추천을 적용하면 새 교정 예시가 됩니다.
4. **검토 완료 → 검토 취소**로 해당 파일을 자동 분류로 돌리고 학습 예시에서 뺄 수 있습니다. 이미 별도로 수락한 다른 파일의 분류는 유지됩니다.

직접 고친 UCS만 학습에 사용합니다. 기존 유지, 자유 태그, 미확인 추천은 학습에서 제외합니다. 모델 가중치는 변경하지 않습니다. 검토 기록은 같은 브라우저와 포트의 로컬 저장소에 남습니다.
