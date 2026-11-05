import type { Metadata } from "next";
import { RichText, type Citation } from "@/components/rich-text-lazy";
import { Card, PageHeader, SectionTitle } from "@/components/ui";

// S1 owner check: a seeded gallery of invented answers for the rich renderer, including adversarial content.
// Not linked from navigation. Every sample is invented; nothing here is user data.
export const metadata: Metadata = { title: "Answer gallery" };

const CITATIONS: Record<string, Citation> = {
  L1: { href: "/items/invented-cache-post", title: "Invented post: a tiny cache" },
  L2: { href: "/github/invented-repo", title: "Invented repository: tinycache" },
  S2: { href: "https://example.com/invented-evidence", title: "Invented evidence page" },
  L3: { href: "javascript:alert(1)", title: "A citation with an unsafe link" },
};

const COMPARISON = `## Short answer

The invented cache keeps **forty** entries, so memory stays flat [L1]. The repository shows the same limit [L2], and an
outside page agrees [S2]. A label without a source stays text: [L9]. An unsafe citation stays text too: [L3].

### Why it matters

- Small caches are *predictable*.
- Eviction is ~~random~~ least-recently-used.
- Lists can nest:
  1. read the key;
  2. move it to the front.

> A quoted line from the invented post.

| Setting | Default | Range |
|:--------|:-------:|------:|
| limit | 40 | 1–1000 |
| ttl | 30 s | 1–3600 s |
| shards | 1 | 1–16 |

A long unbroken line: ${"averyveryverylongunbrokentokenwithoutanyspaces".repeat(4)}

Inline \`code\`, an [internal link](/library) and an [external link](https://example.com/docs).

- [x] a finished task
- [ ] an open task`;

const CODE = `Two code blocks:

\`\`\`python
cache = TinyCache(limit=40)  # invented example
cache.put("alpha", 1)
print(cache.get("alpha"))
\`\`\`

\`\`\`typescript
const value: number = cache.get("alpha") ?? 0;
export function twice(n: number): number { return n * 2; }
\`\`\``;

const graph = (spec: unknown) => `\`\`\`graph\n${JSON.stringify(spec)}\n\`\`\``;

const DIAGRAMS = `A flow:

${graph({ kind: "flow", direction: "LR", nodes: [
  { id: "q", label: "Question" }, { id: "s", label: "Search saved items" }, { id: "r", label: "Read pages" }, { id: "w", label: "Write report" },
], edges: [{ from: "q", to: "s" }, { from: "s", to: "r", label: "top 5" }, { from: "r", to: "w" }] })}

A sequence:

${graph({ kind: "sequence", nodes: [{ id: "u", label: "You" }, { id: "a", label: "App" }, { id: "m", label: "Model" }],
  edges: [{ from: "u", to: "a", label: "ask" }, { from: "a", to: "m", label: "question and context" }, { from: "m", to: "a", label: "answer" },
    { from: "a", to: "a", label: "check citations" }, { from: "a", to: "u", label: "show answer" }] })}`;

const OVERSIZED = graph({ kind: "flow", nodes: Array.from({ length: 60 }, (_, i) => ({ id: `n${i}`, label: `Step ${i + 1}` })),
  edges: Array.from({ length: 59 }, (_, i) => ({ from: `n${i}`, to: `n${i + 1}` })) });

const ADVERSARIAL = `Hostile parts: <script>alert(1)</script> <img src=x onerror=alert(2)> <span style="color:red">styled</span>

<div onclick="alert(4)">raw block html</div>

[a javascript link](javascript:alert(3)), [a data link](data:text/html,hi), [a protocol-relative link](//evil.example/a),
[a backslash link](/\\evil.example), an image ![invented image](https://example.com/x.png) and [plain http](http://example.com).

An oversized diagram falls back to text:

${OVERSIZED}

An unfinished **bold and an unclosed fence:

\`\`\`python
def unfinished(:`;

const SAMPLES = [
  { id: "comparison", title: "Comparison with citations", text: COMPARISON },
  { id: "code", title: "Code", text: CODE },
  { id: "diagrams", title: "Diagrams", text: DIAGRAMS },
  { id: "adversarial", title: "Adversarial content", text: ADVERSARIAL },
];

export default function GalleryPage() {
  return (
    <div className="flex flex-col gap-4" data-ui-state="ready">
      <PageHeader title="Answer gallery" description="Invented sample answers that show how Learn, Ask and Research answers are rendered." />
      {SAMPLES.map((sample) => (
        <Card key={sample.id} className="flex flex-col gap-3" data-testid={`gallery-${sample.id}`}>
          <SectionTitle>{sample.title}</SectionTitle>
          <RichText text={sample.text} citations={CITATIONS} />
        </Card>
      ))}
    </div>
  );
}
