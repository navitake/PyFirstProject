"use client";

import { useCallback, useEffect, useState } from "react";
import { useShell } from "@/components/AppShell";
import { api, type Character, type Perks, type Run, type WeekCharacter } from "@/lib/api";
import { CATEGORIES, STATS } from "@/lib/categories";

function md(iso: string) {
  const [, m, d] = iso.split("-");
  return `${+m}/${+d}`;
}

/** プロトタイプのダンジョンを、その週のステータスで開く URL */
function dungeonUrl(w: WeekCharacter, kind: "last" | "trial", perks: string[]) {
  const p = new URLSearchParams({
    from: "app",
    kind,
    week: w.week_start,
    s: STATS.map((k) => w.stats[k]).join(","),
    c: STATS.map((k) => w.counts[k]).join(","),
    p: perks.join(","),
  });
  return `/dungeon#${p.toString()}`;
}

const FLOORS = 7; // プロトタイプは 6 フロア + ボス

function runLabel(r: Run) {
  if (r.status === "cleared") return "クリア";
  if (r.status === "failed") return r.floor >= FLOORS ? "ボスに敗北" : `フロア${r.floor}で力尽きた`;
  return "途中で終わった（結果が届いていない）";
}

function RunResult({ r }: { r: Run }) {
  return (
    <div className={`run-result ${r.status}`}>
      <div className="run-head">
        <strong>{r.job}</strong>
        <span>{runLabel(r)}</span>
      </div>
      <div className="hint num">
        撃破 {r.kills}体 ・ 攻略ポイント {r.points}pt
      </div>
      <p className="hint">このキャラは役目を終えました。次の出撃は今週のキャラが日曜に確定してからです。</p>
    </div>
  );
}

function WeekCard({
  w,
  kind,
  run,
  perks,
}: {
  w: WeekCharacter;
  kind: "last" | "trial";
  run?: Run | null;
  perks: string[];
}) {
  return (
    <section className="card">
      <div className="card-head">
        <h2>{kind === "last" ? "先週のキャラ" : "今週の見込み"}</h2>
        <span className="date num">
          {md(w.week_start)}〜{md(w.week_end)}
        </span>
      </div>

      <div className="char-stats">
        {CATEGORIES.map(({ stat, label }) => (
          <div key={stat} className="char-stat" data-stat={stat} title={label}>
            <span className="stat-key">{stat}</span>
            <span className="stat-val num">{w.stats[stat]}</span>
            <span className="char-count num">{w.counts[stat]}件</span>
          </div>
        ))}
      </div>

      <h3 className="section">職業候補</h3>
      <p className="char-line">
        {w.jobs.map((j, i) => (
          <span key={j.name} className={`tag plain ${i === 0 ? "strong" : ""}`} title={j.description}>
            {j.name}（T{j.tier}）
          </span>
        ))}
      </p>

      <h3 className="section">解禁されたタスクコマンド</h3>
      <p className="char-line">
        {w.commands.length === 0 ? (
          <span className="hint">なし。職業スキルだけで戦うことになります</span>
        ) : (
          w.commands.map((c) => (
            <span key={c.name} className="tag" data-stat={c.stat}>
              {c.name}
              {c.enhance_pct > 0 && ` +${c.enhance_pct}%`}
            </span>
          ))
        )}
      </p>

      {kind === "last" && run ? (
        <RunResult r={run} />
      ) : kind === "last" ? (
        <>
          <a className="btn primary block" href={dungeonUrl(w, "last", perks)}>
            このステータスでダンジョンへ
          </a>
          <p className="hint">
            出撃は1週につき1回で、出発した時点でこのキャラを使ったことになります。職業とタスクコマンドの装備は、ダンジョン側の画面で選びます。
          </p>
        </>
      ) : (
        <>
          <p className="hint">
            日曜が終わるとこのステータスで確定し、出撃できるようになります。
            下のボタンは今の時点のステータスで試すだけで、結果は記録されません。
          </p>
          <a className="btn ghost block" href={dungeonUrl(w, "trial", perks)}>
            今の時点で試す
          </a>
        </>
      )}
    </section>
  );
}

