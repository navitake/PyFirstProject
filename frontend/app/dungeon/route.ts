import { readFile } from "node:fs/promises";
import path from "node:path";

// リポジトリの prototype/weekend-dungeon.html をそのまま返す。
// 「キャラ」画面の出撃ボタンは /dungeon#... を開き、プロトタイプが # のステータスで職業選択から始める。
// 同じ場所から配るので、プロトタイプを書き換えるとすぐ反映される（GitHub Pages の公開を待たない）
export const dynamic = "force-dynamic";

export async function GET() {
  const file = path.join(process.cwd(), "..", "prototype", "weekend-dungeon.html");
  try {
    const html = await readFile(file, "utf8");
    return new Response(html, { headers: { "Content-Type": "text/html; charset=utf-8" } });
  } catch {
    return new Response("prototype/weekend-dungeon.html が見つかりません", { status: 404 });
  }
}
