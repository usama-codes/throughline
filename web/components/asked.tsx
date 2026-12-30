import { askQuestion } from "@/logic/api";
import { ActionLink } from "./action-list";
import { Statements } from "./answer-panel";
import { RequestDiagram } from "./request-diagram";
import { TracePanel } from "./trace-panel";

type Props = { repo: string; ask: string };

/** The answer from the code, or which actions the AI matched to the question. */
export async function Picked({ repo, ask }: Props) {
  const answer = await askQuestion(repo, ask);
  if (!answer.ok) return <p className="notice">{answer.message}</p>;
  const [best, ...others] = answer.data.actions;
  if (answer.data.answer) {
    return (
      <section className="picked" aria-label="Answer">
        <p>You asked: “{ask}”</p>
        <Statements repo={repo} answer={answer.data.answer} place={{ ask }} />
      </section>
    );
  }

  return (
    <section className="picked" aria-label="Answer">
      <p>You asked: “{ask}”</p>
      {!best ? (
        <p>The AI found nothing in this repo that fits. Try other words, or pick from the list below.</p>
      ) : (
        <>
          <h3>AI matched your question to</h3>
          <ul>
            <li>
              <ActionLink repo={repo} action={best} where />
            </li>
          </ul>
          <RequestDiagram repo={repo} trace={best.site} />
          {others.length > 0 && (
            <>
              <h3>It could also be</h3>
              <ul>
                {others.map((action) => (
                  <li key={`${action.site.file}:${action.site.line}:${action.name}`}>
                    <ActionLink repo={repo} action={action} where />
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </section>
  );
}

/** The steps of the best match. They come from the code, not from the AI. */
export async function AskedTrace({ repo, ask }: Props) {
  const answer = await askQuestion(repo, ask);
  const best = answer.ok ? answer.data.actions[0] : undefined;
  if (answer.ok && answer.data.answer) {
    return <p className="invite">Click a part of the answer to open the line it comes from.</p>;
  }
  if (!best) return <p className="invite">Pick an action to see what runs, step by step.</p>;
  return <TracePanel repo={repo} trace={best.site} />;
}
