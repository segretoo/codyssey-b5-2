"""Mini Git: 커밋 그래프(DAG)를 메모리에 만들고 CLI(REPL)로 다루는 프로그램.

구성
- Commit / InvertedIndex / Repository : 자료구조
- topological_order / shortest_path / find_ancestors : 그래프 알고리즘 (독립 함수)
- merge_sort / insertion_sort / quick_sort : 직접 구현한 정렬 (표준 정렬 API 미사용)
- diff_lines / benchmark_sorts : 보너스 (줄 단위 diff, 정렬 성능 비교)
- MiniGit : 명령어 파싱과 실행
- main : REPL
"""

import hashlib
import random
import shlex
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime

HASH_LEN = 7  # 해시 길이를 고정하면 경로 문자열의 사전순 비교 == hash 사전순 비교


# ───────────────────────── 자료구조 ─────────────────────────


@dataclass
class Commit:
    """커밋 노드. parents 가 간선(자식 → 부모)을 이룬다."""

    hash: str
    message: str
    author: str
    timestamp: str  # "YYYY-MM-DD HH:MM:SS" → 문자열 비교가 곧 시간 비교
    parents: list[str] = field(default_factory=list)
    seq: int = 0  # 생성 순서 (동률 처리 / 출력 순서 결정용)


class InvertedIndex:
    """keyword -> hash 목록, author -> hash 목록.

    커밋이 생성 순서대로 들어오므로 각 목록은 항상 생성 순서로 정렬되어 있다.
    """

    def __init__(self) -> None:
        self.by_keyword: dict[str, list[str]] = {}
        self.by_author: dict[str, list[str]] = {}

    def add(self, commit: Commit) -> None:
        """커밋을 keyword/author 인덱스에 등록한다."""
        # 공백 분리 + 소문자 정규화. set 으로 중복 토큰을 제거해 한 커밋은 키워드당 1번만 등록
        for token in set(commit.message.lower().split()):
            self.by_keyword.setdefault(token, []).append(commit.hash)
        self.by_author.setdefault(commit.author, []).append(commit.hash)

    def search_keyword(self, text: str) -> list[str]:
        """키워드가 여러 단어면 모든 단어를 포함한 커밋(AND)을 반환."""
        tokens = text.lower().split()
        if not tokens:
            return []
        result = self.by_keyword.get(tokens[0], [])
        for token in tokens[1:]:
            other = set(self.by_keyword.get(token, []))
            result = [h for h in result if h in other]
        return list(result)

    def search_author(self, name: str) -> list[str]:
        """작성자(대소문자 구분) 가 쓴 커밋 hash 목록."""
        return list(self.by_author.get(name, []))


class Repository:
    """커밋 저장소(해시맵) + 브랜치 + HEAD + 역색인."""

    def __init__(self, user: str) -> None:
        self.user = user
        self.commits: dict[str, Commit] = {}  # hash -> Commit (O(1) 조회)
        self.children: dict[str, list[str]] = {}  # 부모 -> 자식들 (위상 정렬/경로 탐색용)
        self.index = InvertedIndex()
        self.branches: dict[str, str | None] = {"main": None}  # 브랜치 -> 팁 커밋
        self.head = "main"  # HEAD 는 브랜치 이름을 가리킨다
        self._seq = 0

    @property
    def head_commit(self) -> str | None:
        """HEAD 가 가리키는 브랜치의 팁 커밋 (아직 커밋이 없으면 None)."""
        return self.branches[self.head]

    def _new_hash(self) -> str:
        """증가 카운터 기반 해시. 충돌하면 salt 를 바꿔 재생성 → 세션 내 유일성 보장."""
        salt = 0
        while True:
            digest = hashlib.sha1(f"{self._seq}:{salt}".encode()).hexdigest()[:HASH_LEN]
            if digest not in self.commits:
                return digest
            salt += 1

    def commit(self, message: str, extra_parent: str | None = None) -> Commit:
        """HEAD 를 부모로 새 커밋 생성. extra_parent 가 있으면 부모가 2개인 merge 커밋."""
        parents = [self.head_commit] if self.head_commit else []
        if extra_parent and extra_parent not in parents:
            parents.append(extra_parent)
        self._seq += 1
        commit = Commit(
            hash=self._new_hash(),
            message=message,
            author=self.user,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            parents=parents,
            seq=self._seq,
        )
        self.commits[commit.hash] = commit
        self.children[commit.hash] = []
        for parent in parents:
            self.children[parent].append(commit.hash)
        self.index.add(commit)
        self.branches[self.head] = commit.hash
        return commit

    def neighbors(self, commit_hash: str) -> list[str]:
        """부모-자식 연결을 무방향 간선으로 본 이웃."""
        return self.commits[commit_hash].parents + self.children[commit_hash]

    def branch_labels(self) -> dict[str, list[str]]:
        """커밋 hash -> 그 커밋을 가리키는 브랜치 이름들."""
        labels: dict[str, list[str]] = {}
        for name, tip in self.branches.items():
            if tip:
                labels.setdefault(tip, []).append(name)
        return labels


