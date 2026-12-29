import type { Site } from "@/logic/ripple";

/** Marks lines in the open file. A style tag, so the code does not wait for the analysis. */
export function Marks({ sites, start, file }: { sites: Site[]; start: Site; file?: string }) {
  const lines = sites.filter((site) => site.file === file).map((site) => `#L${site.line}`);
  const rules = [
    lines.length ? `${lines.join()}{--mark:var(--thread)}` : "",
    start.file === file ? `#L${start.line}{--mark:var(--thread);--fill:var(--tint)}` : "",
  ];
  return <style>{rules.join("")}</style>;
}
