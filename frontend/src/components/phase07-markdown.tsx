"use client";
/** Safe minimal Markdown renderer for Phase 07 AI output.
 * No dangerouslySetInnerHTML: every node is built as a React element from
 * parsed text, so model/user content can never inject markup. Supports
 * headings, bold/italic, inline code, links (http/https/mailto/relative),
 * bullet + numbered lists, blockquotes, rules, tables and fenced code
 * blocks with a copy button. */
import { useState, type ReactNode } from "react";
import { Check, Copy } from "lucide-react";

function safeHref(href: string): string | null {
  const h = href.trim();
  if (/^(https?:\/\/|mailto:)/i.test(h)) return h;
  if (h.startsWith("/") && !h.startsWith("//")) return h;
  if (h.startsWith("#")) return h;
  return null;
}

/** Inline formatting: `code`, **bold**, *italic*, [text](href). */
function renderInline(text: string, keyPrefix: string): ReactNode[] {
  const pattern =
    /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\*[^*\n]+\*)|(\[[^\]\n]+\]\([^)\s]+\))/g;
  const out: ReactNode[] = [];
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = pattern.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const token = m[0];
    const key = `${keyPrefix}-${i++}`;
    if (token.startsWith("`")) {
      out.push(
        <code key={key}
          className="rounded bg-[#EFF6FF] px-1.5 py-0.5 font-mono text-[0.85em] text-[#0B5ED7]">
          {token.slice(1, -1)}
        </code>);
    } else if (token.startsWith("**")) {
      out.push(<strong key={key} className="font-bold">
        {renderInline(token.slice(2, -2), key)}</strong>);
    } else if (token.startsWith("*")) {
      out.push(<em key={key}>{renderInline(token.slice(1, -1), key)}</em>);
    } else {
      const link = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(token);
      const href = link ? safeHref(link[2]) : null;
      if (link && href) {
        out.push(
          <a key={key} href={href}
            {...(href.startsWith("http")
              ? { target: "_blank", rel: "noopener noreferrer" } : {})}
            className="font-semibold text-[#0077e6] underline decoration-cyan-300 underline-offset-2 hover:text-[#0B5ED7]">
            {link[1]}
          </a>);
      } else {
        out.push(token);
      }
    }
    last = m.index + token.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function CopyButton({ text, label = "Copy" }: {
  text: string; label?: string;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <button type="button"
      aria-label={`${label} to clipboard`}
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 2000);
        }).catch(() => undefined);
      }}
      className="inline-flex items-center gap-1 rounded-full px-2 py-1 text-xs font-semibold text-[#5B7290] transition hover:bg-[#EFF6FF] hover:text-[#0077e6]">
      {copied
        ? <><Check className="h-3.5 w-3.5" aria-hidden /> Copied</>
        : <><Copy className="h-3.5 w-3.5" aria-hidden /> {label}</>}
    </button>
  );
}

function CodeBlock({ code, language }: { code: string; language?: string }) {
  return (
    <div className="my-3 overflow-hidden rounded-xl border border-cyan-400/20 bg-[#041544]">
      <div className="flex items-center justify-between px-3 py-1.5">
        <span className="text-[11px] font-bold uppercase tracking-wider text-cyan-300">
          {language || "code"}
        </span>
        <span className="[&_button]:text-cyan-200 [&_button:hover]:bg-white/10 [&_button:hover]:text-white">
          <CopyButton text={code} label="Copy code" />
        </span>
      </div>
      <pre className="overflow-x-auto px-4 pb-4 pt-1 text-[13px] leading-relaxed text-blue-50">
        <code>{code}</code>
      </pre>
    </div>
  );
}

const isTableRow = (line: string) => /^\s*\|.*\|\s*$/.test(line);
const isTableSep = (line: string) => /^\s*\|?[\s:|-]+\|?\s*$/.test(line)
  && line.includes("-");
const splitRow = (line: string) =>
  line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

