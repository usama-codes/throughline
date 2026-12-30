import type { Step } from "./trace";

export const LANES = ["screen", "server", "database"] as const;
export type Lane = (typeof LANES)[number];
export type Box = { lane: Lane; step: Step };

const EASY_TO_READ = 14; // with more steps than this, plain calls are left out
const MOST = 30;
const SERVER_FILE = /(^|\/)convex\/|\/route\.\w+$/;

/** One request, with each step in the lane where it runs. `links` hold positions in `boxes`. */
export function drawRequest(steps: Step[]): {
  boxes: Box[];
  links: { from: number; to: number }[];
  leftOut: number;
  cut: number;
} {
  const all = inLanes(steps);
  const kept = all.length > EASY_TO_READ ? all.filter(({ step }) => step.kind !== "call") : all;
  const boxes = kept.slice(0, MOST);
  const links = [];
  for (let to = 1; to < boxes.length; to++) links.push({ from: callerOf(boxes, to), to });
  return { boxes, links, leftOut: all.length - kept.length, cut: kept.length - boxes.length };
}

function inLanes(steps: Step[]): Box[] {
  const startsOnServer = steps.length > 0 && SERVER_FILE.test(steps[0].site.file);
  let crossedAt = Infinity; // how deep the call was that went from the screen to the server
  return steps.map((step) => {
    if (step.depth <= crossedAt) crossedAt = Infinity;
    const onServer = startsOnServer || crossedAt < Infinity;
    if (step.kind === "network" && !onServer) crossedAt = step.depth;
    const lane = step.kind === "database" ? "database" : onServer || step.kind === "network" ? "server" : "screen";
    return { lane, step };
  });
}

/** Steps are in the order they run, and what a step calls is one deeper. */
function callerOf(boxes: Box[], at: number): number {
  for (let i = at - 1; i > 0; i--) if (boxes[i].step.depth < boxes[at].step.depth) return i;
  return 0;
}

/** SVG text does not wrap or shorten itself. *from* is the end to shorten: a path says most at its end. */
export function fit(text: string, most: number, from: "start" | "end" = "end"): string {
  if (text.length <= most) return text;
  return from === "end" ? `${text.slice(0, most - 1)}…` : `…${text.slice(1 - most)}`;
}
