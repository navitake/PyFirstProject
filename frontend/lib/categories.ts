// タスクのカテゴリと、対応するステータス（SPEC「タスクカテゴリ一覧」）
export type Stat = "STR" | "INT" | "VIT" | "DEX" | "MND";

export const CATEGORIES: { stat: Stat; label: string; examples: string }[] = [
  { stat: "STR", label: "運動・スポーツ", examples: "ジム、ランニング、ヨガ" },
  { stat: "INT", label: "学習・勉強", examples: "読書、資格勉強、語学" },
  { stat: "VIT", label: "健康・食事", examples: "料理、栄養管理、睡眠" },
  { stat: "DEX", label: "仕事・作業", examples: "業務、報告書、会議" },
  { stat: "MND", label: "趣味・創作", examples: "絵、音楽、ゲーム制作" },
];

export const STATS: Stat[] = CATEGORIES.map((c) => c.stat);

export const LABEL = Object.fromEntries(CATEGORIES.map((c) => [c.stat, c.label])) as Record<Stat, string>;

// 0=月曜 … 6=日曜（サーバと同じ）
export const WEEKDAYS = ["月", "火", "水", "木", "金", "土", "日"];