function PerksCard({ onChanged }: { onChanged: () => void }) {
  const { notify } = useShell();
  const [p, setP] = useState<Perks | null>(null);

  useEffect(() => {
    api.perks().then(setP).catch((e) => notify(e.message, "error"));
  }, [notify]);

  async function run(f: () => Promise<Perks>, msg?: string) {
    try {
      setP(await f());
      onChanged();
      if (msg) notify(msg);
    } catch (e) {
      notify((e as Error).message, "error");
    }
  }

  function toggle(id: string) {
    if (!p) return;
    const perk = p.perks.find((x) => x.id === id)!;
    const passive = p.perks.filter((x) => x.kind === "passive" && x.equipped).map((x) => x.id);
    let active = p.perks.find((x) => x.kind === "active" && x.equipped)?.id ?? null;
    let next = passive;
    if (perk.kind === "active") active = perk.equipped ? null : id;
    else if (perk.equipped) next = passive.filter((x) => x !== id);
    else if (passive.length >= 2) return notify("パッシブは2つまでです。先にどれかを外してください");
    else next = [...passive, id];
    run(() => api.setLoadout({ passive: next, active }));
  }

  if (!p) return null;
  return (
    <section className="card">
      <div className="card-head">
        <h2>パーマネントスキル</h2>
        <span className="num total-pt">{p.available}pt</span>
      </div>
      <p className="hint">
        攻略ポイントで習得し、出撃にはパッシブ2つとアクティブ1つまで持ち込めます。アクティブは戦闘中に MP を使って発動します。
      </p>
      {(["passive", "active"] as const).map((kind) => (
        <div key={kind}>
          <h3 className="section">{kind === "passive" ? "パッシブ（2つまで）" : "アクティブ（1つまで）"}</h3>
          <ul className="perk-list">
            {p.perks
              .filter((x) => x.kind === kind)
              .map((x) => (
                <li key={x.id} className={x.equipped ? "on" : ""}>
                  <div className="perk-body">
                    <span className="perk-name">{x.name}</span>
                    <span className="hint">
                      {x.description}
                      {x.mp > 0 && `（MP${x.mp}）`}
                    </span>
                  </div>
                  {x.learned ? (
                    <button className={`btn small ${x.equipped ? "primary" : "ghost"}`} onClick={() => toggle(x.id)}>
                      {x.equipped ? "装備中" : "装備する"}
                    </button>
                  ) : (
                    <button
                      className="btn small"
                      disabled={p.available < x.cost}
                      onClick={() => run(() => api.learnPerk(x.id), `${x.name}を習得しました`)}
                    >
                      {x.cost}pt で習得
                    </button>
                  )}
                </li>
              ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

export default function CharacterPage() {
  const { notify } = useShell();
  const [ch, setCh] = useState<Character | null>(null);

  const load = useCallback(() => {
    api.character().then(setCh).catch((e) => notify(e.message, "error"));
  }, [notify]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <>
      <div className="page-head">
        <h1>キャラ</h1>
      </div>
      {!ch ? (
        <p className="empty">読み込み中…</p>
      ) : (
        <>
          <WeekCard w={ch.last} kind="last" run={ch.last_run} perks={ch.equipped_perks} />
          <WeekCard w={ch.current} kind="trial" perks={ch.equipped_perks} />
          <PerksCard onChanged={load} />
          <section className="card">
            <div className="card-head">
              <h2>これまでの冒険</h2>
              <span className="hint num">獲得 {ch.total_points}pt</span>
            </div>
            {ch.history.length === 0 ? (
              <p className="hint">まだ出撃していません。</p>
            ) : (
              <ul className="run-list">
                {ch.history.map((r) => (
                  <li key={r.id} className={r.status}>
                    <span className="date num">{md(r.week_start)}の週</span>
                    <span>{r.job}</span>
                    <span className="run-status">{runLabel(r)}</span>
                    <span className="num">{r.points}pt</span>
                  </li>
                ))}
              </ul>
            )}
                      </section>
        </>
      )}
    </>
  );
}
