"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, type MouseEvent, type ReactNode } from "react";
import { hrefTo } from "@/logic/place";

type Props = { repo: string; file: string; line?: number; children: ReactNode };

/** Makes a whole line clickable without a script per line, and brings the current line into view. */
export function CodeLines({ repo, file, line, children }: Props) {
  const router = useRouter();
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const target = line && box.current?.querySelector(`#L${line}`);
    if (!box.current || !target) return;
    const [around, at] = [box.current.getBoundingClientRect(), target.getBoundingClientRect()];
    if (at.top < around.top || at.bottom > around.bottom) target.scrollIntoView({ block: "center" });
  }, [file, line]);

  function open(event: MouseEvent) {
    const n = Number((event.target as Element).closest<HTMLElement>("[data-line]")?.dataset.line);
    // Leave new-tab clicks and text selection alone.
    if (!n || event.metaKey || event.ctrlKey || event.shiftKey || window.getSelection()?.toString()) return;
    event.preventDefault();
    router.push(hrefTo(repo, { file, line: n, change: { file, line: n } }), { scroll: false });
  }

  return (
    <div className="lines" ref={box} onClick={open}>
      {children}
    </div>
  );
}
