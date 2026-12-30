"use client";

import Link from "next/link";
import { useState } from "react";
import { hrefTo } from "@/logic/place";
import type { RepoMap as Drawing } from "@/logic/map";
import { fit } from "@/logic/request";

const ROW = 32;
const TOP = 28;
const LEFT = { x: 0, width: 230 };
const RIGHT = { x: 510, width: 210 };

type Chosen = { page?: string; table?: string };

/** Which pages use which tables. Point at a box to see only its lines; click it to list what happens there. */
export function RepoMap({ repo, map, chosen }: { repo: string; map: Drawing; chosen: Chosen }) {
  const [pointed, setPointed] = useState<Chosen>();
  const { page, table } = pointed ?? chosen;
  const isOn = (link: Drawing["links"][number]) => link.page === page || link.table === table;
  const on = map.links.filter(isOn);

  const height = Math.max(map.pages.length, map.tables.length) * ROW;
  const spread = (count: number) => (i: number) => TOP + ((i + 0.5) * height) / count;
  const [pageY, tableY] = [spread(map.pages.length), spread(map.tables.length)];
  const rowOfPage = new Map(map.pages.map(({ file }, i) => [file, pageY(i)]));
  const rowOfTable = new Map(map.tables.map(({ name }, i) => [name, tableY(i)]));

  return (
    <figure className="diagram">
      <h3>Which pages use which data</h3>
      <div className="scroll">
        <svg
          viewBox={`-2 0 ${RIGHT.x + RIGHT.width + 4} ${TOP + height + 2}`}
          className={page || table ? "map focused" : "map"}
          role="group"
          aria-label="Pages of the app, joined to the database tables they use"
          onPointerLeave={() => setPointed(undefined)}
        >
          <text x={LEFT.x} y="14" className="lane">Pages</text>
          <text x={RIGHT.x} y="14" className="lane">Database tables</text>
          {[...map.links].sort((a, b) => Number(a.changes) - Number(b.changes)).map((link) => {
            const [from, to] = [rowOfPage.get(link.page), rowOfTable.get(link.table)];
            const [start, middle] = [LEFT.x + LEFT.width, (LEFT.x + LEFT.width + RIGHT.x) / 2];
            return (
              <path
                key={`${link.page} ${link.table}`}
                d={`M${start} ${from}C${middle} ${from} ${middle} ${to} ${RIGHT.x} ${to}`}
                className={`${link.changes ? "changes" : "reads"} ${isOn(link) ? "on" : ""}`}
              />
            );
          })}
          {map.pages.map(({ file, name }) => (
            <Box
              key={file}
              {...LEFT}
              y={rowOfPage.get(file)!}
              name={name}
              href={hrefTo(repo, { page: file })}
              label={`${name}: ${uses(map.links.filter((l) => l.page === file))}`}
              on={file === page || on.some((l) => l.page === file)}
              current={file === chosen.page}
              point={() => setPointed({ page: file })}
              leave={() => setPointed(undefined)}
            />
          ))}
          {map.tables.map(({ name }) => (
            <Box
              key={name}
              {...RIGHT}
              y={rowOfTable.get(name)!}
              name={name}
              href={hrefTo(repo, { table: name })}
              label={`Table ${name}, used by ${map.links.filter((l) => l.table === name).length} pages`}
              on={name === table || on.some((l) => l.table === name)}
              current={name === chosen.table}
              point={() => setPointed({ table: name })}
              leave={() => setPointed(undefined)}
            />
          ))}
        </svg>
      </div>
      <figcaption>
        <span className="key changes">changes the data</span> <span className="key reads">only reads it</span>
        {map.everywhere.length > 0 && <> Every page uses the table {map.everywhere.join(" and ")}, so that is not drawn.</>} Click a
        box to see what happens there.
      </figcaption>
    </figure>
  );
}

type BoxProps = {
  x: number; y: number; width: number; name: string; href: string; label: string;
  on: boolean; current: boolean; point: () => void; leave: () => void;
};

function Box({ x, y, width, name, href, label, on, current, point, leave }: BoxProps) {
  return (
    <Link
      href={href}
      prefetch={false}
      scroll={false}
      className={on ? "box on" : "box"}
      aria-label={label}
      aria-current={current || undefined}
      onPointerEnter={point}
      onFocus={point}
      onBlur={leave}
    >
      <title>{name}</title>
      <rect x={x} y={y - 12} width={width} height="24" rx="5" />
      <text x={x + 10} y={y + 4}>{fit(name, Math.floor((width - 20) / 7))}</text>
    </Link>
  );
}

function uses(links: Drawing["links"]): string {
  return links.map(({ table, changes }) => `${changes ? "changes" : "reads"} ${table}`).join(", ");
}
