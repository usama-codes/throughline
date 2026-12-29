export type Site = { file: string; line: number };

export type Effect = {
  site: Site;
  function: string;
  distance: number;
  confidence: "proven" | "likely";
  reason: string;
  because: Site | null;
  test: boolean;
  code: string;
};

export type Ripple = { targets: string[]; effects: Effect[]; complete: boolean };

export const isSame = (a: Site | null | undefined, b: Site | null | undefined) =>
  Boolean(a && b && a.file === b.file && a.line === b.line);

/** The effects leading from the changed line to one place, first step first. Empty if the change does not reach it. */
export function chainTo(effects: Effect[], site: Site): Effect[] {
  const chain: Effect[] = [];
  let next: Site | null = site;
  while (next) {
    const effect = effects.find((e) => isSame(e.site, next));
    if (!effect || chain.includes(effect)) break;
    chain.unshift(effect);
    next = effect.because;
  }
  return chain;
}

export function groupBySteps(effects: Effect[]) {
  const steps = new Map<number, Effect[]>();
  for (const effect of effects.filter((e) => !e.test)) {
    steps.set(effect.distance, [...(steps.get(effect.distance) ?? []), effect]);
  }
  return {
    steps: [...steps].sort(([a], [b]) => a - b).map(([distance, effects]) => ({ distance, effects })),
    tests: effects.filter((e) => e.test),
  };
}
