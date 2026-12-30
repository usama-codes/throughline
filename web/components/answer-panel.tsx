import Form from "next/form";
import Link from "next/link";
import { getAnswer } from "@/logic/api";
import { hrefTo, type About } from "@/logic/place";
import { isSame, type Site } from "@/logic/ripple";
import { Marks } from "./marks";

/** A question box for the code on screen. The answer opens in the same panel. */
export function AskAbout({ repo, about, ask }: { repo: string; about: About; ask?: string }) {
  return (
    <Form action={`/${encodeURIComponent(repo)}`} className="ask about" scroll={false}>
      <label htmlFor="ask-about">Ask about {short(about)}</label>
      <input type="hidden" name="file" value={about.file} />
      {about.line && <input type="hidden" name="line" value={about.line} />}
      <input type="hidden" name="about" value={about.line ? `${about.file}:${about.line}` : about.file} />
      <input
        id="ask-about"
        name="ask"
        required
        maxLength={300}
        placeholder={about.line ? "Why does it do this?" : "What is this file for?"}
        defaultValue={ask}
        key={ask}
      />
      <button>Ask</button>
      <p className="hint">Sends this code, and the code connected to it, to Google’s Gemini.</p>
    </Form>
  );
}

type Props = { repo: string; about: About; ask: string; file?: string; line?: number };

export async function AnswerPanel({ repo, about, ask, file, line }: Props) {
  const answer = await getAnswer(repo, about, ask);
  if (!answer.ok) return <p className="notice">{answer.message}</p>;

  const { statements, dropped, missing, read } = answer.data;
  const chosen: Site | null = file && line ? { file, line } : null;
  const link = (site: Site) => hrefTo(repo, { ...site, about, ask });

  return (
    <>
      <Marks sites={statements.map((s) => s.site)} start={{ file: about.file, line: about.line ?? 0 }} file={file} />
      <ol className="statements">
        {statements.map(({ text, site, code }, i) => (
          <li key={i} className="knot">
            <Link href={link(site)} prefetch={false} aria-current={isSame(site, chosen) ? "location" : undefined}>
              <span className="reason">{text}</span>
              <code>{code}</code>
              <span className="where">
                {site.file}:{site.line}
              </span>
            </Link>
          </li>
        ))}
      </ol>
      {!statements.length && !missing && <p className="invite">No answer that the code backs up. Try asking in another way.</p>}
      {missing && (
        <p className="missing">
          <strong>Not in the code it read:</strong> {missing}
        </p>
      )}
      <details className="limits">
        <summary>How far to trust this</summary>
        <p>
          Written by AI. Each line shown is real and was read by the AI, but the wording can still be wrong, so check it
          against the code.
        </p>
        {dropped > 0 && <p>{dropped} left out, because the line given did not match the code.</p>}
        <p>It read only this:</p>
        <ul>
          {read.map(({ file, start, end, why }) => (
            <li key={`${file}:${start}`}>
              <Link href={link({ file, line: start })} prefetch={false} className="where">
                {file}:{start}–{end}
              </Link>{" "}
              {why}
            </li>
          ))}
        </ul>
      </details>
    </>
  );
}

const short = ({ file, line }: About) => `${file.split("/").pop()}${line ? `:${line}` : ""}`;
