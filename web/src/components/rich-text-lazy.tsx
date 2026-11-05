"use client";
// App code renders answers, reports and READMEs through this wrapper. The rich renderer (rich-text.tsx) is a
// client-only lazy chunk so it never counts towards first-load JavaScript (D-57); until it arrives, the simple
// MarkdownText renderer shows the same text.
import dynamic from "next/dynamic";
import { createContext, useContext } from "react";
import { MarkdownText } from "./markdown-text";
import type { RichTextProps } from "./rich-text";

export type { Citation, RichTextProps } from "./rich-text";

// next/dynamic gives the loading component no props, so the text reaches the fallback through context.
const Pending = createContext<RichTextProps | null>(null);

function Fallback() {
  const props = useContext(Pending);
  return props ? <MarkdownText text={props.text} headingLevel={props.headingLevel} /> : null;
}

const Renderer = dynamic(() => import("./rich-text"), { ssr: false, loading: Fallback });

export function RichText(props: RichTextProps) {
  return (
    <Pending value={props}>
      <Renderer {...props} />
    </Pending>
  );
}
