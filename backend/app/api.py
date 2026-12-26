from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .analyzer import get_analyzer
from .clock import Clock, get_clock
from .db import get_db
from .game import MAX_ACTIVE, MAX_PASSIVE, PERK_BY_ID
from .models import DungeonRun, LearnedPerk, RecurringTask, Task
from .schemas import (
    AnalyzeIn,
    AnalyzeOut,
    CharacterOut,
    LoadoutIn,
    PerksOut,
    CompleteOut,
    GainOut,
    RecurringCreate,
    RecurringOut,
    RecurringUpdate,
    RunFinish,
    RunOut,
    RunStart,
    StatsOut,
    SubtaskOut,
    TaskCreate,
    TaskOut,
    TaskUpdate,
    TodayOut,
)
from .services import (
    compute_stats,
    ensure_recurring_instances,
    recurring_out,
    task_out,
    eligible_job_names,
    equipped_perk_ids,
    perks_out,
    week_character,
    weekdays_to_mask,
)

router = APIRouter(prefix="/api")


def get_task(db: Session, task_id: int) -> Task:
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(404, "タスクが見つかりません")
    return task


@router.get("/today", response_model=TodayOut)
def today_view(db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    ensure_recurring_instances(db, clock)
    today = clock.today()
    tasks = db.scalars(
        select(Task).where(
            or_(
                # 期限が今日以前の未完了タスク（繰り返しタスクは今日の分だけ）
                (Task.completed_at.is_(None))
                & (Task.due_date <= today)
                & (or_(Task.recurring_id.is_(None), Task.due_date == today)),
                # 今日完了したタスク
                Task.completed_at >= clock.local_midnight_utc(today),
            )
        )
    ).all()
    tasks = sorted(
        tasks,
        key=lambda t: (t.completed_at is not None, t.completed_at or t.created_at, t.id),
    )
    _, stats = compute_stats(db, clock)
    return TodayOut(stats=stats, tasks=[task_out(t, today) for t in tasks])


@router.get("/tasks", response_model=list[TaskOut])
def list_open_tasks(db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    """未完了のタスク全部。期限が近い順、期限なしは最後。過去の繰り返し分は含めない。"""
    today = clock.today()
    tasks = db.scalars(
        select(Task).where(
            Task.completed_at.is_(None),
            or_(Task.recurring_id.is_(None), Task.due_date == today),
        )
    ).all()
    tasks = sorted(tasks, key=lambda t: (t.due_date is None, t.due_date or today, t.id))
    return [task_out(t, today) for t in tasks]


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    task = Task(**body.model_dump(), created_at=clock.now_utc())
    db.add(task)
    db.commit()
    return task_out(task, clock.today())


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: int,
    body: TaskUpdate,
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    task = get_task(db, task_id)
    for key in body.model_fields_set:
        value = getattr(body, key)
        if value is None and key != "due_date":
            raise HTTPException(422, f"{key} は空にできません")
        setattr(task, key, value)
    db.commit()
    return task_out(task, clock.today())


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, db: Session = Depends(get_db)):
    db.delete(get_task(db, task_id))
    db.commit()
    return Response(status_code=204)


@router.post("/tasks/{task_id}/complete", response_model=CompleteOut)
def complete_task(task_id: int, db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    task = get_task(db, task_id)
    if task.completed_at is None:
        task.completed_at = clock.now_utc()
        db.commit()
    result, stats = compute_stats(db, clock)
    gain = result.gains.get(task.id)
    return CompleteOut(
        task=task_out(task, clock.today()),
        gain=GainOut(stat=task.category, amount=gain.amount, capped=gain.capped) if gain else None,
        stats=stats,
    )


@router.post("/tasks/{task_id}/uncomplete", response_model=CompleteOut)
def uncomplete_task(task_id: int, db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    task = get_task(db, task_id)
    task.completed_at = None
    db.commit()
    _, stats = compute_stats(db, clock)
    return CompleteOut(task=task_out(task, clock.today()), gain=None, stats=stats)


@router.get("/stats", response_model=StatsOut)
def week_stats(db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    return compute_stats(db, clock)[1]


@router.get("/character", response_model=CharacterOut)
def character(db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    """今週の見込みと、確定した先週のキャラクター（SPEC「アプリとダンジョンのつなぎ方」）"""
    week_start = clock.week_start()
    last_start = week_start - timedelta(days=7)
    return CharacterOut(
        current=week_character(db, clock, week_start),
        last=week_character(db, clock, last_start),
        last_run=db.scalar(select(DungeonRun).where(DungeonRun.week_start == last_start)),
        total_points=db.scalar(select(func.coalesce(func.sum(DungeonRun.points), 0))),
        history=db.scalars(select(DungeonRun).order_by(DungeonRun.week_start.desc()).limit(10)).all(),
        equipped_perks=equipped_perk_ids(db),
    )


@router.post("/runs", response_model=RunOut, status_code=201)
def start_run(body: RunStart, db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    """先週のキャラで出撃する。1週につき1回だけ（キャラは1回の挑戦で消滅する）"""
    last_start = clock.week_start() - timedelta(days=7)
    if body.week_start != last_start:
        raise HTTPException(422, "出撃できるのは先週のキャラだけです")
    if db.scalar(select(DungeonRun).where(DungeonRun.week_start == last_start)):
        raise HTTPException(409, "先週のキャラはもう出撃しました。次の週のキャラを育てましょう")
    if body.job not in eligible_job_names(db, clock, last_start):
        raise HTTPException(422, "その職業は先週のステータスでは選べません")
    if sorted(body.perks) != sorted(equipped_perk_ids(db)):
        raise HTTPException(409, "パーマネントスキルの装備が変わっています。キャラ画面から出撃し直してください")
    run = DungeonRun(
        week_start=last_start, job=body.job, status="started", started_at=clock.now_utc()
    )
    db.add(run)
    db.commit()
    return run


@router.post("/runs/{run_id}/finish", response_model=RunOut)
def finish_run(
    run_id: int, body: RunFinish, db: Session = Depends(get_db), clock: Clock = Depends(get_clock)
):
    run = db.get(DungeonRun, run_id)
    if run is None:
        raise HTTPException(404, "出撃の記録が見つかりません")
    if run.status != "started":
        raise HTTPException(409, "この出撃の結果はもう記録されています")
    run.status = "cleared" if body.cleared else "failed"
    run.floor, run.kills, run.points = body.floor, body.kills, body.points
    run.finished_at = clock.now_utc()
    db.commit()
    return run


@router.get("/perks", response_model=PerksOut)
def list_perks(db: Session = Depends(get_db)):
    return perks_out(db)


@router.post("/perks/{perk_id}/learn", response_model=PerksOut)
def learn_perk(perk_id: str, db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    perk = PERK_BY_ID.get(perk_id)
    if perk is None:
        raise HTTPException(404, "そのスキルはありません")
    if db.scalar(select(LearnedPerk).where(LearnedPerk.perk_id == perk_id)):
        raise HTTPException(409, "もう習得しています")
    if perks_out(db).available < perk.cost:
        raise HTTPException(422, "攻略ポイントが足りません")
    db.add(LearnedPerk(perk_id=perk_id, equipped=False, learned_at=clock.now_utc()))
    db.commit()
    return perks_out(db)


@router.put("/perks/loadout", response_model=PerksOut)
def set_loadout(body: LoadoutIn, db: Session = Depends(get_db)):
    """出撃に持ち込むスキルを決める（パッシブ2つ＋アクティブ1つまで）"""
    wanted = set(body.passive) | ({body.active} if body.active else set())
    for pid in wanted:
        if pid not in PERK_BY_ID:
            raise HTTPException(404, "そのスキルはありません")
    if len(set(body.passive)) > MAX_PASSIVE or any(PERK_BY_ID[p].kind != "passive" for p in body.passive):
        raise HTTPException(422, f"パッシブは{MAX_PASSIVE}つまでです")
    if body.active and PERK_BY_ID[body.active].kind != "active":
        raise HTTPException(422, f"アクティブは{MAX_ACTIVE}つまでです")
    learned = db.scalars(select(LearnedPerk)).all()
    if not wanted <= {lp.perk_id for lp in learned}:
        raise HTTPException(422, "習得していないスキルは装備できません")
    for lp in learned:
        lp.equipped = lp.perk_id in wanted
    db.commit()
    return perks_out(db)


@router.get("/recurring", response_model=list[RecurringOut])
def list_recurring(db: Session = Depends(get_db)):
    return [recurring_out(r) for r in db.scalars(select(RecurringTask).order_by(RecurringTask.id))]


@router.post("/recurring", response_model=RecurringOut, status_code=201)
def create_recurring(
    body: RecurringCreate, db: Session = Depends(get_db), clock: Clock = Depends(get_clock)
):
    rule = RecurringTask(
        title=body.title,
        category=body.category,
        weekday_mask=weekdays_to_mask(body.weekdays),
        active=True,
        created_at=clock.now_utc(),
    )
    db.add(rule)
    db.commit()
    return recurring_out(rule)


@router.patch("/recurring/{rule_id}", response_model=RecurringOut)
def update_recurring(
    rule_id: int,
    body: RecurringUpdate,
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    rule = db.get(RecurringTask, rule_id)
    if rule is None:
        raise HTTPException(404, "繰り返しタスクが見つかりません")
    for key in body.model_fields_set:
        value = getattr(body, key)
        if value is None:
            raise HTTPException(422, f"{key} は空にできません")
        if key == "weekdays":
            rule.weekday_mask = weekdays_to_mask(value)
        else:
            setattr(rule, key, value)
    # 今日の分がまだ未完了なら、変更後の内容に合わせる（止めた・曜日から外した場合は消す）
    today_task = db.scalars(
        select(Task).where(
            Task.recurring_id == rule.id,
            Task.due_date == clock.today(),
            Task.completed_at.is_(None),
        )
    ).first()
    if today_task is not None:
        if not rule.active or not rule.weekday_mask & (1 << clock.today().weekday()):
            db.delete(today_task)
        else:
            today_task.title = rule.title
            today_task.category = rule.category
    db.commit()
    return recurring_out(rule)


@router.delete("/recurring/{rule_id}", status_code=204)
def delete_recurring(rule_id: int, db: Session = Depends(get_db)):
    rule = db.get(RecurringTask, rule_id)
    if rule is None:
        raise HTTPException(404, "繰り返しタスクが見つかりません")
    # 未完了の分は消し、完了済みの分はステータスの記録として残す
    for t in db.scalars(
        select(Task).where(Task.recurring_id == rule.id, Task.completed_at.is_(None))
    ):
        db.delete(t)
    db.delete(rule)
    db.commit()
    return Response(status_code=204)


@router.post("/analyze", response_model=AnalyzeOut)
def analyze(body: AnalyzeIn):
    analyzer = get_analyzer()
    if analyzer is None:
        return AnalyzeOut(available=False)
    result = analyzer.analyze(body.text)
    return AnalyzeOut(
        available=True,
        category=result.category,
        subtasks=[SubtaskOut(title=s.title, category=s.category) for s in result.subtasks],
    )
