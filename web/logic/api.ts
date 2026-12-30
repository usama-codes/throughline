import "server-only";
import { cache } from "react";
import type { Ripple, Site } from "./ripple";
import type { About, Example } from "./place";
import type { Action, Trace } from "./trace";

export type Repo = { id: string; name: string; files: number };
export type Answer<T> = { ok: true; data: T } | { ok: false; message: string };

const API = process.env.THROUGHLINE_API ?? "http://127.0.0.1:8000";
const SECRET = process.env.THROUGHLINE_SECRET ?? ""; // proves to a public API that the question comes from this site

export const getExamples = (repo: string) => ask<Example[]>(`/repos/${encodeURIComponent(repo)}/examples`);
export const getRepos = () => ask<Repo[]>("/repos");
export const getFiles = (repo: string) => ask<string[]>(`/repos/${encodeURIComponent(repo)}/files`);
export const getFile = (repo: string, path: string) =>
  ask<{ path: string; text: string }>(`/repos/${encodeURIComponent(repo)}/file?${new URLSearchParams({ path })}`);
export const getRipple = (repo: string, file: string, line: number) =>
  ask<Ripple>(`/repos/${encodeURIComponent(repo)}/ripple?${new URLSearchParams({ file, line: String(line) })}`);

export const getActions = (repo: string) => ask<{ actions: Action[] }>(`/repos/${encodeURIComponent(repo)}/actions`);
/** Cached for one page view: the list of steps and the diagram both need it. */
export const getTrace = cache((repo: string, file: string, line: number) =>
  ask<Trace>(`/repos/${encodeURIComponent(repo)}/trace?${new URLSearchParams({ file, line: String(line) })}`),
);

/**
 * Either actions the question is about, or an answer from the code.
 * Cached for one page view: the list and the steps both need it, and asking twice costs twice.
 */
export const askQuestion = cache((repo: string, question: string) =>
  ask<{ actions: Action[]; answer: CodeAnswer | null }>(`/repos/${encodeURIComponent(repo)}/ask?${new URLSearchParams({ question })}`),
);

export type CodeAnswer = {
  statements: { text: string; site: Site; code: string }[];
  dropped: number;
  missing: string;
  read: { file: string; start: number; end: number; why: string }[];
};

export const getAnswer = (repo: string, { file, line }: About, question: string) =>
  ask<CodeAnswer>(
    `/repos/${encodeURIComponent(repo)}/answer?${new URLSearchParams({ file, question, ...(line && { line: String(line) }) })}`,
  );

/** Only the Next.js server calls this, so the Python API never has to be public. */
async function ask<T>(path: string): Promise<Answer<T>> {
  let response: Response;
  try {
    response = await fetch(API + path, { cache: "no-store", headers: { "x-throughline-secret": SECRET } });
  } catch {
    return { ok: false, message: "The analysis service is not running. Start it with: uv run throughline serve" };
  }
  const body = await response.json().catch(() => null);
  if (response.ok) return { ok: true, data: body as T };
  const detail = body?.detail;
  return { ok: false, message: typeof detail === "string" ? detail : "The analysis service could not answer that." };
}
