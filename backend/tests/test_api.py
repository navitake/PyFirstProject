import re
from datetime import datetime
from pathlib import Path

from app.game import PERKS


def create(client, title="ジムに行く", category="STR", **kw):
    r = client.post("/api/tasks", json={"title": title, "category": category, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def complete(client, task_id):
    r = client.post(f"/api/tasks/{task_id}/complete")
    assert r.status_code == 200, r.text
    return r.json()


def today_titles(client):
    return [t["title"] for t in client.get("/api/today").json()["tasks"]]


def test_complete_shows_gain_and_daily_cap(client):
    ids = [create(client, f"運動{i}", due_date="2026-10-26")["id"] for i in range(4)]
    gains = [complete(client, i)["gain"] for i in ids]
    assert [g["amount"] for g in gains] == [5, 3, 2, 0]
    assert gains[3]["capped"] is True
    stats = client.get("/api/stats").json()
    assert stats["stats"]["STR"] == 10
    assert stats["remaining_today"]["STR"] == 0


def test_uncomplete_reverts_stats_and_cannot_be_farmed(client):
    task = create(client)
    complete(client, task["id"])
    r = client.post(f"/api/tasks/{task['id']}/uncomplete").json()
    assert r["stats"]["stats"]["STR"] == 0
    for _ in range(5):  # 完了と取り消しを繰り返しても増えない
        complete(client, task["id"])
        client.post(f"/api/tasks/{task['id']}/uncomplete")
    assert complete(client, task["id"])["stats"]["stats"]["STR"] == 5


def test_deleting_completed_task_removes_its_gain(client):
    task = create(client)
    complete(client, task["id"])
    assert client.delete(f"/api/tasks/{task['id']}").status_code == 204
    assert client.get("/api/stats").json()["stats"]["STR"] == 0


def test_today_view_contents(client, clock):
    create(client, "期限なし")
    create(client, "今日まで", due_date="2026-10-26")
    create(client, "明日まで", due_date="2026-10-27")
    create(client, "昨日まで", due_date="2026-10-25")
    today = client.get("/api/today").json()["tasks"]
    titles = {t["title"]: t for t in today}
    assert set(titles) == {"今日まで", "昨日まで"}
    assert titles["昨日まで"]["overdue"] is True
    assert titles["今日まで"]["overdue"] is False


def test_completed_today_stays_visible_until_midnight(client, clock):
    task = create(client, "今日まで", due_date="2026-10-26")
    complete(client, task["id"])
    assert today_titles(client) == ["今日まで"]
    clock.set(datetime(2026, 10, 27, 0, 1))
    assert today_titles(client) == []


def test_all_tasks_sorted_by_due_date_with_undated_last(client):
    create(client, "期限なし")
    create(client, "来週", due_date="2026-11-02")
    create(client, "明日", due_date="2026-10-27")
    titles = [t["title"] for t in client.get("/api/tasks").json()]
    assert titles == ["明日", "来週", "期限なし"]


def test_week_resets_on_monday(client, clock):
    clock.set(datetime(2026, 11, 1, 23, 0))  # 日曜
    complete(client, create(client)["id"])
    assert client.get("/api/stats").json()["stats"]["STR"] == 5
    clock.set(datetime(2026, 11, 2, 0, 0))  # 月曜 0:00
    stats = client.get("/api/stats").json()
    assert stats["stats"]["STR"] == 0
    assert stats["week_start"] == "2026-11-02"


def test_day_boundary_uses_local_midnight(client, clock):
    # 日本時間 23:59 と 0:00 は別の日として数える（UTC では同じ日）
    clock.set(datetime(2026, 10, 27, 23, 59))
    for i in range(3):
        complete(client, create(client, f"a{i}")["id"])
    clock.set(datetime(2026, 10, 28, 0, 0))
    assert complete(client, create(client, "b")["id"])["gain"]["amount"] == 5


def test_recurring_creates_today_instance_only_on_matching_days(client, clock):
    r = client.post(
        "/api/recurring",
        json={"title": "ランニング", "category": "STR", "weekdays": [0, 2]},  # 月・水
    )
    assert r.status_code == 201
    assert today_titles(client) == ["ランニング"]  # 月曜
    assert today_titles(client) == ["ランニング"]  # 2回開いても増えない
    clock.set(datetime(2026, 10, 27, 9, 0))  # 火曜
    assert today_titles(client) == []
    clock.set(datetime(2026, 10, 28, 9, 0))  # 水曜
    assert today_titles(client) == ["ランニング"]


def test_missed_recurring_does_not_pile_up(client, clock):
    client.post("/api/recurring", json={"title": "読書", "category": "INT", "weekdays": list(range(7))})
    today_titles(client)  # 月曜の分を作るだけで完了しない
    clock.set(datetime(2026, 10, 27, 9, 0))
    assert today_titles(client) == ["読書"]  # 火曜の分だけ。月曜の分は持ち越さない
    assert [t["title"] for t in client.get("/api/tasks").json()] == ["読書"]


def test_stopping_recurring_removes_todays_open_instance(client):
    rule = client.post(
        "/api/recurring", json={"title": "瞑想", "category": "MND", "weekdays": [0]}
    ).json()
    assert today_titles(client) == ["瞑想"]
    client.patch(f"/api/recurring/{rule['id']}", json={"active": False})
    assert today_titles(client) == []


def test_deleting_recurring_keeps_completed_history(client):
    rule = client.post(
        "/api/recurring", json={"title": "料理", "category": "VIT", "weekdays": [0]}
    ).json()
    task_id = client.get("/api/today").json()["tasks"][0]["id"]
    complete(client, task_id)
    assert client.delete(f"/api/recurring/{rule['id']}").status_code == 204
    assert client.get("/api/stats").json()["stats"]["VIT"] == 5


def test_parent_task_is_not_counted(client):
    parent = create(client, "プレゼン資料を作る", "DEX")
    # 分解はLLM導入後に画面から行う。ここではデータとして親子を作って数え方だけ確かめる
    from app.db import get_db
    from app.main import app
    from app.models import Task

    db = next(app.dependency_overrides[get_db]())
    db.add(Task(title="構成を考える", category="DEX", parent_id=parent["id"], created_at=datetime(2026, 10, 26)))
    db.commit()
    assert complete(client, parent["id"])["gain"] is None
    assert client.get("/api/stats").json()["stats"]["DEX"] == 0


def test_validation(client):
    assert client.post("/api/tasks", json={"title": "", "category": "STR"}).status_code == 422
    assert client.post("/api/tasks", json={"title": "x", "category": "LUK"}).status_code == 422
    assert (
        client.post("/api/recurring", json={"title": "x", "category": "STR", "weekdays": [7]}).status_code
        == 422
    )
    task = create(client)
    assert client.patch(f"/api/tasks/{task['id']}", json={"title": None}).status_code == 422
    r = client.patch(f"/api/tasks/{task['id']}", json={"due_date": "2026-10-30"})
    assert r.json()["due_date"] == "2026-10-30"
    r = client.patch(f"/api/tasks/{task['id']}", json={"due_date": None})
    assert r.json()["due_date"] is None


def test_analyze_reports_unavailable_without_model(client):
    r = client.post("/api/analyze", json={"text": "部屋を片付ける"})
    assert r.json() == {"available": False, "category": None, "subtasks": []}


def test_character_shows_current_and_last_week(client, clock):
    # 先週（2026-10-19〜25）の日曜に運動を4件、学習を1件
    clock.set(datetime(2026, 10, 25, 20, 0))
    for i in range(4):
        complete(client, create(client, f"運動{i}")["id"])
    complete(client, create(client, "読書", category="INT")["id"])
    # 今週の月曜に仕事を1件
    clock.set(datetime(2026, 10, 26, 9, 0))
    complete(client, create(client, "報告書", category="DEX")["id"])

    r = client.get("/api/character").json()
    last, current = r["last"], r["current"]
    assert last["week_start"] == "2026-10-19" and last["week_end"] == "2026-10-25"
    assert last["stats"]["STR"] == 10 and last["stats"]["INT"] == 5
    assert last["counts"]["STR"] == 3  # 上限を超えた4件目は数えない
    assert last["total"] == 4
    assert [c["name"] for c in last["commands"]] == ["重撃", "連撃", "弱点分析"]
    assert last["jobs"][-1]["name"] == "冒険者"
    assert current["stats"]["DEX"] == 5 and current["stats"]["STR"] == 0
    assert [c["name"] for c in current["commands"]] == ["精密打撃"]


def test_dungeon_run_once_per_week(client, clock):
    clock.set(datetime(2026, 10, 25, 20, 0))  # 先週の日曜に運動を3件
    for i in range(3):
        complete(client, create(client, f"運動{i}")["id"])
    clock.set(datetime(2026, 10, 26, 9, 0))

    # 今週のキャラ（お試し）は記録できない
    assert client.post("/api/runs", json={"week_start": "2026-10-26", "job": "冒険者"}).status_code == 422
    # ステータスが足りない職業は選べない（STR 10）
    assert client.post("/api/runs", json={"week_start": "2026-10-19", "job": "戦士"}).status_code == 422

    r = client.post("/api/runs", json={"week_start": "2026-10-19", "job": "冒険者"})
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["status"] == "started"
    # 2回目の出撃はできない
    assert client.post("/api/runs", json={"week_start": "2026-10-19", "job": "冒険者"}).status_code == 409

    ch = client.get("/api/character").json()
    assert ch["last_run"]["status"] == "started"

    body = {"cleared": False, "floor": 3, "kills": 4, "points": 30}
    r = client.post(f"/api/runs/{run['id']}/finish", json=body)
    assert r.json()["status"] == "failed"
    assert client.post(f"/api/runs/{run['id']}/finish", json=body).status_code == 409

    ch = client.get("/api/character").json()
    assert ch["last_run"]["points"] == 30
    assert ch["total_points"] == 30
    assert [h["week_start"] for h in ch["history"]] == ["2026-10-19"]


def _earn_points(client, clock, points):
    """先週のキャラで出撃して points を獲得したことにする"""
    clock.set(datetime(2026, 10, 25, 20, 0))
    complete(client, create(client, "運動")["id"])
    clock.set(datetime(2026, 10, 26, 9, 0))
    perks = client.get("/api/character").json()["equipped_perks"]
    run = client.post("/api/runs", json={"week_start": "2026-10-19", "job": "冒険者", "perks": perks}).json()
    client.post(f"/api/runs/{run['id']}/finish", json={"cleared": True, "floor": 7, "kills": 5, "points": points})


def test_learn_and_equip_perks(client, clock):
    _earn_points(client, clock, 110)
    p = client.get("/api/perks").json()
    assert p["available"] == 110
    assert client.post("/api/perks/tactics/learn").status_code == 422  # 200pt 足りない
    assert client.post("/api/perks/iron/learn").json()["available"] == 60
    assert client.post("/api/perks/iron/learn").status_code == 409
    client.post("/api/perks/star/learn")  # 30pt
    assert client.get("/api/perks").json()["available"] == 30

    # 習得していないものは装備できない
    assert client.put("/api/perks/loadout", json={"passive": ["iron", "elder"]}).status_code == 422
    # アクティブ枠にパッシブは入らない
    assert client.put("/api/perks/loadout", json={"active": "iron"}).status_code == 422
    r = client.put("/api/perks/loadout", json={"passive": ["star", "iron"]}).json()
    assert [x["id"] for x in r["perks"] if x["equipped"]] == ["iron", "star"]
    assert client.get("/api/character").json()["equipped_perks"] == ["iron", "star"]


def test_perks_match_prototype():
    """サーバとプロトタイプで、パーマネントスキルの名前・種類・ポイントがずれていないこと"""
    html = (Path(__file__).parents[2] / "prototype" / "weekend-dungeon.html").read_text(encoding="utf-8")
    block = html.split("const PERKS = [", 1)[1].split("];", 1)[0]
    found = re.findall(r"\{id:'(\w+)',\s*n:'([^']+)',\s*kind:'(\w+)',\s*cost:(\d+)", block)
    assert found == [(p.id, p.name, p.kind, str(p.cost)) for p in PERKS]


def test_run_requires_current_loadout(client, clock):
    _earn_points(client, clock, 60)  # 10/19 の週を使う
    client.post("/api/perks/iron/learn")
    client.put("/api/perks/loadout", json={"passive": ["iron"]})
    clock.set(datetime(2026, 11, 1, 20, 0))  # 10/26 の週の日曜
    complete(client, create(client, "運動2")["id"])
    clock.set(datetime(2026, 11, 2, 9, 0))
    body = {"week_start": "2026-10-26", "job": "冒険者"}
    assert client.post("/api/runs", json={**body, "perks": []}).status_code == 409
    assert client.post("/api/runs", json={**body, "perks": ["iron"]}).status_code == 201
