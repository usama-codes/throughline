import type { Action } from "./trace";

export type RepoMap = {
  pages: { file: string; name: string }[];
  tables: { name: string }[];
  links: { page: string; table: string; changes: boolean }[];
  /** Tables that every page uses. A line from each page would say nothing, so they are named instead of drawn. */
  everywhere: string[];
};

const FEW = 3; // with this few pages, "every page uses it" is still worth drawing

/** Which pages use which database tables, from what the actions on each page do. */
export function drawMap(actions: Action[]): RepoMap {
  const changes = new Map<string, Map<string, boolean>>(); // table -> page -> does it change the table
  for (const { pages, tables } of actions) {
    for (const table of tables) {
      const users = changes.get(table.name) ?? new Map<string, boolean>();
      for (const page of pages) users.set(page, users.get(page) || table.changes);
      if (users.size) changes.set(table.name, users);
    }
  }
  const pages = [...new Set([...changes.values()].flatMap((users) => [...users.keys()]))].sort(byLayoutThenPath);
  const everywhere = [...changes.keys()].filter((name) => pages.length > FEW && changes.get(name)!.size === pages.length);
  for (const name of everywhere) changes.delete(name);

  // Next to the middle of the pages that use it, so fewer lines cross.
  const middle = (name: string) => {
    const at = [...changes.get(name)!.keys()].map((page) => pages.indexOf(page));
    return at.reduce((a, b) => a + b, 0) / at.length;
  };
  const tables = [...changes.keys()].sort((a, b) => middle(a) - middle(b));
  const severalApps = new Set(pages.map(appOf)).size > 1;
  return {
    pages: pages.map((file) => ({ file, name: pageName(file) + (severalApps && appOf(file) ? ` (${appOf(file)})` : "") })),
    tables: tables.map((name) => ({ name })),
    links: tables.flatMap((table) => [...changes.get(table)!].map(([page, does]) => ({ page, table, changes: does }))),
    everywhere,
  };
}

/** The address of a page file in the app: app/(shop)/items/[id]/page.tsx is /items/[id]. */
export function pageName(file: string): string {
  const folders = file.replace(/^(.*\/)?app\//, "").split("/");
  const isLayout = /^layout\./.test(folders.pop() ?? "");
  const address = `/${folders.filter((folder) => !/^\(.*\)$/.test(folder)).join("/")}`;
  return isLayout ? `any page under ${address}` : address;
}

/** The folder an app lives in, for repos that hold more than one. */
const appOf = (file: string) => file.match(/^(.*?)\/?(?:src\/)?app\//)?.[1] ?? "";

const isLayout = (file: string) => /\/layout\.\w+$/.test(file);
const byLayoutThenPath = (a: string, b: string) => Number(isLayout(a)) - Number(isLayout(b)) || a.localeCompare(b);
