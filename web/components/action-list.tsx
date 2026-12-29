"use client";

import Link from "next/link";
import { useState } from "react";
import { hrefTo } from "@/logic/place";
import { matches, titleOf, type Action } from "@/logic/trace";

const GROUPS = [
  { title: "On screen", has: (a: Action) => a.trigger !== "page" && a.trigger !== "server" },
  { title: "Opening a page", has: (a: Action) => a.trigger === "page" },
  { title: "On the server, with nothing on screen found that uses it", has: (a: Action) => a.trigger === "server" },
];

export function ActionList({ repo, actions }: { repo: string; actions: Action[] }) {
  const [search, setSearch] = useState("");
  const found = actions.filter((action) => matches(action, search.trim()));

  return (
    <div className="actions">
      <h2>What happens when someone…</h2>
      <input
        type="search"
        placeholder="Try “create goal”"
        aria-label="Find an action"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />
      {!actions.length && <p className="invite">No clicks or pages that reach a network call or a database were found.</p>}
      {actions.length > 0 && !found.length && <p className="invite">Nothing matches all of those words. Try fewer.</p>}
      {GROUPS.map(({ title, has }) => {
        const group = found.filter(has);
        if (!group.length) return null;
        return (
          <section key={title}>
            <h3>{title}</h3>
            <ul>
              {group.map((action) => (
                <li key={`${action.site.file}:${action.site.line}:${action.name}`}>
                  <Link href={hrefTo(repo, { ...action.site, trace: action.site })} prefetch={false}>
                    {titleOf(action)}
                    <span>
                      {[action.label !== titleOf(action) && action.label && `“${action.label}”`, action.component].filter(Boolean).join(" in ")}
                      {(action.label || action.component) && ". "}
                      {action.reaches.slice(0, 4).join(", ")}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
