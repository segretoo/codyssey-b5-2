<div align="center">

# 🌿 Mini Git

### 커밋 그래프(DAG) · 위상 정렬 로그 · 최단 경로 · 역색인 검색 · 직접 구현한 병합 정렬

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![No external libs](https://img.shields.io/badge/dependencies-none-brightgreen)
![In memory](https://img.shields.io/badge/storage-in--memory-lightgrey)

</div>

> Git의 커밋 하나에 들어 있는 그래프와 해시를 직접 구현해서, rebase·merge가 왜 그렇게 동작하는지 손으로 확인하는 것이 목표입니다.

**미션**: B5-2 · 파일이 언제 어떻게 바뀌었는지 기록하는 작은 프로그램 만들기 (Mini Git)

## 프로젝트 개요
`mini-git>` 프롬프트에서 명령을 반복 입력하는 CLI 프로그램입니다. 저장소, 브랜치, 커밋을 메모리에 만들고, 커밋 사이의 관계를 **부모를 가리키는 DAG**로 표현합니다.

핵심은 "기능"보다 "자료구조 선택"입니다. 커밋 조회는 해시맵, 검색은 역색인, 로그 순서는 위상 정렬, 두 커밋의 거리는 BFS, 정렬은 표준 API 없이 직접 구현한 병합 정렬로 풀었고, 알고리즘 로직은 전부 CLI 코드와 분리된 독립 함수로 두었습니다.

## 주요 기능
| 명령 | 설명 |
|---|---|
| `INIT <user>` | 저장소 초기화, `main` 브랜치 생성, 작성자 설정 |
| `BRANCH <name>` / `SWITCH <name>` | 현재 커밋을 가리키는 브랜치 생성 / HEAD 이동 |
| `COMMIT <message>` | HEAD를 부모로 하는 새 커밋 생성 (역색인 갱신) |
| `LOG` | 부모가 자식보다 먼저 나오는 위상 정렬 순서 출력 |
| `LOG --sort-by=date\|author` | 병합 정렬로 날짜/작성자 기준 정렬 |
| `PATH <c1> <c2>` | 부모-자식을 무방향 간선으로 본 최단 경로 (없으면 `No path`) |
| `ANCESTORS <hash>` | 도달 가능한 모든 조상 커밋 |
| `SEARCH <keyword>` / `SEARCH --author=<name>` | 역색인 기반 검색 |
| `exit` / `quit` | 종료 |

- 명령어는 대소문자를 구분하지 않고, 공백이 들어간 인자는 따옴표로 감쌉니다. (`COMMIT "Add login feature"`)
- 에러 메시지: `Invalid args`, `Unknown branch: <name>`, `Unknown commit: <hash>`, `Unknown command: <cmd>`

## 개발 환경
- 언어/런타임: Python 3.10+
- 외부 라이브러리: 없음 (표준 라이브러리만 사용, 그래프 라이브러리·`sorted()`·`list.sort()` 미사용)
- 실행 방식: 로컬 CLI (데이터는 메모리에만 존재)

## 배포 & 실행 방법
- GitHub 저장소: https://github.com/segretoo/codyssey-b5-2

```bash
python main.py
```

```text
mini-git> init "Alice"
Initialized repository.
Current branch: main
Current user: Alice
mini-git> commit "Initial commit"
[main 2946347] Initial commit
mini-git> branch feature
Created branch: feature
mini-git> switch feature
Switched to branch: feature
mini-git> commit "Add login feature"
[feature 797fce3] Add login feature
mini-git> switch main
Switched to branch: main
mini-git> commit "Add payment feature"
[main d374846] Add payment feature
mini-git> path 797fce3 d374846
Path: 797fce3 -> 2946347 -> d374846
mini-git> search "login"
Found 1 commit:
- 797fce3: Add login feature
```

## 프로젝트 구조
```
codyssey-b5-2/
├── main.py      # 자료구조 + 알고리즘 + CLI 전부 (단일 엔트리 포인트)
└── README.md
```
`main.py` 안에서 `Commit`·`InvertedIndex`·`Repository`(자료구조) → `topological_order`·`shortest_path`·`find_ancestors`·`merge_sort`(알고리즘 함수) → `MiniGit`·`main`(CLI) 순서로 나뉩니다.

## 학습 목표 & 설명

**Q. 커밋 구조가 왜 DAG인가요?**
**커밋은 부모만 가리키고, 과거로 갈 뿐 자기 자신으로 돌아오지 않기 때문입니다.**

- 간선은 `자식 → 부모` 한 방향(**방향성**)
- 커밋은 항상 이미 존재하는 커밋을 부모로 삼아 만들어지므로 순환이 생길 수 없음(**비순환**)
- 브랜치는 한 커밋을 가리키는 이름표일 뿐이라, 갈라지면 자식이 여럿인 그래프가 됨
- 부모를 2개 가질 수 있는 구조(`parents: list`)라 merge 커밋도 같은 모델로 표현 가능

**Q. "부모가 먼저 출력되는 로그"는 어떻게 만드나요?**
**위상 정렬(Kahn 알고리즘)로 만듭니다.**

- 부모 수(진입 차수)가 0인 커밋부터 꺼내 출력하고, 자식들의 진입 차수를 1씩 줄임
- 진입 차수가 0이 된 자식을 후보에 넣어 반복 → 부모가 항상 먼저 나옴
- 후보가 여럿이면 `seq`(생성 순서)가 작은 것부터 꺼내 출력이 매번 같게 만듦
- 이 프로그램은 커밋이 생성될 때 부모가 이미 있어서 생성 순서 자체가 위상 순서이기도 함. 그래도 Kahn을 쓴 이유는 순서를 "가정"하지 않고 간선 구조로 "보장"하기 위해서임

**Q. 최단 경로와 조상 탐색은 어떻게 하나요?**
**둘 다 BFS입니다. 경로는 무방향, 조상은 부모 방향 한쪽으로만 탐색합니다.**

- `PATH`: 도착 커밋에서 BFS로 모든 커밋까지의 거리를 구한 뒤, 출발 커밋에서 거리가 1씩 줄어드는 이웃 중 **hash가 가장 작은 것**을 매 단계 선택
- hash 길이가 모두 7로 같아서 "단계마다 최소 선택"이 곧 "경로 문자열 사전순 최소"가 됨
- 도착 커밋에서 닿지 못하면 `No path`
- `ANCESTORS`: `parents`를 따라가며 방문 집합으로 중복을 막아 빠짐없이 수집 (O(V+E))

**Q. 정렬은 어떻게 구현했고, 복잡도와 안정성은요?**
**병합 정렬을 직접 구현했고, 안정 정렬입니다.**

- 평균/최악 모두 **O(n log n)**, 추가 공간 O(n)
- 비교에서 `right < left`로 엄격하게 비교해 동률이면 왼쪽(원래 앞쪽)을 먼저 넣으므로 **안정 정렬**
- 그래서 `LOG --sort-by=author`처럼 동률이 많아도 위상 정렬 순서가 유지됨
- 비교 기준은 `key` 함수로 받아 날짜/작성자를 같은 코드로 처리

**Q. 역색인이 순회 검색보다 빠른 이유는요?**
**검색 시점에 커밋을 훑지 않고, 커밋 생성 시점에 미리 "단어 → 커밋 목록"을 만들어 두기 때문입니다.**

- 순회 검색: 커밋 N개를 전부 확인 → **O(N)**
- 역색인: 해시맵 조회로 후보를 바로 가져옴 → 평균 **O(1) + 결과 수**
- 대신 커밋마다 토큰 수만큼 색인 갱신 비용이 들고 메모리를 더 씀 (쓰기 비용을 읽기 속도와 교환)
- 인덱스는 2종: `keyword -> hash 목록`(공백 분리 + 소문자), `author -> hash 목록`
- 목록이 생성 순서로 쌓이므로 검색 결과도 별도 정렬 없이 항상 생성 순서

## 배운 것 & 마무리
> 이 프로젝트를 통해 답할 수 있게 된 질문: **"Git의 커밋 하나에는 어떤 자료구조와 알고리즘이 들어 있는가?"**

**그래프** — DAG, 인접 리스트(`parents`/`children`), BFS, 최단 경로 / **위상 정렬** — Kahn 알고리즘, 진입 차수 / **정렬** — 병합 정렬, 안정성, O(n log n) / **해시** — 해시맵 조회, 커밋 해시 유일성 / **검색** — 역색인, 읽기/쓰기 비용 트레이드오프

## 참고 / 트러블슈팅
- 같은 초(秒)에 만든 커밋은 `timestamp`가 같아서 `--sort-by=date`에서 동률이 생김 → 안정 정렬 덕분에 위상 정렬 순서(생성 순서)가 유지됨
- `shlex.split`으로 따옴표 인자를 파싱하고, 따옴표가 안 닫히면 `Invalid args`로 처리
- 커밋이 하나도 없는 `main`에서는 `BRANCH`가 불가 (`No commits yet. Commit first.`) — 실제 Git의 unborn branch와 같은 규칙
- 파일 내용 추적, 네트워크, 파일 저장(영속성)은 미션 범위가 아니라 구현하지 않음
