import Link from "next/link";
import type { CSSProperties } from "react";
import { getTrace } from "@/logic/api";
import { hrefTo } from "@/logic/place";
import { isSame, type Site } from "@/logic/ripple";
import { whenText, type Step } from "@/logic/trace";
import { Marks } from "./marks";

type Props = { repo: string; trace: Site; file?: string; line?: number };

export async function TracePanel({ repo, trace, file, line }: Props) {
  const answer = await getTrace(repo, trace.file, trace.line);
  if (!answer.ok) return <p className="notice">{answer.message}</p>;

  const { steps, left_out: leftOut, complete } = answer.data;
  const [start, ...rest] = steps;
  if (!start) return <p className="invite">There is no function on this line to follow.</p>;
  const chosen = file && line ? { file, line } : null;

  return (
    <>
      <Marks sites={steps.map((s) => s.site)} start={start.site} file={file} />
      <Link href={hrefTo(repo, { ...start.site, trace })} prefetch={false} className="start">
        <span>When {start.title}</span>
        <code>{start.code}</code>
      </Link>
      {file && (
        <Link href={hrefTo(repo, { trace })} prefetch={false} className="switch">
          Show as a diagram
        </Link>
      )}
      <p className="summary">
        {rest.length ? "This happens, in order:" : "Nothing here reaches the network or a database."}
      </p>
      <ol className="steps thread trace">
        {rest.map((step, i) => (
          <TraceStep key={i} repo={repo} trace={trace} step={step} current={isSame(step.site, chosen)} />
        ))}
      </ol>
      {!complete && <p>There are more steps; these are the first {steps.length}.</p>}
      <details className="limits">
        <summary>What this leaves out</summary>
        {leftOut > 0 && (
          <p>
            {leftOut} other call{leftOut === 1 ? "" : "s"} in this function never reach{leftOut === 1 ? "es" : ""} the
            network or a database.
          </p>
        )}
        <p>
          Checks that stop early, such as “not signed in”, are not shown, so every step assumes they passed. Only fetch,
          Convex and Mongoose are followed.
        </p>
      </details>
    </>
  );
}

function TraceStep({ repo, trace, step, current }: { repo: string; trace: Site; step: Step; current: boolean }) {
  const { kind, depth, confidence, title, when, code, site, reason } = step;
  return (
    <li className={`knot ${kind} ${confidence}`} style={{ "--depth": Math.min(depth - 1, 6) } as CSSProperties}>
      <Link
        href={hrefTo(repo, { ...site, trace })}
        prefetch={false}
        title={reason || undefined}
        aria-current={current ? "location" : undefined}
      >
        {when.length > 0 && <span className="when">{whenText(when)}</span>}
        <span className="reason">
          {title}
          {confidence === "likely" && <em> likely</em>}
        </span>
        <code>{code}</code>
        <span className="where">
          {site.file}:{site.line}
        </span>
      </Link>
    </li>
  );
}
