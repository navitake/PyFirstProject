from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .clock import Clock
from .game import (
    PERKS,
    PERK_BY_ID,
    Completion,
    WeekResult,
    compute_week,
    counted_by_category,
    eligible_jobs,
    unlocked_commands,
)
from .models import DungeonRun, LearnedPerk, RecurringTask, Task
from .schemas import CommandOut, JobOut, PerkOut, PerksOut, RecurringOut, StatsOut, TaskOut, WeekCharacterOut


def weekdays_to_mask(weekdays: list[int]) -> int:
    mask = 0
    for d in weekdays:
        mask |= 1 << d
    return mask


def mask_to_weekdays(mask: int) -> list[int]:
    return [d for d in range(7) if mask & (1 << d)]


def recurring_out(r: RecurringTask) -> RecurringOut:
    return RecurringOut(
        id=r.id,
        title=r.title,
        category=r.category,
        weekdays=mask_to_weekdays(r.weekday_mask),
        active=r.active,
    )


def task_out(task: Task, today: date) -> TaskOut:
    out = TaskOut.model_validate(task)
    out.overdue = task.completed_at is None and task.due_date is not None and task.due_date < today
    return out


def ensure_recurring_instances(db: Session, clock: Clock) -> None:
    """今日が該当日の繰り返しタスクについて、今日の分のタスクがなければ作る。

    やらなかった日の分は作らない（SPEC「繰り返しタスク」: 溜まらない）。
    """
    today = clock.today()
    bit = 1 << today.weekday()
    rules = db.scalars(select(RecurringTask).where(RecurringTask.active.is_(True))).all()
    existing = set(
        db.scalars(
            select(Task.recurring_id).where(
                Task.recurring_id.is_not(None), Task.due_date == today
            )
        ).all()
    )
    created = False
    for r in rules:
        if r.weekday_mask & bit and r.id not in existing:
            db.add(
                Task(
                    title=r.title,
                    category=r.category,
                    due_date=today,
                    recurring_id=r.id,
                    created_at=clock.now_utc(),
                )
            )
            created = True
    if created:
        db.commit()


def compute_week_result(db: Session, clock: Clock, week_start: date) -> WeekResult:
    """week_start（月曜）から7日間の完了記録でステータスを計算する"""
    parent_ids = set(
        db.scalars(select(Task.parent_id).where(Task.parent_id.is_not(None)).distinct()).all()
    )
    rows = db.scalars(
        select(Task).where(
            Task.completed_at.is_not(None),
            Task.completed_at >= clock.local_midnight_utc(week_start),
            Task.completed_at < clock.local_midnight_utc(week_start + timedelta(days=7)),
        )
    ).all()
    completions = [
        Completion(t.id, t.category, t.completed_at, clock.local_date(t.completed_at))
        for t in rows
        if t.id not in parent_ids  # 分解元の親タスクは加算しない
    ]
    return compute_week(completions)


def compute_stats(db: Session, clock: Clock) -> tuple[WeekResult, StatsOut]:
    week_start = clock.week_start()
    result = compute_week_result(db, clock, week_start)
    today = clock.today()
    return result, StatsOut(
        today=today,
        week_start=week_start,
        stats=result.stats,
        remaining_today=result.remaining_today(today),
    )


def week_character(db: Session, clock: Clock, week_start: date) -> WeekCharacterOut:
    """その週の完了記録から、ステータス・職業候補・解禁されたタスクコマンドをまとめる"""
    result = compute_week_result(db, clock, week_start)
    counts = counted_by_category(result)
    return WeekCharacterOut(
        week_start=week_start,
        week_end=week_start + timedelta(days=6),
        stats=result.stats,
        counts=counts,
        total=sum(counts.values()),
        jobs=[JobOut(tier=j.tier, name=j.name, description=j.description) for j in eligible_jobs(result.stats)],
        commands=[CommandOut(stat=s, name=n, enhance_pct=p) for s, n, p in unlocked_commands(counts)],
    )


def eligible_job_names(db: Session, clock: Clock, week_start: date) -> set[str]:
    result = compute_week_result(db, clock, week_start)
    return {j.name for j in eligible_jobs(result.stats)}


def equipped_perk_ids(db: Session) -> list[str]:
    ids = db.scalars(select(LearnedPerk.perk_id).where(LearnedPerk.equipped.is_(True))).all()
    order = [p.id for p in PERKS]
    return sorted(ids, key=order.index)


def perks_out(db: Session) -> PerksOut:
    earned = db.scalar(select(func.coalesce(func.sum(DungeonRun.points), 0)))
    learned = {lp.perk_id: lp for lp in db.scalars(select(LearnedPerk)).all()}
    spent = sum(PERK_BY_ID[pid].cost for pid in learned if pid in PERK_BY_ID)
    return PerksOut(
        earned=earned,
        spent=spent,
        available=earned - spent,
        perks=[
            PerkOut(
                id=p.id,
                name=p.name,
                kind=p.kind,
                cost=p.cost,
                mp=p.mp,
                description=p.description,
                learned=p.id in learned,
                equipped=p.id in learned and learned[p.id].equipped,
            )
            for p in PERKS
        ],
    )