# ───────────────────────── 알고리즘 ─────────────────────────


def topological_order(commits: dict[str, Commit], children: dict[str, list[str]]) -> list[Commit]:
    """Kahn 알고리즘: 부모가 항상 자식보다 먼저 나오는 순서. O(V^2) (후보 선형 탐색)."""
    indegree = {h: len(c.parents) for h, c in commits.items()}
    ready = [h for h, d in indegree.items() if d == 0]
    order: list[Commit] = []
    while ready:
        # 생성 순서가 가장 빠른 후보를 꺼내 출력 순서를 결정적으로 만든다
        pick = min(range(len(ready)), key=lambda i: commits[ready[i]].seq)
        current = ready.pop(pick)
        order.append(commits[current])
        for child in children[current]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
    return order


def shortest_path(start: str, goal: str, neighbors) -> list[str] | None:
    """무방향 최단 경로. 여러 개면 hash 문자열이 사전순으로 가장 작은 경로.

    1) goal 에서 BFS 로 모든 노드까지의 거리를 구한다.
    2) start 에서 거리가 1씩 줄어드는 이웃 중 가장 작은 hash 를 매 단계 고른다.
       (hash 길이가 같으므로 단계별 최소 선택 == 경로 문자열 사전순 최소)
    """
    dist = {goal: 0}
    queue = deque([goal])
    while queue:
        current = queue.popleft()
        for nxt in neighbors(current):
            if nxt not in dist:
                dist[nxt] = dist[current] + 1
                queue.append(nxt)
    if start not in dist:
        return None
    path = [start]
    current = start
    while current != goal:
        current = min(n for n in neighbors(current) if dist.get(n) == dist[current] - 1)
        path.append(current)
    return path


def find_ancestors(start: str, commits: dict[str, Commit]) -> list[str]:
    """start 에서 parents 를 따라 도달 가능한 모든 커밋(자기 자신 제외). BFS, O(V+E)."""
    visited = {start}
    found: list[str] = []
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for parent in commits[current].parents:
            if parent not in visited:
                visited.add(parent)
                found.append(parent)
                queue.append(parent)
    return found


def merge_sort(items: list, key) -> list:
    """안정 정렬(Stable) 병합 정렬. 평균/최악 모두 O(n log n), 추가 공간 O(n).

    동률이면 왼쪽(원래 앞쪽) 원소를 먼저 넣어 입력 순서를 유지한다.
    """
    if len(items) <= 1:
        return list(items)
    mid = len(items) // 2
    left, right = merge_sort(items[:mid], key), merge_sort(items[mid:], key)
    merged: list = []
    i = j = 0
    while i < len(left) and j < len(right):
        if key(right[j]) < key(left[i]):  # 엄격한 < 라서 동률이면 left 가 먼저
            merged.append(right[j])
            j += 1
        else:
            merged.append(left[i])
            i += 1
    merged.extend(left[i:])
    merged.extend(right[j:])
    return merged


def insertion_sort(items: list, key) -> list:
    """삽입 정렬. 안정. 평균/최악 O(n^2), 이미 정렬된 입력은 O(n), 추가 공간 O(1)."""
    a = list(items)
    for i in range(1, len(a)):
        current, current_key = a[i], key(a[i])
        j = i - 1
        while j >= 0 and key(a[j]) > current_key:  # 엄격한 > 라서 동률은 건너뛰지 않음 → 안정
            a[j + 1] = a[j]
            j -= 1
        a[j + 1] = current
    return a


