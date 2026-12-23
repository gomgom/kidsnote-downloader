<div align="center">

<img src="docs/logo.svg" width="88" alt="">

# 키즈노트 다운로더

**키즈노트 알림장·앨범을 내 컴퓨터로 받고, 우리 아이가 나온 사진만 골라 모아 주는 Windows 프로그램**

[![license](https://img.shields.io/github/license/gomgom/kidsnote-downloader)](LICENSE)
[![release](https://img.shields.io/github/v/release/gomgom/kidsnote-downloader)](https://github.com/gomgom/kidsnote-downloader/releases/latest)
[![downloads](https://img.shields.io/github/downloads/gomgom/kidsnote-downloader/total)](https://github.com/gomgom/kidsnote-downloader/releases)
[![tests](https://img.shields.io/github/actions/workflow/status/gomgom/kidsnote-downloader/ci.yml?branch=main&label=tests)](https://github.com/gomgom/kidsnote-downloader/actions/workflows/ci.yml)
[![code size](https://img.shields.io/github/languages/code-size/gomgom/kidsnote-downloader)](https://github.com/gomgom/kidsnote-downloader)
[![issues](https://img.shields.io/github/issues/gomgom/kidsnote-downloader)](https://github.com/gomgom/kidsnote-downloader/issues)
[![platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D4)](#설치와-실행)

[**내려받기**](https://github.com/gomgom/kidsnote-downloader/releases/latest) · [설치와 실행](#설치와-실행) · [개인정보](#개인정보) · [자주 묻는 질문](#자주-묻는-질문)

<img src="docs/images/2-home.jpg" width="820" alt="찾은 우리 아이 사진을 달마다 보여 주는 화면">

<sub>화면의 사진은 '둘러보기'용으로 만든 그림이에요.</sub>

</div>

> [!NOTE]
> 키즈노트(주식회사 키즈노트)와 관계없는 **비공식 도구**예요. 내 계정으로 내 아이 자료를 보관하는 개인 용도로만 써 주세요.

## 화면 둘러보기

| 처음 화면 | 얼굴 모아 고르기 | 헷갈리는 사진 확인하기 |
|:---:|:---:|:---:|
| ![처음 화면](docs/images/1-welcome.jpg) | ![얼굴 고르기](docs/images/3-faces.jpg) | ![헷갈리는 사진 확인하기](docs/images/4-review.jpg) |

## 이런 걸 해요

1. 📥 **알림장·앨범 받기** — 알림장(사진·글)과 앨범(사진·동영상)을 날짜별 폴더에 저장해요. 다음부터는 새로 올라온 것만 받아요.
2. 🔍 **우리 아이 찾기** — 알림장 사진에 가장 많이 나온 얼굴을 우리 아이로 보고, 앨범에서 우리 아이가 나온 사진을 골라요. 알림장 사진은 우리 아이 앞으로 온 것이라 모두 우리 아이 사진으로 넣어요. 같은 반 친구 얼굴과 비교해서, 헷갈리는 사진은 '확인 필요'로 남겨요.
3. ✨ **더 정확하게 (선택)** — 얼굴 모아보기에서 우리 아이만 표시하거나, 헷갈리는 사진을 직접 확인할 수 있어요. 확인할수록 더 정확하게 골라요.
4. 📁 **폴더로 저장** — `결과\<아이 이름>\우리 아이`, `확인 필요` 폴더에 날짜별 파일 이름으로 모아요. 원본은 그대로 두고, 같은 드라이브면 저장 공간을 추가로 쓰지 않아요(하드링크 방식).
5. 🆕 **새 사진 받기** — 다음부터는 새로 올라온 사진만 받아요. `새로 받은 사진을 별도 폴더로 저장`을 켜면 이번에 받은 우리 아이 사진만 `결과\<아이 이름>\2026-12-23 14-30`처럼 받은 날짜·시간 폴더에 따로 모여요.

## 설치와 실행

Windows 10·11에서 써요.

1. [**Releases**](https://github.com/gomgom/kidsnote-downloader/releases/latest)에서 `kidsnote-downloader-<버전>.zip`을 받아요.
2. 받은 zip 파일을 마우스 오른쪽 버튼으로 눌러 **속성** → 아래쪽 **차단 해제**에 체크하고 **확인**을 눌러요.
   (인터넷에서 받은 실행 파일을 Windows가 막지 않게 하는 단계예요. 건너뛰면 '스마트 앱 컨트롤'이 시작.bat 실행을 막을 수 있어요.)
3. 압축을 풀고 폴더 안의 **시작.bat**을 두 번 클릭해요.
   - 처음 한 번은 필요한 프로그램(약 200MB)을 그 폴더 안에 받느라 몇 분 걸려요.
   - 준비가 끝나면 전용 창(Edge 앱 창)으로 화면이 열려요. **화면 창이나 검은 창 중 하나를 닫으면 둘 다 닫히며 프로그램이 끝나요.** 사진을 받는 중에 화면 창을 닫아도 받기가 끝난 뒤에 안전하게 종료돼요.
   - Edge·Chrome이 없으면 기본 브라우저 탭으로 열리고, 프로그램이 꺼지면 탭에 "프로그램이 꺼졌어요" 안내가 떠요.
4. 화면 안내에 따라 동의 → 얼굴 모델 받기(약 360MB, 처음 한 번) → 키즈노트 로그인 → 아이 고르기 → 사진 받기 순서로 진행해요.

컴퓨터에 따로 설치하는 것은 없어요. 지우고 싶으면 폴더를 통째로 지우면 돼요.

### 먼저 둘러보기

로그인 없이 예시 그림으로 모든 화면을 미리 둘러볼 수 있어요. 폴더 주소창에 `cmd`를 입력해 명령 창을 연 뒤 아래처럼 입력해요.

```
시작.bat --demo
```

## 개인정보

- **사진·얼굴 정보는 이 컴퓨터에만 있어요.** 얼굴 찾기도 모두 이 컴퓨터 안에서 처리해요(GPU가 있으면 GPU를 써요).
- 인터넷 연결은 **키즈노트 서버**(로그인·사진 받기)와 **처음 한 번 프로그램·모델 받기**(GitHub, PyPI)에만 써요. 만든 사람에게는 아무 정보도 보내지 않아요.
- **비밀번호는 저장하지 않아요.** '로그인 상태 기억하기'를 켜면 로그인 상태(세션)만 Windows 암호화(DPAPI)로 저장해서, 이 컴퓨터의 내 Windows 계정에서만 풀 수 있어요.
- 우리 아이와 구분하려고 **같은 반 친구 얼굴 정보도** 데이터 폴더에 저장돼요. `data` 폴더를 다른 사람과 나누지 마세요.
- 화면은 이 컴퓨터 안(127.0.0.1)에서만 열리고, 실행할 때마다 새 열쇠를 만들어 다른 사이트가 끼어들지 못하게 해요.

## 얼마나 정확한가요

만든 사람 가족의 실제 사진(앨범 4,315장) 중 직접 확인한 715장(우리 아이 283장, 다른 사진 432장)으로 확인한 결과예요.
직접 표시한 사진은 빼고, 프로그램 혼자 골라낸 것만 셌어요.

| 우리 아이 사진을 찾음 | 다른 아이 사진을 잘못 고름 | 헷갈려서 '확인 필요'로 남김 |
|:---:|:---:|:---:|
| **249 / 283장** (88%) | **1장** | 34장 |

알림장 사진만으로 시작했을 때, 프로그램이 처음 고른 결과예요.

정확도는 아이나 반 환경에 따라 다를 수 있어요. 헷갈리는 사진을 직접 확인할수록 더 정확해지고, 첫 화면에서 확인한 사진을 바탕으로 한 정확도도 볼 수 있어요.

## 자주 묻는 질문

**시작.bat을 눌렀는데 Windows가 막았어요.** 압축을 풀어 둔 폴더를 지우고, zip 파일 속성에서 '차단 해제'를 한 뒤 다시 풀어 주세요(위 2번 참고).

**로그인이 안 돼요.** 로그인 화면 아래 '브라우저 로그인 값 붙여넣기'를 열어 안내대로 따라 해 보세요.

**예전에 다른 프로그램으로 받아 둔 사진이 있어요.** 로그인 화면의 '예전에 받아 둔 사진 폴더가 있어요'에서 `albums`, `reports` 폴더가 들어 있는 폴더를 연결하면 다시 받지 않고 바로 사진을 고를 수 있어요.

**받은 사진은 어디에 있나요?** 설정에서 '데이터 폴더 열기'를 누르면 돼요. `data\children\<번호>_<이름>\albums`, `reports` 폴더에 날짜별로 정리되어 있어요.

**구글 포토에 올리면 날짜가 맞게 들어가나요?** 네. 사진에 찍은 날짜가 있으면 그대로 두고, 없는 사진에는 알림장·앨범을 올린 날짜와 시간을 찍은 날짜로 넣어 둬요. 사진 화질은 그대로예요. (동영상은 파일 날짜만 맞춰요.)

**아이가 둘이에요.** 아이 고르기 화면에서 둘 다 선택하면 돼요. 화면 위쪽 이름 버튼을 눌러 아이마다 오갈 수 있어요.

## 라이선스와 고마운 곳

- 코드: MIT. 처음 생각과 받기 규칙은 [isnow890/kids_note_downloader](https://github.com/isnow890/kids_note_downloader)(MIT)에서 왔어요.
- 얼굴 모델: [InsightFace](https://github.com/deepinsight/insightface) antelopev2 — **비상업 용도로만** 쓸 수 있어요. 프로그램이 처음에 받아요(이 저장소에는 없어요).
- 글꼴: [Pretendard](https://github.com/orioncactus/pretendard) — SIL Open Font License 1.1 (`kidsnote/web/static/fonts/OFL.txt`).

## 개발

```
uv sync
uv run python -m kidsnote --demo      # 둘러보기
uv run pytest                          # 시험 (모델·사진 없이)
```

- `kidsnote/source` 키즈노트 받기 · `kidsnote/face` 얼굴 찾기·점수 · `kidsnote/library.py` 아이별 자료 · `kidsnote/export.py` 폴더로 저장 · `kidsnote/web` 화면(빌드 없는 HTML·JS)
- 화면 문구는 부모님 말투로, 기술 용어 없이 써 주세요.
