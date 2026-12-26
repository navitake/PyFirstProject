from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

# 日時はすべて UTC（タイムゾーンなし）で保存し、表示や日付の判定のときにユーザーのタイムゾーンへ変換する


class RecurringTask(Base):
    __tablename__ = "recurring_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(3))
    # 繰り返す曜日のビット（月曜 = 1、火曜 = 2、… 日曜 = 64）。毎日なら 127
    weekday_mask: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(3))
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=True
    )
    recurring_id: Mapped[int | None] = mapped_column(
        ForeignKey("recurring_tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)


class DungeonRun(Base):
    """週1回の本番の出撃（SPEC「ダンジョンの結果の記録」）。お試し出撃は記録しない"""

    __tablename__ = "dungeon_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    week_start: Mapped[date] = mapped_column(Date, unique=True)  # どの週のキャラか（月曜）
    job: Mapped[str] = mapped_column(String(20))
    # started: 出撃して結果がまだ届いていない（途中で閉じたら失敗扱いで表示する）/ cleared / failed
    status: Mapped[str] = mapped_column(String(10))
    floor: Mapped[int] = mapped_column(Integer, default=0)
    kills: Mapped[int] = mapped_column(Integer, default=0)
    points: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class LearnedPerk(Base):
    """習得したパーマネントスキル。equipped は出撃に持ち込むか（パッシブ2つ＋アクティブ1つまで）"""

    __tablename__ = "learned_perks"

    id: Mapped[int] = mapped_column(primary_key=True)
    perk_id: Mapped[str] = mapped_column(String(20), unique=True)
    equipped: Mapped[bool] = mapped_column(Boolean, default=False)
    learned_at: Mapped[datetime] = mapped_column(DateTime)
