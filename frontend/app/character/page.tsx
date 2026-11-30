"use client";

import { useEffect, useState } from "react";
import { useShell } from "@/components/AppShell";
import { api, type Character, type WeekCharacter } from "@/lib/api";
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

function WeekCard({ w, kind }: { w: WeekCharacter; kind: "last" | "trial" }) {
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

      {kind === "last" ? (
        <>
          <a className="btn primary block" href={dungeonUrl(w, "last")}>
            このステータスでダンジョンへ
          </a>
          <p className="hint">職業とタスクコマンドの装備は、ダンジョン側の画面で選びます。</p>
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
          <WeekCard w={ch.last} kind="last" />
          <WeekCard w={ch.current} kind="trial" />
          <p className="hint">ダンジョンの結果はまだアプリに記録されません。同じ週のキャラで何度でも挑めます。</p>
        </>
      )}
    </>
  );
}
