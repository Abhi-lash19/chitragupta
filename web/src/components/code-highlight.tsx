// Syntax highlighting for finished code fences, loaded as its own chunk on first use. lowlight returns a tree of
// text and <span class="hljs-…"> nodes; it is turned into React elements here (never innerHTML) and coloured by
// the class rules in globals.css, so no style attribute is ever produced.
import { createLowlight } from "lowlight";
import bash from "highlight.js/lib/languages/bash";
import go from "highlight.js/lib/languages/go";
import javascript from "highlight.js/lib/languages/javascript";
import json from "highlight.js/lib/languages/json";
import python from "highlight.js/lib/languages/python";
import rust from "highlight.js/lib/languages/rust";
import sql from "highlight.js/lib/languages/sql";
import typescript from "highlight.js/lib/languages/typescript";
import yaml from "highlight.js/lib/languages/yaml";
import type { ReactNode } from "react";

const lowlight = createLowlight({ bash, go, javascript, json, python, rust, sql, typescript, yaml });
lowlight.registerAlias({ bash: ["sh", "shell", "zsh"], javascript: ["js", "jsx"], typescript: ["ts", "tsx"], python: ["py"], rust: ["rs"], yaml: ["yml"] });

type HastNode = { type: string; value?: string; tagName?: string; properties?: { className?: unknown }; children?: HastNode[] };

function toReact(nodes: HastNode[], prefix: string): ReactNode[] {
  return nodes.map((node, i) => {
    if (node.type === "text") return node.value ?? "";
    if (node.type !== "element") return null;
    const classes = Array.isArray(node.properties?.className) ? node.properties.className : [];
    const className = classes.filter((c): c is string => typeof c === "string" && /^hljs-([a-z_-]{1,40})$/.test(c)).join(" ");
    return <span key={`${prefix}${i}`} className={className || undefined}>{toReact(node.children ?? [], `${prefix}${i}.`)}</span>;
  });
}

/** Highlighted children for `code`, or null when the language is not one of the registered grammars. */
export function highlight(code: string, language: string): ReactNode[] | null {
  if (!lowlight.registered(language)) return null;
  return toReact(lowlight.highlight(language, code).children as HastNode[], "");
}
