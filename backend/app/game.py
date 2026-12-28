"""ステータス計算（SPEC「ステータス成長システム」「完了とステータス」）。

今週のステータスは保存せず、今週の完了記録から毎回計算する。
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

STATS = ("STR", "INT", "VIT", "DEX", "MND")
STAT_MAX = 80
DAILY_LIMIT = 3
DAY_MULT = (1.0, 0.67, 0.33)


def base_gain(value: int) -> int:
    if value >= 80:
        return 0
    if value >= 68:
        return 1
    if value >= 55:
        return 2
    if value >= 40:
        return 3
    if value >= 20:
        return 4
    return 5


def round_half_up(x: float) -> int:
    # Python の round は偶数丸めなので、SPEC の「四捨五入」に合わせて自前で丸める
    return int(x + 0.5)


@dataclass(frozen=True)
class Completion:
    task_id: int
    category: str
    completed_at: datetime
    local_date: date


@dataclass(frozen=True)
class Gain:
    amount: int
    capped: bool  # その日そのカテゴリで上限（3件）を超えていたため加算なし


@dataclass
class WeekResult:
    stats: dict[str, int] = field(default_factory=lambda: dict.fromkeys(STATS, 0))
    gains: dict[int, Gain] = field(default_factory=dict)
    counts_by_day: dict[tuple[date, str], int] = field(default_factory=lambda: defaultdict(int))

    def remaining_today(self, today: date) -> dict[str, int]:
        return {s: max(0, DAILY_LIMIT - self.counts_by_day[(today, s)]) for s in STATS}


def compute_week(completions: list[Completion]) -> WeekResult:
    """今週の完了記録を完了した順に並べ、成長テーブルと日次乗数を当てはめる。"""
    result = WeekResult()
    for c in sorted(completions, key=lambda c: (c.completed_at, c.task_id)):
        n = result.counts_by_day[(c.local_date, c.category)]
        result.counts_by_day[(c.local_date, c.category)] = n + 1
        if n >= DAILY_LIMIT:
            result.gains[c.task_id] = Gain(0, capped=True)
            continue
        current = result.stats[c.category]
        amount = min(round_half_up(base_gain(current) * DAY_MULT[n]), STAT_MAX - current)
        result.stats[c.category] = current + amount
        result.gains[c.task_id] = Gain(amount, capped=False)
    return result


def counted_by_category(result: WeekResult) -> dict[str, int]:
    """カテゴリごとの完了数。1日3件を超えた分は数えない（タスクコマンドの解禁・強化に使う）。"""
    counts = dict.fromkeys(STATS, 0)
    for (_, stat), n in result.counts_by_day.items():
        counts[stat] += min(n, DAILY_LIMIT)
    return counts


# 職業の条件（SPEC「職業決定ロジック」。prototype/weekend-dungeon.html の JOBS と同じ並び）
@dataclass(frozen=True)
class Job:
    tier: int
    name: str
    needs: dict[str, int]  # ステータスごとの最低値。すべて満たすと候補になる
    description: str


def _all(v: int) -> dict[str, int]:
    return dict.fromkeys(STATS, v)


JOBS: tuple[Job, ...] = (
    Job(5, "覇王", {"STR": 45, "VIT": 45}, "武威と鉄壁を兼ね備えた征服者"),
    Job(5, "魔神", {"STR": 45, "INT": 45}, "魔力と武力を極めた破壊の化身"),
    Job(5, "光神官", {"INT": 40, "VIT": 40, "MND": 40}, "知・体・心を極めた高位神官"),
    Job(5, "幽冥王", {"DEX": 45, "MND": 45}, "捉えどころのない幻の存在"),
    Job(5, "絶対者", {"STR": 40, "INT": 40, "VIT": 40}, "あらゆる力を体現した頂点"),
    Job(4, "勇者", _all(25), "全能力が底上げされた真の万能職"),
    Job(3, "魔法剣士", {"STR": 20, "INT": 20}, "物理・魔法どちらも扱える万能アタッカー"),
    Job(3, "パラディン", {"STR": 20, "VIT": 20}, "攻防を兼ね備えた重装戦士"),
    Job(3, "竜騎士", {"STR": 20, "DEX": 20}, "高威力と高機動のジャンプ攻撃"),
    Job(3, "英雄", {"STR": 20, "MND": 20}, "極限状況で会心の一撃を放つ戦士"),
    Job(3, "賢者", {"INT": 20, "VIT": 20}, "攻・補・回復を器用にこなす"),
    Job(3, "召喚士", {"INT": 20, "DEX": 20}, "精霊を喚び素早く複数回行動"),
    Job(3, "星術師", {"INT": 20, "MND": 20}, "星を読みバフ・デバフを操る"),
    Job(3, "武闘家", {"VIT": 20, "DEX": 20}, "素手で高火力かつ回避も高い格闘家"),
    Job(3, "聖者", {"VIT": 20, "MND": 20}, "蘇生や強力回復を使う癒し手"),
    Job(3, "レンジャー", {"DEX": 20, "MND": 20}, "罠・連射・クリティカルに優れる狩人"),
    Job(2, "剣聖", {"STR": 30}, "会心ダメージが突出して高い剣の達人"),
    Job(2, "大魔道士", {"INT": 30}, "全体魔法や上位魔法を操る"),
    Job(2, "聖職者", {"VIT": 30}, "完全蘇生・強化回復が使える"),
    Job(2, "忍者", {"DEX": 30}, "先手必勝の奇襲と高回避"),
    Job(2, "禅師", {"MND": 30}, "低確率の超強力な奇跡を発動する"),
    Job(1, "戦士", {"STR": 15}, "低コストを刻む安定型前衛"),
    Job(1, "魔法使い", {"INT": 15}, "高コストで大火力"),
    Job(1, "僧侶", {"VIT": 15}, "耐えて回復しながら殴る"),
    Job(1, "盗賊", {"DEX": 15}, "会心と搦め手"),
    Job(1, "吟遊詩人", {"MND": 15}, "威力は低いが盤面をいじる"),
    Job(0, "冒険者", {}, "平均的な能力。成長余地が大きい"),
)


def eligible_jobs(stats: dict[str, int]) -> list[Job]:
    """条件を満たす職業を Tier の高い順に返す。冒険者は必ず含まれる。"""
    jobs = [j for j in JOBS if all(stats[k] >= v for k, v in j.needs.items())]
    return sorted(jobs, key=lambda j: -j.tier)


# タスクコマンド（SPEC「タスクコマンド」。1件で1つ目、3件で2つ目が解禁）
TASK_COMMANDS: dict[str, tuple[str, str]] = {
    "STR": ("重撃", "連撃"),
    "INT": ("弱点分析", "応用理論"),
    "VIT": ("回復食", "完全栄養"),
    "DEX": ("精密打撃", "手際良さ"),
    "MND": ("奇跡", "無心"),
}
SECOND_COMMAND_AT = 3


def enhance_pct(count: int) -> int:
    """同カテゴリ完了数による強化量（累計％）"""
    return 6 if count >= 4 else 5 if count == 3 else 3 if count == 2 else 0


def unlocked_commands(counts: dict[str, int]) -> list[tuple[str, str, int]]:
    """解禁されたタスクコマンドを (カテゴリ, コマンド名, 強化％) で返す"""
    out = []
    for stat in STATS:
        n = counts[stat]
        first, second = TASK_COMMANDS[stat]
        if n >= 1:
            out.append((stat, first, enhance_pct(n)))
        if n >= SECOND_COMMAND_AT:
            out.append((stat, second, enhance_pct(n)))
    return out


# パーマネントスキル（SPEC「メタプログレッション」。数値は★仮。prototype の PERKS と同じ）
@dataclass(frozen=True)
class Perk:
    id: str
    name: str
    kind: str  # passive / active
    cost: int  # 習得に使う攻略ポイント
    mp: int  # アクティブの消費MP（パッシブは 0）
    description: str


PERKS: tuple[Perk, ...] = (
    Perk("iron", "鉄の意志", "passive", 50, 0, "最大HP +10%"),
    Perk("wisdom", "知恵の泉", "passive", 50, 0, "最大MP +10%"),
    Perk("star", "集中の星", "passive", 30, 0, "MND +5"),
    Perk("elder", "先人の知恵", "passive", 60, 0, "回復薬を1個持って出発する"),
    Perk("charm", "清めの備え", "passive", 60, 0, "清めの塩を1個持って出発する"),
    Perk("tactics", "戦術の心得", "passive", 200, 0, "タスクコマンドの装備枠 +1（2→3）"),
    Perk("phoenix", "不死鳥の加護", "active", 150, 20, "使っておくと、このダンジョンで1度だけ倒れてもHP30%で立ち上がる"),
    Perk("sand", "時の砂", "active", 120, 15, "このあと続けて2回行動する（1戦1回）"),
    Perk("purify", "浄化の光", "active", 100, 10, "毒・麻痺・暗闇を消し、最大HPの30%を回復（1戦1回）"),
)
PERK_BY_ID = {p.id: p for p in PERKS}
MAX_PASSIVE = 2
MAX_ACTIVE = 1
