<div align="center">

<img src="farmbot/assets/cocfarm.png" alt="YunCOC 로고" width="112">

# YunCOC

**Windows용 클래시 오브 클랜(Clash of Clans) 다국어·기능 강화 파밍 봇**

*ADB와 OpenCV 기반으로 BlueStacks, LDPlayer, MuMu Player에서 본 마을 파밍, 장인 기지 전투, 클랜 캐피탈 습격, 마을 업그레이드 및 다계정 운영을 자동화합니다.*

[![Windows Build](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml/badge.svg)](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3%2B-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows&logoColor=white)](#테스트된-에뮬레이터)
[![Upstream](https://img.shields.io/badge/Upstream-BilinP%2FCOCFARM-2ea44f?logo=github)](https://github.com/BilinP/COCFARM)

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · **한국어**

[빠른 시작](#-빠른-시작) · [YunCOC 주요 개선 사항](#-yuncoc-주요-개선-사항) · [스크린샷](#-스크린샷) · [브랜치 전략 및 업스트림 동기화](#-브랜치-전략-및-업스트림-동기화) · [변경 이력](CHANGELOG.md) · [기여 가이드](CONTRIBUTING.md)

</div>

> [!IMPORTANT]
> **비공식 프로젝트 및 오픈소스 출처 고지:** 본 프로젝트는 Supercell과 제휴·승인·연관 관계가 없습니다. *Clash of Clans*는 Supercell Oy의 등록 상표입니다. **YunCOC**는 [`BilinP/COCFARM`](https://github.com/BilinP/COCFARM)(GPLv3+)을 기반으로 로컬라이제이션과 실전 안정성을 강화한 에디션이며, 업스트림 업데이트를 지속적으로 병합할 수 있는 커밋 이력을 유지합니다.

> [!WARNING]
> **계정 제재 경고:** 자동화 봇 사용은 Supercell 이용약관에 위배되며 계정의 일시 정지 또는 영구 정지를 초래할 수 있습니다. 모든 책임은 사용자 본인에게 있으며, 잃어도 무방한 계정에서만 사용하세요.

<p align="center">
  <img src="readme/dashboard.png" alt="YunCOC 대시보드" width="900">
</p>

---

## ✨ YunCOC 주요 개선 사항

업스트림 `BilinP/COCFARM`(`v1.17.0+` / `fea19a3`)을 기반으로 현지화 완성도와 실전 파밍 안정성을 대폭 보강했습니다.

| 영역 | 개선 내용 |
|---|---|
| 🌏 **완전한 중국어 간체 로컬라이제이션** | 데스크톱 GUI, 웹 대시보드(`farmbot/web.py`), `v1.17` 업데이트 안내, 상점 무료 선물 및 보상 링크 UI를 포함하고, 실시간 로그 번역기(`farmbot/zh_log.py`)와 게임 용어 사전(`farmbot/zh_terms.py`)을 내장했습니다. |
| 🔎 **영어 우선 Windows OCR 및 호환 런처** | 비영어권 Windows 환경을 위해 `winocr.py` / `ocr.ps1` / `ocr_lines.ps1`에서 영어 OCR을 우선 사용하며, PowerShell 7 환경에서도 호환되는 `启动COCFARM.bat`(`USE_PS5=1`)를 제공합니다. |
| ⚡ **파밍 번개 마법 활용 최적화** | 파밍 공격 시 남은 번개 마법을 다음 대공포에 자동 투하(`farmbot/tasks/attack.py`)하여 마법 낭비를 줄였습니다. |
| 👸 **퀸힐 힐러 템플릿 폴백** | 사용자 정의 힐러 카드 캡처가 없을 때 내장 힐러 템플릿으로 자동 폴백(`farmbot/tasks/walk.py`)합니다. |
| 🛠️ **전투 및 클랜 안정성 수정** | 업그레이드 중인 장인 기지 영웅 배치 시도(`builder_base.py`), 클랜 성 가득 참 상태에서의 반복 지원 요청 스팸(`clan.py`), 마법 사용 후 단일 유닛 오인식(`armybar.py`) 문제를 수정했습니다. |

---

## 🚀 핵심 기능

- **본 마을 자동 파밍:** 마을회관 레벨에 맞춘 권장 약탈량 필터, 빨간 선 경계 정밀 병력/영웅/마법 배치, 슈퍼 유닛 자동 활성화(다크 엘릭서만 사용, 보석 미사용), 저장소 만충 시 조기 종료.
- **장인 기지 전투 및 자동 전환:** 2단계 장인 기지 전투(암흑 마녀 조합 권장), 영웅 스킬 및 시계탑 부스트 자동 사용. **자동 전환**을 켜면 한쪽 저장소가 가득 찼을 때 다른 마을로 자동 이동합니다.
- **클랜 캐피탈 습격 (Beta):** 습격 주말 공격 횟수를 자동 소진하며, 슈퍼 광부 전방에 치유·번개 마법을 지원합니다.
- **마을 관리 및 클랜 지원:** 자원·약탈 카트·보석 광산 수거, 잉여 자원으로 장벽·건물·영웅·연구소·펫·마을회관 업그레이드, 일반 장애물 제거, 클랜 지원 및 요청 자동화(보석 사용 없음).
- **다계정 운영 및 사람 같은 동작:** **Farms** 페이지에서 여러 에뮬레이터(LDPlayer / MuMu / BlueStacks 혼합 가능)를 동시에 운영하며, 활동 시간대·랜덤 휴식·클릭 분산·약탈 기록·Discord 알림·멈춤/점검 자동 복구를 지원합니다.

---

## 🖼️ 스크린샷

<details>
<summary><b>UI 갤러리 펼치기 (총 11장)</b></summary>

| 다계정 관리 (Farms) | 본 마을: 약탈 필터 |
|---|---|
| ![Farms](readme/farms.png) | ![Home Village](readme/home_village.png) |

| 본 마을: 공격 설정 | 본 마을: 업그레이드 설정 |
|---|---|
| ![Attacking](readme/attacking.png) | ![Upgrades](readme/upgrades.png) |

| 습격 주말 | 장인 기지 |
|---|---|
| ![Raid Weekend](readme/raid_weekend.png) | ![Builder Base](readme/builder_base.png) |

| 약탈 기록 | 운영 시간 및 휴식 |
|---|---|
| ![History](readme/history.png) | ![When to Play](readme/when_to_play.png) |

| 사람 같은 습관 설정 | Discord 알림 |
|---|---|
| ![Like a Person](readme/like_a_person.png) | ![Alerts](readme/alerts.png) |

![초기 설정 마법사](readme/setup.png)

</details>

---

## 📦 빠른 시작

### 사전 준비

1. 지원되는 Android 에뮬레이터를 설치하고 Clash of Clans 계정에 로그인합니다.
2. **게임 내 언어를 English로 설정하세요** (`설정 → Language`). 버튼 인식과 OCR은 영어 텍스트를 기준으로 동작합니다. Windows OS 및 COCFARM UI는 한국어를 포함한 30개 내장 언어로 자유롭게 사용할 수 있습니다.

#### 테스트된 에뮬레이터

| 에뮬레이터 | 테스트 버전 | Android | 비고 |
|---|---|---|---|
| [BlueStacks 5](https://www.bluestacks.com/) | `5.22.110.1028` (Pie 64-bit) | 9 | `860×672` 해상도 자동 설정 |
| [LDPlayer 9](https://www.ldplayer.net/) | `9.5.25.0` | 9 | 멀티 인스턴스 복제 지원 |
| [LDPlayer 14](https://www.ldplayer.net/) | `14.0.29.2` | 14 | 멀티 인스턴스 복제 지원 |
| [MuMu Player](https://www.mumuplayer.com/) | `6.8.9.0` | 15 | 멀티 인스턴스 복제 지원 |

### 방법 A: 소스 코드에서 실행 (최신 수정 사항 반영 권장)

```powershell
git clone https://github.com/xxxxxgold/YunCOC.git
cd YunCOC
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 데스크톱 GUI 실행 (Windows에서는 启动COCFARM.bat 더블 클릭 가능)
farmbot gui
```

### 방법 B: 사전 빌드된 Windows 실행 파일

[Releases](https://github.com/xxxxxgold/YunCOC/releases)에서 `COCFARM-windows.zip`을 다운로드하여 압축을 풀고 `COCFARM.exe`를 실행하세요.

<details>
<summary><b>CLI 명령어 및 단축키</b></summary>

```powershell
farmbot gui       # 데스크톱 GUI 실행
farmbot run       # GUI 없이 헤드리스 실행
farmbot devices   # 에뮬레이터 인스턴스 및 ADB 포트 목록 조회
farmbot inspect   # 현재 인식 중인 자원, 병력 카드, 배치 지점 확인
farmbot pictures  # 템플릿 이미지 상태 및 누락 항목 확인
```

- **단축키:** `F5` 시작 · `Esc` 일시정지 · `Ctrl+F` 설정 검색 · `Ctrl+1`~`Ctrl+9` 페이지 전환.
- **문제 해결:** 오류 발생 시 `logs/farmbot.log`와 `screens/errors/`의 스크린샷을 확인하세요.

</details>

---

## 🌿 브랜치 전략 및 업스트림 동기화

| 브랜치 / 원격 저장소 | 역할 | 운영 정책 |
|---|---|---|
| `main` | **안정 메인 라인** | 일상 운영용 안정 브랜치. `dev`에서 검증된 변경 사항만 병합합니다. |
| `dev` | **실험 브랜치** | 신규 기능 실험, 리팩터링 및 업스트림 병합 사전 검증 브랜치. |
| `upstream` (`BilinP/COCFARM`) | **업스트림 소스 (읽기 전용)** | 공식 저장소의 최신 커밋을 추적하여 깔끔한 3-way 병합을 수행합니다. |

```powershell
# 업스트림 변경 가져오기 -> dev에서 병합 및 테스트 -> 안정화 후 main 반영
git fetch upstream
git checkout dev
git merge upstream/main
pytest -m "not gui"
git checkout main
git merge --no-ff dev
git push origin main dev
```

전체 기여 규칙, 커밋 컨벤션 및 테스트 가이드는 [CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요.

---

## 🤝 감사 인사 및 라이선스

- **업스트림 프로젝트:** 클린룸 아키텍처, OpenCV 감지기, Fluent Widgets UI를 구축한 [`BilinP/COCFARM`](https://github.com/BilinP/COCFARM) 원저작자에게 깊이 감사드립니다.
- **라이선스:** 본 프로젝트는 [GNU General Public License v3.0 이상(GPLv3+)](LICENSE)으로 배포됩니다. 포함된 서드파티 구성 요소 라이선스는 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)에서 확인할 수 있습니다.
