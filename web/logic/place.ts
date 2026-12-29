import type { Site } from "./ripple";

/** What the page shows, kept in the address so every view can be shared as a link. */
export type Place = { file?: string; line?: number; change?: Site };

export type Query = Record<string, string | string[] | undefined>;

export function hrefTo(repo: string, { file, line, change }: Place): string {
  const query = new URLSearchParams();
  if (file) query.set("file", file);
  if (line) query.set("line", String(line));
  if (change) query.set("change", `${change.file}:${change.line}`);
  return `/${encodeURIComponent(repo)}?${query}`;
}

export function readPlace(query: Query): Place {
  const one = (name: string) => [query[name]].flat()[0];
  const place: Place = {};
  const file = one("file");
  const line = toLine(one("line"));
  const [, changedFile, changedLine] = one("change")?.match(/^(.+):(\d+)$/) ?? [];
  if (file) place.file = file;
  if (line) place.line = line;
  if (changedFile && toLine(changedLine)) place.change = { file: changedFile, line: Number(changedLine) };
  return place;
}

function toLine(text: string | undefined): number | undefined {
  return text && /^[1-9]\d*$/.test(text) ? Number(text) : undefined;
}
