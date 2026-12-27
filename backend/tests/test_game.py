from datetime import date, datetime, timedelta

from app.game import Completion, base_gain, compute_week

MON = date(2026, 10, 26)


def completions(category: str, per_day: list[int]) -> list[Completion]:
    """per_day[i] 件を i 日目に完了したことにする"""
    out = []
    task_id = 0
    for day, n in enumerate(per_day):
        d = MON + timedelta(days=day)
        for i in range(n):
            task_id += 1
            out.append(Completion(task_id, category, datetime(d.year, d.month, d.day, 1, i), d))
    return out


def test_base_gain_table():
    assert [base_gain(v) for v in (0, 19, 20, 39, 40, 54, 55, 67, 68, 79, 80)] == [
        5, 5, 4, 4, 3, 3, 2, 2, 1, 1, 0,
    ]


def test_daily_multiplier_matches_spec():
    # SPEC: 0〜19 の帯は 1件目+5 / 2件目+3 / 3件目+2、4件目以降は加算なし
    result = compute_week(completions("STR", [4]))
    assert [result.gains[i].amount for i in (1, 2, 3, 4)] == [5, 3, 2, 0]
    assert result.gains[4].capped
    assert result.stats["STR"] == 10


def test_growth_per_day_at_three_tasks():
    # SPEC「主要しきい値への到達目安」: 1日3件ずつ続けたときの各日の終わりの値
    expected = [10, 20, 28, 36, 43, 49, 55]
    for days, value in enumerate(expected, start=1):
        assert compute_week(completions("STR", [3] * days)).stats["STR"] == value


def test_growth_per_day_at_one_task():
    expected = [5, 10, 15, 20, 24, 28, 32]
    for days, value in enumerate(expected, start=1):
        assert compute_week(completions("STR", [1] * days)).stats["STR"] == value


def test_daily_limit_is_per_category():
    week = completions("STR", [3]) + [
        Completion(100, "INT", datetime(2026, 10, 26, 2, 0), MON),
    ]
    result = compute_week(week)
    assert result.stats == {"STR": 10, "INT": 5, "VIT": 0, "DEX": 0, "MND": 0}
    assert result.remaining_today(MON) == {"STR": 0, "INT": 2, "VIT": 3, "DEX": 3, "MND": 3}


def test_stat_caps_at_80():
    # 1週間では 80 に届かないので、日数を増やして上限で止まることだけ確かめる
    result = compute_week(completions("MND", [3] * 30))
    assert result.stats["MND"] == 80


def test_jobs_and_commands_from_week():
    from app.game import counted_by_category, eligible_jobs, unlocked_commands

    day = date(2026, 10, 26)
    comps = [
        Completion(i, "STR", datetime(2026, 10, 26, 9, i), day) for i in range(5)
    ] + [Completion(10, "INT", datetime(2026, 10, 26, 10, 0), day)]
    result = compute_week(comps)
    counts = counted_by_category(result)
    assert counts["STR"] == 3  # 4件目以降は数えない
    assert counts["INT"] == 1
    assert [c[1] for c in unlocked_commands(counts)] == ["重撃", "連撃", "弱点分析"]
    assert [j.name for j in eligible_jobs(result.stats)] == ["冒険者"]  # STR 10
    assert [j.name for j in eligible_jobs({"STR": 30, "INT": 20, "VIT": 0, "DEX": 0, "MND": 0})] == [
        "魔法剣士", "剣聖", "戦士", "魔法使い", "冒険者",
    ]


def test_top_tier_jobs_are_reachable_within_a_week():
    # SPEC「最上級職」: 2種類は1日2件を7日、3種類は1日2件を6日で届く
    from app.game import eligible_jobs

    def tiers5(categories: list[str], days: int) -> list[str]:
        stats = dict.fromkeys(("STR", "INT", "VIT", "DEX", "MND"), 0)
        for c in categories:
            stats[c] = compute_week(completions(c, [2] * days)).stats[c]
        return [j.name for j in eligible_jobs(stats) if j.tier == 5]

    assert tiers5(["STR", "VIT"], 7) == ["覇王"]
    assert tiers5(["DEX", "MND"], 7) == ["幽冥王"]
    assert tiers5(["STR", "VIT"], 6) == []
    assert tiers5(["INT", "VIT", "MND"], 6) == ["光神官"]
    assert tiers5(["STR", "INT", "VIT"], 6) == ["絶対者"]
