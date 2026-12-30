import type { Site } from "./ripple";

/** What the page shows, kept in the address so every view can be shared as a link. */
export type Place = {
  file?: string;
  line?: number;
  change?: Site;
  trace?: Site;
  about?: About;
  ask?: string;
  /** What is picked on the map: the file of a page, or the name of a table. */
  page?: string;
  table?: string;
};

/** What a question is about: one line and the function it is in, or a whole file. */
export type About = { file: string; line?: number };

/** A question worth trying first: about what people do in the app, or about a place in its code. */
export type Example = { question: string; file?: string; line?: number };

export function hrefToExample(repo: string, { question, file, line }: Example): string {
  return hrefTo(repo, { ask: question, ...(file && { file, line, about: { file, line } }) });
}

export type Query = Record<string, string | string[] | undefined>;

export function hrefTo(repo: string, { file, line, change, trace, about, ask, page, table }: Place): string {
  const query = new URLSearchParams();
  if (file) query.set("file", file);
  if (line) query.set("line", String(line));
  if (change) query.set("change", `${change.file}:${change.line}`);
  if (trace) query.set("trace", `${trace.file}:${trace.line}`);
  if (about) query.set("about", about.line ? `${about.file}:${about.line}` : about.file);
  if (ask) query.set("ask", ask);
  if (page) query.set("page", page);
  if (table) query.set("table", table);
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
  const page = one("page");
  const table = one("table");
  if (page) place.page = page;
  if (table) place.table = table;
  if (line) place.line = line;
  const about = one("about");
  if (about) {
    const [, from, at] = about.match(/^(.+):(\d+)$/) ?? [];
    const line = toLine(at);
    place.about = line ? { file: from, line } : { file: about };
  }
  for (const name of ["change", "trace"] as const) {
    const [, from, at] = one(name)?.match(/^(.+):(\d+)$/) ?? [];
    if (from && toLine(at)) place[name] = { file: from, line: Number(at) };
  }
  return place;
}

function toLine(text: string | undefined): number | undefined {
  return text && /^[1-9]\d*$/.test(text) ? Number(text) : undefined;
}
