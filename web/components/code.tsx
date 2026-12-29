import { codeToTokens, type BundledLanguage } from "shiki";
import { hrefTo } from "@/logic/place";
import { CodeLines } from "./code-lines";

type Props = { repo: string; file: string; text: string; line?: number };

export async function Code({ repo, file, text, line }: Props) {
  const { tokens } = await codeToTokens(text, {
    lang: languageOf(file),
    themes: { light: "github-light-default", dark: "github-dark-default" },
  });
  return (
    <>
      <h2 className="path">{file}</h2>
      <CodeLines repo={repo} file={file} line={line}>
        {tokens.map((parts, i) => {
          const n = i + 1;
          return (
            <div key={n} id={`L${n}`} data-line={n} className={n === line ? "line current" : "line"}>
              <a
                href={hrefTo(repo, { file, line: n, change: { file, line: n } })}
                aria-label={`Line ${n}: what could a change affect?`}
              >
                {n}
              </a>
              <code>
                {parts.map((part) => (
                  <span key={part.offset} style={part.htmlStyle}>
                    {part.content}
                  </span>
                ))}
              </code>
            </div>
          );
        })}
      </CodeLines>
    </>
  );
}

function languageOf(file: string): BundledLanguage {
  if (file.endsWith("x")) return "tsx";
  return /\.[mc]?js$/.test(file) ? "javascript" : "typescript";
}
