import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Code } from "@/components/code";
import { FileList } from "@/components/file-list";
import { RippleLoading, RipplePanel } from "@/components/ripple-panel";
import { getFile, getFiles } from "@/logic/api";
import { readPlace, type Query } from "@/logic/place";

type Props = { params: Promise<{ repo: string }>; searchParams: Promise<Query> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return { title: decodeURIComponent((await params).repo) };
}

export default async function RepoPage({ params, searchParams }: Props) {
  const repo = decodeURIComponent((await params).repo);
  const { file, line, change } = readPlace(await searchParams);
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
        <h1>{repo}</h1>
      </header>
      <FileList repo={repo} files={files.data} open={file} change={change} />
      <main className="reader">
        {!file || !open ? (
          <p className="invite">Open a file to start.</p>
        ) : open.ok ? (
          <Code repo={repo} file={file} text={open.data.text} line={line} />
        ) : (
          <p className="notice">{open.message}</p>
        )}
      </main>
      <aside className="panel" aria-label="What a change could affect">
        {change ? (
          <Suspense key={`${change.file}:${change.line}`} fallback={<RippleLoading change={change} />}>
            <RipplePanel repo={repo} change={change} file={file} line={line} />
          </Suspense>
        ) : (
          <p className="invite">
            {file ? "Click a line to see what a change there could affect." : "Then click a line to follow it."}
          </p>
        )}
      </aside>
    </div>
  );
}
