import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Code } from "@/components/code";
import { Examples } from "@/components/examples";
import { FileList } from "@/components/file-list";
import { AnswerPanel, AskAbout, RepoAnswerPanel } from "@/components/answer-panel";
import { AskedTrace, Picked } from "@/components/asked";
import { ActionList } from "@/components/action-list";
import { RepoMap } from "@/components/repo-map";
import { RequestDiagram } from "@/components/request-diagram";
import { RippleLoading, RipplePanel } from "@/components/ripple-panel";
import { TracePanel } from "@/components/trace-panel";
import { getActions, getFile, getFiles } from "@/logic/api";
import { drawMap, pageName } from "@/logic/map";
import { hrefTo, readPlace, type Query } from "@/logic/place";

type Props = { params: Promise<{ repo: string }>; searchParams: Promise<Query> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return { title: decodeURIComponent((await params).repo) };
}

export default async function RepoPage({ params, searchParams }: Props) {
  const repo = decodeURIComponent((await params).repo);
  const { file, line, change, trace, about, ask, page, table } = readPlace(await searchParams);
  const [files, open] = await Promise.all([getFiles(repo), file ? getFile(repo, file) : null]);

  if (!files.ok) {
    return (
      <main className="stop">
        <p className="notice">{files.message}</p>
        <Link href="/">Choose another repo</Link>
      </main>
    );
  }
  return (
    <div className="workspace">
      <header className="bar">
        <Link href="/" className="wordmark">
          Throughline
        </Link>
        <h1>
          <Link href={hrefTo(repo, {})}>{repo}</Link>
        </h1>
      </header>
      <FileList repo={repo} files={files.data} open={file} change={change} trace={trace} />
      <main className="reader">
        {trace && !file ? (
          <Suspense
            key={`${trace.file}:${trace.line}`}
            fallback={<p className="following">Following what runs. This takes a few seconds.</p>}
          >
            <div className="actions">
              <RequestDiagram repo={repo} trace={trace} />
              <p className="back">
                <Link href={hrefTo(repo, {})}>Back to the whole repo</Link>
              </p>
            </div>
          </Suspense>
        ) : !file || !open ? (
          <Suspense fallback={<p className="following">Finding what people can do in this app. The first time takes a few seconds.</p>}>
            <Actions repo={repo} ask={ask} page={page} table={table} />
          </Suspense>
        ) : open.ok ? (
          <Code repo={repo} file={file} text={open.data.text} line={line} />
        ) : (
          <p className="notice">{open.message}</p>
        )}
      </main>
      <aside className="panel" aria-label="About this code">
        {file && open?.ok && <AskAbout repo={repo} about={about ?? { file, line }} ask={about && ask} />}
        {about && ask ? (
          <Suspense
            key={`${about.file}:${about.line}:${ask}`}
            fallback={<p className="following" role="status">Finding the connected code, then asking. This can take half a minute.</p>}
          >
            <AnswerPanel repo={repo} about={about} ask={ask} file={file} line={line} />
          </Suspense>
        ) : trace ? (
          <Suspense
            key={`${trace.file}:${trace.line}`}
            fallback={<p className="following" role="status">Following what runs. This takes a few seconds.</p>}
          >
            <TracePanel repo={repo} trace={trace} file={file} line={line} />
          </Suspense>
        ) : change ? (
          <Suspense key={`${change.file}:${change.line}`} fallback={<RippleLoading change={change} />}>
            <RipplePanel repo={repo} change={change} file={file} line={line} />
          </Suspense>
        ) : ask && file ? (
          <Suspense key={ask} fallback={<p className="following" role="status">Opening the answer again.</p>}>
            <RepoAnswerPanel repo={repo} ask={ask} file={file} line={line} />
          </Suspense>
        ) : ask ? (
          <Suspense key={ask} fallback={<p className="following">Asking. This can take half a minute.</p>}>
            <AskedTrace repo={repo} ask={ask} />
          </Suspense>
        ) : (
          <p className="invite">
            {file ? "Click a line to see what a change there could affect, or ask about the whole file." : "Ask a question, or pick an action to see what runs, step by step. Or open a file and click a line to see what a change could affect."}
          </p>
        )}
      </aside>
    </div>
  );
}

type ActionsProps = { repo: string; ask?: string; page?: string; table?: string };

async function Actions({ repo, ask, page, table }: ActionsProps) {
  const answer = await getActions(repo);
  if (!answer.ok) return <p className="notice">{answer.message}</p>;
  const { actions } = answer.data;
  const map = drawMap(actions);
  const picked = page || table;
  const shown = actions.filter(
    (action) => (!page || action.pages.includes(page)) && (!table || action.tables.some(({ name }) => name === table)),
  );
  const title = picked && (
    <p className="chosen" role="status">
      {page ? `What happens on ${pageName(page)}` : `What uses the table ${table}`}{" "}
      <Link href={hrefTo(repo, {})} scroll={false}>
        Show everything
      </Link>
    </p>
  );
  return (
    <ActionList key={ask} repo={repo} actions={shown} title={title}>
      {!ask && <Examples repo={repo} />}
      {ask && (
        <Suspense fallback={<p className="following" role="status">Finding the answer to “{ask}”. This can take half a minute.</p>}>
          <Picked repo={repo} ask={ask} />
        </Suspense>
      )}
      {!ask && map.links.length > 0 && <RepoMap repo={repo} map={map} chosen={{ page, table }} />}
      {!ask && !map.links.length && (
        <p className="invite">
          There is no map of this repo, because no page was found that leads to a database. Only Convex and Mongoose are
          followed.
        </p>
      )}
    </ActionList>
  );
}
