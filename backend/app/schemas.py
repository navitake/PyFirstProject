from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal["STR", "INT", "VIT", "DEX", "MND"]
Weekday = Annotated[int, Field(ge=0, le=6)]  # 0=月曜 … 6=日曜


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: Category
    due_date: date | None = None


class TaskUpdate(BaseModel):
    # 送られた項目だけを更新する。due_date に null を送ると期限を外す
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: Category | None = None
    due_date: date | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    category: Category
    due_date: date | None
    parent_id: int | None
    recurring_id: int | None
    created_at: datetime
    completed_at: datetime | None
    overdue: bool = False


class RecurringCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: Category
    weekdays: list[Weekday] = Field(min_length=1)


class RecurringUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: Category | None = None
    weekdays: list[Weekday] | None = Field(default=None, min_length=1)
    active: bool | None = None


class RecurringOut(BaseModel):
    id: int
    title: str
    category: Category
    weekdays: list[int]
    active: bool


class StatsOut(BaseModel):
    today: date
    week_start: date
    stats: dict[str, int]
    remaining_today: dict[str, int]


class TodayOut(BaseModel):
    stats: StatsOut
    tasks: list[TaskOut]


class GainOut(BaseModel):
    stat: Category
    amount: int
    capped: bool


class CompleteOut(BaseModel):
    task: TaskOut
    gain: GainOut | None  # 親タスク（分解元）を完了したときは加算なしで None
    stats: StatsOut


class AnalyzeIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class SubtaskOut(BaseModel):
    title: str
    category: Category


class AnalyzeOut(BaseModel):
    available: bool  # タスク解析のモデルが設定されているか
    category: Category | None = None
    subtasks: list[SubtaskOut] = []


class JobOut(BaseModel):
    tier: int
    name: str
    description: str


class CommandOut(BaseModel):
    stat: Category
    name: str
    enhance_pct: int  # 同カテゴリ完了数による強化（累計％）


class WeekCharacterOut(BaseModel):
    week_start: date  # 月曜
    week_end: date  # 日曜
    stats: dict[str, int]
    counts: dict[str, int]  # カテゴリごとの完了数（1日3件を超えた分は数えない）
    total: int
    jobs: list[JobOut]  # 条件を満たす職業（Tier の高い順。冒険者を含む）
    commands: list[CommandOut]  # 解禁されたタスクコマンド


class RunStart(BaseModel):
    week_start: date
    job: str = Field(min_length=1, max_length=20)
    perks: list[str] = []  # 持ち込むパーマネントスキル。アプリで装備しているものと同じでなければならない


class RunFinish(BaseModel):
    cleared: bool
    floor: int = Field(ge=0, le=7)  # プロトタイプは 6 フロア + ボス
    kills: int = Field(ge=0, le=100)
    points: int = Field(ge=0, le=1000)


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    week_start: date
    job: str
    status: Literal["started", "cleared", "failed"]
    floor: int
    kills: int
    points: int
    started_at: datetime
    finished_at: datetime | None


class CharacterOut(BaseModel):
    current: WeekCharacterOut  # 今週（まだ伸びる。お試しでのみ出撃できる）
    last: WeekCharacterOut  # 先週（日曜が終わって確定。出撃できる）
    last_run: RunOut | None  # 先週のキャラの出撃記録。あればもう出撃できない
    total_points: int  # これまでに獲得した攻略ポイントの合計
    history: list[RunOut]  # 過去の出撃（新しい順、最大10件）
    equipped_perks: list[str]  # 装備中のパーマネントスキル（出撃の URL に載せる）


class PerkOut(BaseModel):
    id: str
    name: str
    kind: Literal["passive", "active"]
    cost: int
    mp: int
    description: str
    learned: bool
    equipped: bool


class PerksOut(BaseModel):
    earned: int  # これまでに獲得した攻略ポイント
    spent: int  # 習得に使ったポイント
    available: int  # 使えるポイント
    perks: list[PerkOut]


class LoadoutIn(BaseModel):
    passive: list[str] = Field(default=[], max_length=2)
    active: str | None = None
