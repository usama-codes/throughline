import type { Site } from "./ripple";

export type Step = {
  kind: "start" | "call" | "network" | "database" | "gap";
  depth: number;
  title: string;
  site: Site;
  to: Site | null;
  confidence: "proven" | "likely";
  reason: string;
  when: string[];
  code: string;
};

export type Trace = { steps: Step[]; left_out: number; complete: boolean };

/** Something that can set off a trace: a click, a page opening, or server code nothing on screen reaches. */
export type Action = {
  name: string;
  label: string;
  trigger: string;
  component: string;
  site: Site;
  reaches: string[];
  /** Page files that can show it, and the database tables it uses. */
  pages: string[];
  tables: { name: string; changes: boolean }[];
};

const PLAIN = /^(for each of |later|after it is shown)/;

export function whenText(when: string[]): string {
  return when
    .map((condition) => {
      if (PLAIN.test(condition)) return condition;
      if (condition === "something fails") return "if something fails";
      return condition.startsWith("not: ") ? `unless ${condition.slice(5)}` : `only if ${condition}`;
    })
    .join(", ");
}

export function matches(action: Action, search: string): boolean {
  const about = [action.name, action.label, action.component, action.site.file, ...action.reaches].join(" ").toLowerCase();
  return search.toLowerCase().split(/\s+/).every((word) => about.includes(word));
}

export function titleOf({ name, label }: Action): string {
  return /^on[A-Z]\w* on /.test(name) && label ? label : name;
}
