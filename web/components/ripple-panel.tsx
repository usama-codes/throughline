import Link from "next/link";
import { getRipple } from "@/logic/api";
import { hrefTo } from "@/logic/place";
import { chainTo, groupBySteps, isSame, type Effect, type Site } from "@/logic/ripple";

type Props = { repo: string; change: Site; file?: string; line?: number };

export async function RipplePanel({ repo, change, file, line }: Props) {
  const answer = await getRipple(repo, change.file, change.line);
  if (!answer.ok) return <p className="notice">{answer.message}</p>;

  const { targets, effects, complete } = answer.data;
  const { steps, tests } = groupBySteps(effects);
  const chosen = file && line ? { file, line } : null;
  const chain = chosen ? chainTo(effects, chosen) : [];
  const files = new Set(effects.filter((e) => !e.test).map((e) => e.site.file)).size;
  const item = (effect: Effect) => (
    <Step key={`${effect.site.file}:${effect.site.line}`} repo={repo} change={change} effect={effect} chosen={chosen} />
  );

  return (
    <>
      <Marks effects={effects} change={change} file={file} />
      <Start repo={repo} change={change} code={targets.join(", ")} />
      {!targets.length ? (
        <p className="invite">There is no code on this line to follow. Try one with a variable or a function.</p>
      ) : !effects.length ? (
        <p className="invite">Nothing found that depends on this line.</p>
      ) : (
        <p className="summary">
          Could affect {count(effects.length - tests.length, "line")} in {count(files, "file")}
          {tests.length > 0 && `, and ${count(tests.length, "line")} in tests`}.
          {!complete && " There are more; these are the nearest."}
        </p>
      )}
      {chain.length > 1 && (
        <section className="route">
          <h2>How it gets to {short(chain[chain.length - 1].site)}</h2>
          <ol className="steps thread">{chain.map(item)}</ol>
        </section>
      )}
      {steps.map(({ distance, effects }) => (
        <section key={distance}>
          <h2>{distance === 1 ? "Directly" : `${distance} steps away`}</h2>
          <ol className="steps">{effects.map(item)}</ol>
        </section>
      ))}
      {tests.length > 0 && (
        <section className="tests">
          <h2>Tests to run again</h2>
          <ol className="steps">{tests.map(item)}</ol>
        </section>
      )}
      {targets.length > 0 && (
        <details className="limits">
          <summary>What this can miss</summary>
          <p>
            Values passed into a function or callback are not followed inside it. Saving to the database is not linked to
            the code that later reads it.
          </p>
          <p>
            “Likely” means there is some doubt about a connection. The others are certain connections, which does not
            mean your change will break them.
          </p>
        </details>
      )}
    </>
  );
}

export function RippleLoading({ change }: { change: Site }) {
  return (
    <p className="following" role="status">
      Following {short(change)}. This takes a few seconds.
    </p>
  );
}

function Start({ repo, change, code }: { repo: string; change: Site; code: string }) {
  return (
    <Link href={hrefTo(repo, { ...change, change })} prefetch={false} className="start">
      <span>If you change {short(change)}</span>
      {code && <code>{code}</code>}
    </Link>
  );
}

function Step({ repo, change, effect, chosen }: { repo: string; change: Site; effect: Effect; chosen: Site | null }) {
  const { site, confidence, reason, code } = effect;
  return (
    <li className={`knot ${confidence}`}>
      <Link
        href={hrefTo(repo, { ...site, change })}
        prefetch={false}
        aria-current={isSame(site, chosen) ? "location" : undefined}
      >
        <span className="reason">
          {reason}
          {confidence === "likely" && <em> likely</em>}
        </span>
        <code>{code}</code>
        <span className="where" title={`${site.file}:${site.line}`}>
          {site.file}:{site.line}
        </span>
      </Link>
    </li>
  );
}

/** Marks the affected lines in the open file. A style tag, so the code does not wait for the analysis. */
function Marks({ effects, change, file }: { effects: Effect[]; change: Site; file?: string }) {
  const lines = effects.filter((e) => e.site.file === file).map((e) => `#L${e.site.line}`);
  const rules = [
    lines.length ? `${lines.join()}{--mark:var(--thread)}` : "",
    change.file === file ? `#L${change.line}{--mark:var(--thread);--fill:var(--tint)}` : "",
  ];
  return <style>{rules.join("")}</style>;
}

const short = ({ file, line }: Site) => `${file.split("/").pop()}:${line}`;
const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
