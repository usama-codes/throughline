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
        <h1>If I change this line, what else is affected?</h1>
        <p className="lead">Open a file, click a line, and follow the thread from there to everything it reaches.</p>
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
