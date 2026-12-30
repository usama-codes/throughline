"use client";

import Form from "next/form";
import Link from "next/link";
import { useState, type ReactNode } from "react";
import { hrefTo } from "@/logic/place";
import { matches, titleOf, type Action } from "@/logic/trace";

const GROUPS = [
  { title: "On screen", has: (a: Action) => a.trigger !== "page" && a.trigger !== "server" },
  { title: "Opening a page", has: (a: Action) => a.trigger === "page" },
  { title: "On the server, with nothing on screen found that uses it", has: (a: Action) => a.trigger === "server" },
];

type Props = { repo: string; actions: Action[]; title?: ReactNode; children?: ReactNode };

export function ActionList({ repo, actions, title, children }: Props) {
  const [search, setSearch] = useState("");
  const found = actions.filter((action) => matches(action, search.trim()));

  return (
    <div className="actions">
      <h2>Ask anything about this repo</h2>
      <Form action={`/${encodeURIComponent(repo)}`} className="ask">
        <input
          type="search"
          name="ask"
          required
          maxLength={300}
          placeholder="What happens when a user signs up?"
          aria-label="Ask a question, or filter the list of actions"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <button>Ask</button>
      </Form>
      <p className="hint">Ask about something people do, or how any part works. This sends your question, a list of the files and what they
        define, and the code of the few files that fit, to Google’s Gemini. Typing also filters the list of actions.</p>
      {!search && children}
      {title}
      {!actions.length && <p className="invite">No clicks or pages that reach a network call or a database were found.</p>}
      {actions.length > 0 && !found.length && <p className="invite">Nothing matches all of those words. Choose Ask to search by meaning.</p>}
      {GROUPS.map(({ title, has }) => {
        const group = found.filter(has);
        if (!group.length) return null;
        return (
          <section key={title}>
            <h3>{title}</h3>
            <ul>
              {group.map((action) => (
                <li key={`${action.site.file}:${action.site.line}:${action.name}`}>
                  <ActionLink repo={repo} action={action} />
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

export function ActionLink({ repo, action, where }: { repo: string; action: Action; where?: boolean }) {
  const title = titleOf(action);
  return (
    <Link href={hrefTo(repo, { trace: action.site })} prefetch={false}>
      {title}
      <span>
        {[action.label !== title && action.label && `“${action.label}”`, action.component].filter(Boolean).join(" in ")}
        {(action.label || action.component) && ". "}
        {action.reaches.slice(0, 4).join(", ")}
      </span>
      {where && (
        <span className="where">
          {action.site.file}:{action.site.line}
        </span>
      )}
    </Link>
  );
}
