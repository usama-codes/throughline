"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { hrefTo } from "@/logic/place";
import type { Site } from "@/logic/ripple";
import { buildTree, type TreeNode } from "@/logic/tree";

type Props = { repo: string; files: string[]; open?: string; change?: Site; trace?: Site };

export function FileList({ repo, files, open, change, trace }: Props) {
  const [filter, setFilter] = useState("");
  const tree = useMemo(() => buildTree(files), [files]);
  const wanted = filter.trim().toLowerCase();
  const matches = wanted ? files.filter((file) => file.toLowerCase().includes(wanted)) : [];

  const link = (path: string, name: string) => (
    <Link
      href={hrefTo(repo, { file: path, change, trace })}
      prefetch={false}
      className="file"
      aria-current={path === open ? "page" : undefined}
    >
      {name}
    </Link>
  );
  const branch = (nodes: TreeNode[]) => (
    <ul>
      {nodes.map((node) => (
        <li key={node.path}>
          {node.children.length ? (
            <details open={open?.startsWith(`${node.path}/`)}>
              <summary>{node.name}</summary>
              {branch(node.children)}
            </details>
          ) : (
            link(node.path, node.name)
          )}
        </li>
      ))}
    </ul>
  );

  return (
    <nav className="files" aria-label="Files">
      <input
        type="search"
        placeholder="Find a file"
        aria-label="Find a file"
        value={filter}
        onChange={(event) => setFilter(event.target.value)}
      />
      {!wanted ? (
        branch(tree)
      ) : matches.length ? (
        <ul className="matches">
          {matches.map((file) => (
            <li key={file}>{link(file, file)}</li>
          ))}
        </ul>
      ) : (
        <p>No file has “{filter.trim()}” in its path.</p>
      )}
    </nav>
  );
}