def quick_sort(items: list, key) -> list:
    """퀵 정렬(제자리, Hoare 분할, median-of-three). 불안정. 평균 O(n log n), 최악 O(n^2).

    재귀 대신 명시적 스택을 쓰고, 큰 구간을 먼저 넣어 스택 깊이를 O(log n)으로 제한한다.
    """
    a = list(items)
    stack = [(0, len(a) - 1)]
    while stack:
        lo, hi = stack.pop()
        if lo >= hi:
            continue
        x, y, z = key(a[lo]), key(a[(lo + hi) // 2]), key(a[hi])
        pivot = max(min(x, y), min(max(x, y), z))  # 세 값의 중앙값
        i, j = lo, hi
        while i <= j:
            while key(a[i]) < pivot:
                i += 1
            while key(a[j]) > pivot:
                j -= 1
            if i <= j:
                a[i], a[j] = a[j], a[i]
                i += 1
                j -= 1
        left, right = (lo, j), (i, hi)
        # 큰 구간을 먼저 push → 작은 구간이 먼저 처리되어 스택이 작게 유지됨
        if (j - lo) > (hi - i):
            stack.extend([left, right])
        else:
            stack.extend([right, left])
    return a


SORT_ALGORITHMS = (("insertion", insertion_sort), ("merge", merge_sort), ("quick", quick_sort))
MAX_BENCH_SIZE = 10000  # 삽입 정렬이 O(n^2)라 너무 크면 오래 걸린다


def benchmark_sorts(sizes: list[int], seed: int = 42) -> list[str]:
    """입력 크기별 정렬 실행 시간(ms) 비교표. 랜덤 입력과 이미 정렬된 입력 두 가지."""
    rng = random.Random(seed)
    lines = ["Sorting benchmark (ms, lower is better)"]
    for title, make in (
        ("Random input", lambda n: [rng.randint(0, n) for _ in range(n)]),
        ("Already sorted input", lambda n: list(range(n))),
    ):
        lines.append(f"[{title}]")
        lines.append(f"{'n':>7} | " + " | ".join(f"{name:>9}" for name, _ in SORT_ALGORITHMS))
        for n in sizes:
            data = make(n)
            repeats = 3 if n <= 2000 else 1  # 작은 입력은 3번 중 최소값으로 잡음 줄이기
            cells, results = [], []
            for _, fn in SORT_ALGORITHMS:
                best = None
                for _ in range(repeats):
                    start = time.perf_counter()
                    out = fn(data, key=lambda v: v)
                    elapsed = (time.perf_counter() - start) * 1000
                    best = elapsed if best is None else min(best, elapsed)
                cells.append(f"{best:>9.2f}")
                results.append(out)
            if not (results[0] == results[1] == results[2]):  # 세 알고리즘 결과가 같은지 확인
                lines.append(f"{n:>7} | MISMATCH between algorithms")
                continue
            lines.append(f"{n:>7} | " + " | ".join(cells))
    return lines


def diff_lines(old: list[str], new: list[str]) -> list[tuple[str, str]]:
    """줄 단위 diff (LCS 기반). (' ' 공통 | '-' 삭제 | '+' 추가, 줄) 목록을 돌려준다.

    1) 앞뒤로 같은 줄을 먼저 잘라 DP 표 크기를 줄인다.
    2) 남은 구간의 LCS 길이를 뒤에서부터 DP로 구하고, 앞에서부터 따라가며 diff 를 만든다.
    시간/공간 O(n*m). 변경 구간에서는 삭제가 추가보다 먼저 나온다(git 과 같은 관례).
    """
    start = 0
    while start < len(old) and start < len(new) and old[start] == new[start]:
        start += 1
    end_old, end_new = len(old), len(new)
    while end_old > start and end_new > start and old[end_old - 1] == new[end_new - 1]:
        end_old -= 1
        end_new -= 1
    a, b = old[start:end_old], new[start:end_new]

    # dp[i][j] = a[i:] 와 b[j:] 의 LCS 길이
    dp = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) - 1, -1, -1):
        for j in range(len(b) - 1, -1, -1):
            if a[i] == b[j]:
                dp[i][j] = dp[i + 1][j + 1] + 1
            else:
                dp[i][j] = max(dp[i + 1][j], dp[i][j + 1])

    result = [(" ", line) for line in old[:start]]
    i = j = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            result.append((" ", a[i]))
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            result.append(("-", a[i]))
            i += 1
        else:
            result.append(("+", b[j]))
            j += 1
    result.extend(("-", line) for line in a[i:])
    result.extend(("+", line) for line in b[j:])
    result.extend((" ", line) for line in old[end_old:])
    return result


# ───────────────────────── CLI ─────────────────────────

