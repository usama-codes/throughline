import Link from "next/link";
import { getExamples } from "@/logic/api";
import { hrefToExample } from "@/logic/place";

/** Questions to start from. Their answers are saved, so they are quick and work when the AI is busy. */
export async function Examples({ repo }: { repo: string }) {
  const examples = await getExamples(repo);
  if (!examples.ok || !examples.data.length) return null;
  return (
    <section className="examples" aria-label="Questions to try">
      <h3>Try one of these</h3>
      <ul>
        {examples.data.map((example) => (
          <li key={example.question}>
            <Link href={hrefToExample(repo, example)} prefetch={false}>
              {example.question}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
