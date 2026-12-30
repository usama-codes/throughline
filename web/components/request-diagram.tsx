import Link from "next/link";
import { getTrace } from "@/logic/api";
import { hrefTo } from "@/logic/place";
import { drawRequest, fit, LANES } from "@/logic/request";
import type { Site } from "@/logic/ripple";

const LANE = { screen: 0, server: 250, database: 500 };
const WIDTH = 220;
const HEIGHT = 44;
const ROW = 58;
const TOP = 28;
const TRUNK = 16; // where the line down from a box leaves it

/** The steps of one request, drawn by where they run. They come from the code, without AI. */
export async function RequestDiagram({ repo, trace }: { repo: string; trace: Site }) {
  const answer = await getTrace(repo, trace.file, trace.line);
  if (!answer.ok) return <p className="notice">{answer.message}</p>;
  const { boxes, links, leftOut, cut } = drawRequest(answer.data.steps);
  if (boxes.length < 2) return null;
  const top = (i: number) => TOP + i * ROW;

  return (
    <figure className="diagram">
      <h3>Where each step runs</h3>
      <div className="scroll">
        <svg viewBox={`-2 0 ${LANE.database + WIDTH + 4} ${top(boxes.length)}`} role="group" aria-label="The steps of this request, by where they run">
          {LANES.map((lane) => (
            <text key={lane} x={LANE[lane]} y="14" className="lane">
              {lane[0].toUpperCase() + lane.slice(1)}
            </text>
          ))}
          {links.map(({ from, to }) => {
            const [a, b] = [LANE[boxes[from].lane], LANE[boxes[to].lane]];
            const [x, start] = [a + TRUNK, top(from) + HEIGHT];
            const end = a === b ? `V${top(to)}` : `V${top(to) + HEIGHT / 2}H${a < b ? b : b + WIDTH}`;
            return <path key={to} d={`M${x} ${start}${end}`} className={`step ${boxes[to].step.confidence}`} />;
          })}
          {boxes.map(({ lane, step }, i) => (
            <Link key={i} href={hrefTo(repo, { ...step.site, trace })} prefetch={false} className={`box ${step.kind}`}>
              <title>{`${step.title}\n${step.site.file}:${step.site.line}`}</title>
              <rect x={LANE[lane]} y={top(i)} width={WIDTH} height={HEIGHT} rx="6" />
              <text x={LANE[lane] + 10} y={top(i) + 18}>{fit(step.title, 28)}</text>
              <text x={LANE[lane] + 10} y={top(i) + 34} className="at">
                {fit(`${step.site.file.split("/").slice(-2).join("/")}:${step.site.line}`, 32, "start")}
              </text>
            </Link>
          ))}
        </svg>
      </div>
      <figcaption>
        Read it from top to bottom. A line goes from a step to what it sets off; dashed means likely, not proven.
        {leftOut > 0 && ` ${leftOut} plain function calls in between are only in the list of steps.`}
        {cut > 0 && ` ${cut} more steps follow; see the list.`}
      </figcaption>
    </figure>
  );
}
