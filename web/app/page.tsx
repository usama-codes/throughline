import Link from "next/link";
import { connection } from "next/server";
import { getRepos } from "@/logic/api";

// A real result for raqam-ai, shortened, so the first screen shows what an answer looks like.
const EXAMPLE = [
  { where: "convex/goals.ts:148", what: "You change how a contribution is saved" },
  { where: "hooks/useGoals.ts:52", what: "useGoals calls it" },
  { where: "goals/page.tsx:191", what: "The goals page runs it on submit" },
  { where: "goals/page.tsx:443", what: "The button people press" },
];

export default async function Home() {
  await connection();
  const repos = await getRepos();
  return (
    <main className="home">
      <header>
        <p className="wordmark">Throughline</p>
        <h1>Understand a codebase by asking it questions</h1>
        <p className="lead">Every answer is a short thread of steps, and every step opens the real line of code.</p>
        <dl className="features">
          <dt>What happens when a user creates a goal?</dt>
          <dd>Trace follows the click through the code to the database.</dd>
          <dt>If I change this line, what else is affected?</dt>
          <dd>Ripple lists each place, and how the change gets there.</dd>
          <dt>Why does it do this?</dt>
          <dd>Ask about any line or file. Each part of the answer shows its line.</dd>
        </dl>
        <h2>Choose a repo</h2>
        {!repos.ok ? (
          <p className="notice">{repos.message}</p>
        ) : repos.data.length === 0 ? (
          <p className="notice">
            No repos yet. Add one with: <code>uv run throughline add path/to/repo</code>
          </p>
        ) : (
          <ul className="repos">
            {repos.data.map((repo) => (
              <li key={repo.id}>
                <Link href={`/${encodeURIComponent(repo.id)}`}>
                  <strong>{repo.id}</strong>
                  <span>{repo.files} files</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </header>
      <figure className="example">
        <figcaption>One answer, from a budgeting app</figcaption>
        <ol className="steps thread">
          {EXAMPLE.map((step) => (
            <li key={step.where} className="knot">
              <span className="reason">{step.what}</span>
              <span className="where">{step.where}</span>
            </li>
          ))}
        </ol>
      </figure>
    </main>
  );
}
