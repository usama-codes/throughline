import type { Site } from "./ripple";

/** What the page shows, kept in the address so every view can be shared as a link. */
export type Place = { file?: string; line?: number; change?: Site; trace?: Site; ask?: string };

export type Query = Record<string, string | string[] | undefined>;

export function hrefTo(repo: string, { file, line, change, trace, ask }: Place): string {
  const query = new URLSearchParams();
  if (file) query.set("file", file);
  if (line) query.set("line", String(line));
  if (change) query.set("change", `${change.file}:${change.line}`);
  if (trace) query.set("trace", `${trace.file}:${trace.line}`);
  if (ask) query.set("ask", ask);
  return `/${encodeURIComponent(repo)}?${query}`;
}

export function readPlace(query: Query): Place {
  const one = (name: string) => [query[name]].flat()[0];
  const place: Place = {};
  const file = one("file");
  const line = toLine(one("line"));
  const ask = one("ask")?.trim();
  if (file) place.file = file;
  if (ask) place.ask = ask;
  if (line) place.line = line;
  for (const name of ["change", "trace"] as const) {
    const [, from, at] = one(name)?.match(/^(.+):(\d+)$/) ?? [];
    if (from && toLine(at)) place[name] = { file: from, line: Number(at) };
  }
  return place;
}

function toLine(text: string | undefined): number | undefined {
  return text && /^[1-9]\d*$/.test(text) ? Number(text) : undefined;
}