export function Markdown({ content, className = "" }: {
  content?: string | null; className?: string;
}) {
  const text = (content ?? "").replace(/\r\n/g, "\n");
  if (!text.trim()) return null;
  const lines = text.split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  let key = 0;
  const nextKey = () => `md-${key++}`;

  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }

    const fence = /^```(\S*)\s*$/.exec(line.trim());
    if (fence) {
      const buf: string[] = [];
      i++;
      while (i < lines.length && !/^```\s*$/.test(lines[i].trim())) {
        buf.push(lines[i]); i++;
      }
      i++; // closing fence (or EOF)
      blocks.push(<CodeBlock key={nextKey()} code={buf.join("\n")}
        language={fence[1] || undefined} />);
      continue;
    }

    const heading = /^(#{1,4})\s+(.*)$/.exec(line);
    if (heading) {
      const level = heading[1].length;
      const cls = level <= 2
        ? "mt-4 text-base font-extrabold text-[#0F2A44] first:mt-0"
        : "mt-3 text-sm font-bold text-[#0F2A44] first:mt-0";
      const Tag = (level <= 2 ? "h3" : "h4") as "h3" | "h4";
      blocks.push(<Tag key={nextKey()} className={cls}>
        {renderInline(heading[2], nextKey())}</Tag>);
      i++; continue;
    }

    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      blocks.push(<hr key={nextKey()} className="my-4 border-[#DCE8F7]" />);
      i++; continue;
    }

    if (isTableRow(line) && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const head = splitRow(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && isTableRow(lines[i])) {
        rows.push(splitRow(lines[i])); i++;
      }
      blocks.push(
        <div key={nextKey()} className="my-3 overflow-x-auto rounded-xl border border-[#DCE8F7]">
          <table className="w-full text-left text-[13px]">
            <thead className="bg-[#F5F9FF]"><tr>
              {head.map((h, j) => (
                <th key={j} className="px-3 py-2 font-bold text-[#0F2A44]">
                  {renderInline(h, `th-${j}`)}</th>))}
            </tr></thead>
            <tbody>
              {rows.map((row, r) => (
                <tr key={r} className="border-t border-[#EFF6FF]">
                  {row.map((c, j) => (
                    <td key={j} className="px-3 py-2 align-top">
                      {renderInline(c, `td-${r}-${j}`)}</td>))}
                </tr>))}
            </tbody>
          </table>
        </div>);
      continue;
    }

    if (/^\s*>\s?/.test(line)) {
      const buf: string[] = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        buf.push(lines[i].replace(/^\s*>\s?/, "")); i++;
      }
      blocks.push(
        <blockquote key={nextKey()}
          className="my-3 border-l-4 border-[#00c2ff] bg-[#F5F9FF] px-4 py-2 text-sm text-[#47617f]">
          {renderInline(buf.join(" "), nextKey())}
        </blockquote>);
      continue;
    }

    const bullet = /^\s*[-*+]\s+(.*)$/.exec(line);
    const numbered = /^\s*\d+[.)]\s+(.*)$/.exec(line);
    if (bullet || numbered) {
      const ordered = !!numbered;
      const items: string[] = [];
      while (i < lines.length) {
        const b = ordered
          ? /^\s*\d+[.)]\s+(.*)$/.exec(lines[i])
          : /^\s*[-*+]\s+(.*)$/.exec(lines[i]);
        if (!b) break;
        items.push(b[1]); i++;
      }
      const ListTag = (ordered ? "ol" : "ul") as "ol" | "ul";
      blocks.push(
        <ListTag key={nextKey()}
          className={`my-2 space-y-1 pl-5 text-sm leading-relaxed ${ordered ? "list-decimal" : "list-disc"}`}>
          {items.map((item, j) => (
            <li key={j}>{renderInline(item, `li-${j}`)}</li>))}
        </ListTag>);
      continue;
    }

    const buf: string[] = [line.trim()];
    i++;
    while (i < lines.length && lines[i].trim()
      && !/^(#{1,4})\s/.test(lines[i])
      && !/^```/.test(lines[i].trim())
      && !/^\s*[-*+]\s+/.test(lines[i])
      && !/^\s*\d+[.)]\s+/.test(lines[i])
      && !/^\s*>\s?/.test(lines[i])
      && !isTableRow(lines[i])) {
      buf.push(lines[i].trim()); i++;
    }
    blocks.push(
      <p key={nextKey()} className="my-2 text-sm leading-relaxed first:mt-0 last:mb-0" dir="auto">
        {renderInline(buf.join(" "), nextKey())}
      </p>);
  }

  return <div className={`min-w-0 break-words ${className}`}>{blocks}</div>;
}
