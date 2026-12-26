// サーバ（FastAPI）の /api/* を呼ぶ。next.config.ts の rewrites で中継される
import type { Stat } from "./categories";

export type Task = {
  id: number;
  title: string;
  category: Stat;
  due_date: string | null;
  parent_id: number | null;
  recurring_id: number | null;
  created_at: string;
  completed_at: string | null;
  overdue: boolean;
};

export type Stats = {
  today: string;
  week_start: string;
  stats: Record<Stat, number>;
  remaining_today: Record<Stat, number>;
};

export type CompleteResult = {
  task: Task;
  gain: { stat: Stat; amount: number; capped: boolean } | null;
  stats: Stats;
};

export type Recurring = {
  id: number;
  title: string;
  category: Stat;
  weekdays: number[];
  active: boolean;
};

export type WeekCharacter = {
  week_start: string;
  week_end: string;
  stats: Record<Stat, number>;
  counts: Record<Stat, number>;
  total: number;
  jobs: { tier: number; name: string; description: string }[];
  commands: { stat: Stat; name: string; enhance_pct: number }[];
};

export type Run = {
  id: number;
  week_start: string;
  job: string;
  status: "started" | "cleared" | "failed";
  floor: number;
  kills: number;
  points: number;
  started_at: string;
  finished_at: string | null;
};

export type Character = {
  current: WeekCharacter;
  last: WeekCharacter;
  last_run: Run | null;
  total_points: number;
  history: Run[];
  equipped_perks: string[];
};

export type Perk = {
  id: string;
  name: string;
  kind: "passive" | "active";
  cost: number;
  mp: number;
  description: string;
  learned: boolean;
  equipped: boolean;
};

export type Perks = { earned: number; spent: number; available: number; perks: Perk[] };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: init?.body ? { "Content-Type": "application/json" } : undefined,
    });
  } catch {
    throw new Error("サーバにつながりません。サーバが起動しているか確認してください");
  }
  if (!res.ok) {
    let detail = `エラーが起きました（${res.status}）`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {}
    throw new Error(detail);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });

export const api = {
  today: () => request<{ stats: Stats; tasks: Task[] }>("/today"),
  openTasks: () => request<Task[]>("/tasks"),
  createTask: (body: { title: string; category: Stat; due_date: string | null }) =>
    request<Task>("/tasks", json("POST", body)),
  updateTask: (id: number, body: { title?: string; category?: Stat; due_date?: string | null }) =>
    request<Task>(`/tasks/${id}`, json("PATCH", body)),
  deleteTask: (id: number) => request<void>(`/tasks/${id}`, { method: "DELETE" }),
  complete: (id: number) => request<CompleteResult>(`/tasks/${id}/complete`, { method: "POST" }),
  uncomplete: (id: number) => request<CompleteResult>(`/tasks/${id}/uncomplete`, { method: "POST" }),
  stats: () => request<Stats>("/stats"),
  character: () => request<Character>("/character"),
  perks: () => request<Perks>("/perks"),
  learnPerk: (id: string) => request<Perks>(`/perks/${id}/learn`, { method: "POST" }),
  setLoadout: (body: { passive: string[]; active: string | null }) =>
    request<Perks>("/perks/loadout", json("PUT", body)),
  recurring: () => request<Recurring[]>("/recurring"),
  createRecurring: (body: { title: string; category: Stat; weekdays: number[] }) =>
    request<Recurring>("/recurring", json("POST", body)),
  updateRecurring: (id: number, body: { title?: string; category?: Stat; weekdays?: number[]; active?: boolean }) =>
    request<Recurring>(`/recurring/${id}`, json("PATCH", body)),
  deleteRecurring: (id: number) => request<void>(`/recurring/${id}`, { method: "DELETE" }),
};