INVALID = "Invalid args"
NO_REPO = "Repository not initialized. Run INIT first."
STANDALONE_COMMANDS = ("INIT", "DIFF", "BENCH")  # 저장소 없이도 쓸 수 있는 명령


class MiniGit:
    """한 줄 명령을 파싱해서 실행하고 출력할 줄 목록을 돌려준다."""

    def __init__(self) -> None:
        self.repo: Repository | None = None

    def run(self, line: str) -> list[str]:
        """한 줄을 파싱(shlex: 따옴표 지원, 명령어 대소문자 무시)해 cmd_* 로 보낸다."""
        try:
            tokens = shlex.split(line)
        except ValueError:  # 따옴표가 닫히지 않은 경우
            return [INVALID]
        if not tokens:
            return []
        command, args = tokens[0].upper(), tokens[1:]
        handler = getattr(self, f"cmd_{command.lower()}", None)
        if handler is None:
            return [f"Unknown command: {tokens[0]}"]
        if command not in STANDALONE_COMMANDS and self.repo is None:
            return [NO_REPO]
        return handler(args)

    # --- 저장소 / 브랜치 ---

    def cmd_init(self, args: list[str]) -> list[str]:
        """저장소 초기화: main 브랜치 생성, HEAD 설정, 작성자 지정."""
        if len(args) != 1 or not args[0].strip():
            return [INVALID]
        if self.repo is not None:
            return ["Repository already initialized."]
        self.repo = Repository(args[0])
        return ["Initialized repository.", "Current branch: main", f"Current user: {args[0]}"]

    def cmd_commit(self, args: list[str]) -> list[str]:
        """HEAD 를 부모로 하는 새 커밋을 만들고 역색인(author/keyword)을 갱신한다."""
        if len(args) != 1 or not args[0].strip():
            return [INVALID]
        commit = self.repo.commit(args[0])
        return [f"[{self.repo.head} {commit.hash}] {commit.message}"]

    def cmd_branch(self, args: list[str]) -> list[str]:
        """현재 HEAD 커밋을 가리키는 새 브랜치. 커밋이 아직 없으면 빈 브랜치(첫 커밋은 루트)가 된다."""
        if len(args) != 1 or not args[0].strip():
            return [INVALID]
        repo = self.repo
        if args[0] in repo.branches:
            return [f"Branch already exists: {args[0]}"]
        repo.branches[args[0]] = repo.head_commit
        return [f"Created branch: {args[0]}"]

    def cmd_switch(self, args: list[str]) -> list[str]:
        """HEAD 를 지정한 브랜치로 옮긴다."""
        if len(args) != 1:
            return [INVALID]
        if args[0] not in self.repo.branches:
            return [f"Unknown branch: {args[0]}"]
        self.repo.head = args[0]
        return [f"Switched to branch: {args[0]}"]

    def cmd_merge(self, args: list[str]) -> list[str]:
        """대상 브랜치를 현재 브랜치에 합치는 merge 커밋(부모 2개)을 만든다."""
        if len(args) != 1:
            return [INVALID]
        repo = self.repo
        if args[0] not in repo.branches:
            return [f"Unknown branch: {args[0]}"]
        if args[0] == repo.head:
            return ["Cannot merge a branch into itself."]
        target, current = repo.branches[args[0]], repo.head_commit
        if target is None or current is None:
            return ["No commits yet. Commit first."]
        # 대상이 이미 현재 커밋의 조상(또는 같은 커밋)이면 합칠 것이 없다
        if target == current or target in find_ancestors(current, repo.commits):
            return ["Already up to date."]
        commit = repo.commit(f"Merge branch {args[0]} into {repo.head}", extra_parent=target)
        return [f"[{repo.head} {commit.hash}] {commit.message}", f"Parents: {current} + {target}"]

    # --- 로그 / 탐색 ---

    def cmd_log(self, args: list[str]) -> list[str]:
        """부모 먼저(위상 정렬) 로그. --sort-by=date|author 면 직접 구현한 병합 정렬로 재정렬."""
        sort_by = None
        if args:
            option = args[0].lower()  # 옵션 이름/값은 대소문자 무시
            if len(args) != 1 or not option.startswith("--sort-by="):
                return [INVALID]
            sort_by = option.split("=", 1)[1]
            if sort_by not in ("date", "author"):
                return [INVALID]
        repo = self.repo
        commits = topological_order(repo.commits, repo.children)  # 부모 먼저
        if sort_by == "date":
            commits = merge_sort(commits, key=lambda c: c.timestamp)
        elif sort_by == "author":
            commits = merge_sort(commits, key=lambda c: c.author)
        if not commits:
            return ["No commits yet."]
        labels = repo.branch_labels()
        lines = []
        for c in commits:
            tag = f" [{', '.join(labels[c.hash])}]" if c.hash in labels else ""
            lines.append(f"commit {c.hash} ({c.author}, {c.timestamp}){tag}")
            lines.append(c.message)
        return lines

    def cmd_path(self, args: list[str]) -> list[str]:
        """두 커밋 사이 최단 경로(무방향). 없으면 'No path'."""
        if len(args) != 2:
            return [INVALID]
        for h in args:
            if h not in self.repo.commits:
                return [f"Unknown commit: {h}"]
        path = shortest_path(args[0], args[1], self.repo.neighbors)
        return ["No path"] if path is None else ["Path: " + " -> ".join(path)]

    def cmd_ancestors(self, args: list[str]) -> list[str]:
        """해당 커밋에서 도달 가능한 모든 조상 커밋을 출력한다."""
        if len(args) != 1:
            return [INVALID]
        if args[0] not in self.repo.commits:
            return [f"Unknown commit: {args[0]}"]
        found = find_ancestors(args[0], self.repo.commits)
        if not found:
            return ["No ancestors."]
        return [f"Ancestors ({len(found)}):"] + [
            f"- {h}: {self.repo.commits[h].message}" for h in found
        ]

    # --- 보너스: diff / 정렬 성능 비교 ---

    def cmd_diff(self, args: list[str]) -> list[str]:
        """(보너스) 두 텍스트 파일을 줄 단위로 비교해 추가/삭제/공통 줄을 출력한다."""
        if len(args) != 2:
            return [INVALID]
        contents = []
        for path in args:
            try:
                with open(path, encoding="utf-8") as f:
                    contents.append(f.read().splitlines())
            except FileNotFoundError:
                return [f"File not found: {path}"]
            except (OSError, UnicodeDecodeError):
                return [f"Cannot read file: {path}"]
        old, new = contents
        # 앞뒤 공통 줄을 뺀 구간끼리 DP 표를 만들므로 그 크기로 한도를 둔다
        if len(old) * len(new) > 25_000_000:
            return ["Files too large to diff."]
        changes = diff_lines(old, new)
        added = sum(1 for tag, _ in changes if tag == "+")
        removed = sum(1 for tag, _ in changes if tag == "-")
        common = len(changes) - added - removed
        if added == 0 and removed == 0:
            return ["Files are identical."]
        return [f"{tag} {line}" for tag, line in changes] + [
            f"{added} added, {removed} removed, {common} unchanged"
        ]

    def cmd_bench(self, args: list[str]) -> list[str]:
        """(보너스) 입력 크기별 정렬 알고리즘 실행 시간을 비교한다."""
        try:
            sizes = [int(a) for a in args] if args else [100, 1000, 5000]
        except ValueError:
            return [INVALID]
        if not sizes or any(n < 1 or n > MAX_BENCH_SIZE for n in sizes):
            return [f"{INVALID} (sizes must be 1..{MAX_BENCH_SIZE})"]
        return benchmark_sorts(sizes)

    # --- 검색 ---

    def cmd_search(self, args: list[str]) -> list[str]:
        """SEARCH <keyword> / SEARCH --author=<name>. 역색인으로 후보를 바로 가져온다."""
        if len(args) != 1:
            return [INVALID]
        index = self.repo.index
        if args[0].startswith("--author="):
            name = args[0].split("=", 1)[1]
            if not name:
                return [INVALID]
            hashes = index.search_author(name)
        elif args[0].startswith("--") or not args[0].strip():
            return [INVALID]
        else:
            hashes = index.search_keyword(args[0])
        if not hashes:
            return ["Found 0 commits."]
        unit = "commit" if len(hashes) == 1 else "commits"
        return [f"Found {len(hashes)} {unit}:"] + [
            f"- {h}: {self.repo.commits[h].message}" for h in hashes
        ]


def main() -> None:
    """mini-git> 프롬프트를 반복하는 REPL. exit / quit 로 종료."""
    app = MiniGit()
    print("Mini Git (exit / quit 로 종료)")
    while True:
        try:
            line = input("mini-git> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if line.strip().lower() in ("exit", "quit"):
            break
        for out in app.run(line):
            print(out)


if __name__ == "__main__":
    main()
