export type TreeNode = { name: string; path: string; children: TreeNode[] };

/** Nested folders from a flat list of files. Folders that hold only another folder are joined, as in "src/app". */
export function buildTree(files: string[], prefix = ""): TreeNode[] {
  const folders = new Map<string, string[]>();
  const here: TreeNode[] = [];
  for (const path of files) {
    const [head, ...rest] = path.slice(prefix.length).split("/");
    if (rest.length) folders.set(head, [...(folders.get(head) ?? []), path]);
    else here.push({ name: head, path, children: [] });
  }
  const joined = [...folders].map(([name, inside]) => {
    const path = prefix + name;
    const children = buildTree(inside, `${path}/`);
    const [only] = children;
    if (children.length > 1 || !only.children.length) return { name, path, children };
    return { ...only, name: `${name}/${only.name}` };
  });
  const byName = (a: TreeNode, b: TreeNode) => a.name.localeCompare(b.name);
  return [...joined.sort(byName), ...here.sort(byName)];
}
