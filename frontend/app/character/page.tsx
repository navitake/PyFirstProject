"use client";

import { useEffect, useState } from "react";
import { useShell } from "@/components/AppShell";
import { api, type Character, type Run, type WeekCharacter } from "@/lib/api";
import { CATEGORIES, STATS } from "@/lib/categories";

function md(iso: string) {
  const [, m, d] = iso.split("-");
  return `${+m}/${+d}`;
}

/** プロトタイプのダンジョンを、その週のステータスで開く URL */
function dungeonUrl(w: WeekCharacter, kind: "last" | "trial") {
  const p = new URLSearchParams({
    from: "app",
    kind,
    week: w.week_start,
    s: STATS.map((k) => w.stats[k]).join(","),
    c: STATS.map((k) => w.counts[k]).join(","),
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

function WeekCard({ w, kind, run }: { w: WeekCharacter; kind: "last" | "trial"; run?: Run | null }) {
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
          <a className="btn primary block" href={dungeonUrl(w, "last")}>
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
          <a className="btn ghost block" href={dungeonUrl(w, "trial")}>
            今の時点で試す
          </a>
        </>
      )}
    </section>
  );
}

export default function CharacterPage() {
  const { notify } = useShell();
  const [ch, setCh] = useState<Character | null>(null);

  useEffect(() => {
    api.character().then(setCh).catch((e) => notify(e.message, "error"));
  }, [notify]);

  return (
    <>
      <div className="page-head">
        <h1>キャラ</h1>
      </div>
      {!ch ? (
        <p className="empty">読み込み中…</p>
      ) : (
        <>
          <WeekCard w={ch.last} kind="last" run={ch.last_run} />
          <WeekCard w={ch.current} kind="trial" />
          <section className="card">
            <div className="card-head">
              <h2>これまでの冒険</h2>
              <span className="num total-pt">{ch.total_points}pt</span>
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
            <p className="hint">攻略ポイントは、今後パーマネントスキルの習得に使う予定です。</p>
          </section>
        </>
      )}
    </>
  );
}
