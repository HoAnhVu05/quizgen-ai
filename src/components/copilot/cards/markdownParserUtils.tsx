import React, { useState } from 'react';
import { BlockMath, InlineMath } from 'react-katex';
import { Check, Copy, ExternalLink } from 'lucide-react';

/**
 * Phân tách inline Markdown + KaTeX ($...$), Bold (**...**), Italic (*...*), Code (`...`), Link ([...](...))
 */
export function renderInlineContent(text: string): React.ReactNode[] {
  if (!text) return [];
  const regex = /(\$(?:\\\$|[^\$\n])+\$|`[^`\n]+`|\*\*[^*]+?\*\*|\*[^*]+?\*|\[[^\]]+\]\([^)]+\))/g;
  const parts: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) parts.push(text.substring(lastIndex, match.index));
    const token = match[0];
    const key = `inline-${match.index}`;

    if (token.startsWith('$') && token.endsWith('$')) {
      const mathExp = token.slice(1, -1).trim();
      try {
        parts.push(
          <span key={key} className="inline-math-wrapper mx-0.5 text-teal-800 font-medium">
            <InlineMath math={mathExp} />
          </span>
        );
      } catch {
        parts.push(<span key={key} className="font-mono text-rose-600">{token}</span>);
      }
    } else if (token.startsWith('`') && token.endsWith('`')) {
      parts.push(
        <code key={key} className="px-1.5 py-0.5 mx-0.5 bg-slate-100 text-slate-800 rounded text-xs font-mono border border-slate-200">
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith('**') && token.endsWith('**')) {
      parts.push(<strong key={key} className="font-bold text-slate-900">{renderInlineContent(token.slice(2, -2))}</strong>);
    } else if (token.startsWith('*') && token.endsWith('*')) {
      parts.push(<em key={key} className="italic text-slate-800">{renderInlineContent(token.slice(1, -1))}</em>);
    } else if (token.startsWith('[') && token.includes('](') && token.endsWith(')')) {
      const linkMatch = token.match(/\[([^\]]+)\]\(([^)]+)\)/);
      if (linkMatch) {
        const rawHref = (linkMatch[2] || '').trim();
        const isSafeHref = /^(https?:\/\/|mailto:|tel:|\/(?!\/))/i.test(rawHref);
        parts.push(
          isSafeHref ? (
            <a key={key} href={rawHref} target="_blank" rel="noopener noreferrer" className="text-[#008689] hover:text-[#006d70] underline font-medium inline-flex items-center gap-0.5">
              {linkMatch[1]}
              <ExternalLink className="w-3 h-3" />
            </a>
          ) : (
            <span key={key} className="text-slate-700 font-medium">{linkMatch[1]}</span>
          )
        );
      } else {
        parts.push(token);
      }
    } else {
      parts.push(token);
    }
    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) parts.push(text.substring(lastIndex));
  return parts;
}

export const CodeBlock: React.FC<{ code: string; language?: string }> = ({ code, language }) => {
  const [copied, setCopied] = useState(false);
  return (
    <div className="my-2.5 rounded-xl overflow-hidden border border-slate-700 bg-slate-900 shadow-sm text-slate-200">
      <div className="px-3 py-1.5 bg-slate-800 flex items-center justify-between text-xs text-slate-300 font-mono border-b border-slate-700">
        <span>{language || 'code'}</span>
        <button
          type="button"
          data-testid="markdown-codeblock-copy-btn"
          onClick={() => {
            void navigator.clipboard?.writeText(code);
            setCopied(true);
            setTimeout(() => setCopied(false), 1800);
          }}
          className="flex items-center gap-1 px-2 py-0.5 rounded hover:bg-slate-700 text-slate-200 transition-colors cursor-pointer"
        >
          {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
          <span>{copied ? 'Đã sao chép' : 'Sao chép'}</span>
        </button>
      </div>
      <pre className="p-3 text-xs font-mono overflow-x-auto leading-relaxed text-slate-100">
        <code>{code}</code>
      </pre>
    </div>
  );
};

export function parseMarkdownBlocks(markdownText: string): React.ReactNode[] {
  if (!markdownText) return [];
  const lines = markdownText.split('\n');
  const blocks: React.ReactNode[] = [];
  let currentList: { type: 'ul' | 'ol'; items: string[] } | null = null;
  let currentCodeBlock: { lang: string; lines: string[] } | null = null;
  let currentMathBlock: string[] | null = null;
  let currentBlockquote: string[] = [];
  let currentTable: string[][] = [];

  const renderMath = (math: string, key: string, rawFallback: string) => {
    try {
      blocks.push(
        <div key={key} className="my-2.5 overflow-x-auto text-center py-2 px-2 bg-slate-50 border border-slate-200/70 rounded-lg">
          <BlockMath math={math} />
        </div>
      );
    } catch {
      blocks.push(<div key={`${key}-err`} className="font-mono text-rose-600 my-1 text-xs">{rawFallback}</div>);
    }
  };

  const flushTable = (key: string) => {
    if (currentTable.length === 0) return;
    const rows = currentTable.filter((r) => !r.every((cell) => /^:?-+:?$/.test(cell.trim())));
    if (rows.length > 0) {
      const header = rows[0];
      const bodyRows = rows.slice(1);
      blocks.push(
        <div key={key} className="my-2.5 overflow-x-auto rounded-xl border border-slate-200 shadow-sm">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-teal-50/80 border-b border-slate-200">
                {header.map((cell, cIdx) => (
                  <th key={`th-${cIdx}`} className="px-2.5 py-1.5 font-bold text-slate-800 whitespace-nowrap">
                    {renderInlineContent(cell.trim())}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {bodyRows.map((row, rIdx) => (
                <tr key={`tr-${rIdx}`} className="hover:bg-slate-50/70">
                  {header.map((_, cIdx) => (
                    <td key={`td-${rIdx}-${cIdx}`} className="px-2.5 py-1.5 text-slate-700 leading-snug">
                      {renderInlineContent((row[cIdx] || '').trim())}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }
    currentTable = [];
  };

  const flushList = (key: string) => {
    if (!currentList) return;
    if (currentList.type === 'ul') {
      blocks.push(
        <ul key={key} className="space-y-1 my-2 pl-4 list-disc list-outside text-slate-700">
          {currentList.items.map((item, idx) => (
            <li key={`ul-item-${idx}`} className="leading-relaxed">{renderInlineContent(item)}</li>
          ))}
        </ul>
      );
    } else {
      blocks.push(
        <ol key={key} className="space-y-1 my-2 pl-4 list-decimal list-outside text-slate-700 font-medium">
          {currentList.items.map((item, idx) => (
            <li key={`ol-item-${idx}`} className="leading-relaxed">
              <span className="font-normal text-slate-700">{renderInlineContent(item)}</span>
            </li>
          ))}
        </ol>
      );
    }
    currentList = null;
  };

  const flushBlockquote = (key: string) => {
    if (currentBlockquote.length === 0) return;
    blocks.push(
      <blockquote key={key} className="my-2 pl-3 py-1.5 border-l-2 border-[#008689] bg-teal-50/40 text-slate-700 text-xs italic rounded-r-lg">
        {currentBlockquote.map((q, idx) => (
          <p key={`quote-${idx}`} className="leading-relaxed">{renderInlineContent(q)}</p>
        ))}
      </blockquote>
    );
    currentBlockquote = [];
  };

  const flushAll = (idx: number) => {
    flushList(`flush-list-${idx}`);
    flushBlockquote(`flush-quote-${idx}`);
    flushTable(`flush-table-${idx}`);
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();

    if (trimmed.startsWith('```')) {
      if (currentCodeBlock) {
        blocks.push(<CodeBlock key={`code-${i}`} code={currentCodeBlock.lines.join('\n')} language={currentCodeBlock.lang} />);
        currentCodeBlock = null;
      } else {
        flushAll(i);
        currentCodeBlock = { lang: trimmed.slice(3).trim(), lines: [] };
      }
      continue;
    }
    if (currentCodeBlock) {
      currentCodeBlock.lines.push(line);
      continue;
    }

    // Multiline block math $$ ... $$
    if (currentMathBlock) {
      if (trimmed.endsWith('$$')) {
        const tail = trimmed.slice(0, -2).trim();
        if (tail) currentMathBlock.push(tail);
        const mathContent = currentMathBlock.join('\n').trim();
        renderMath(mathContent, `blockmath-${i}`, `$$\n${mathContent}\n$$`);
        currentMathBlock = null;
      } else {
        currentMathBlock.push(line);
      }
      continue;
    }
    if (trimmed === '$$' || (trimmed.startsWith('$$') && !trimmed.endsWith('$$'))) {
      flushAll(i);
      const firstLine = trimmed.slice(2).trim();
      currentMathBlock = firstLine ? [firstLine] : [];
      continue;
    }
    if (trimmed.startsWith('$$') && trimmed.endsWith('$$') && trimmed.length > 4) {
      flushAll(i);
      renderMath(trimmed.slice(2, -2).trim(), `blockmath-${i}`, trimmed);
      continue;
    }

    if (trimmed.startsWith('>')) {
      flushList(`flush-list-${i}`);
      flushTable(`flush-table-${i}`);
      currentBlockquote.push(trimmed.slice(1).trim());
      continue;
    }
    flushBlockquote(`flush-quote-${i}`);

    if (trimmed.startsWith('|') && trimmed.endsWith('|') && trimmed.length > 2) {
      flushList(`flush-list-${i}`);
      flushBlockquote(`flush-quote-${i}`);
      currentTable.push(trimmed.slice(1, -1).split('|'));
      continue;
    }
    flushTable(`flush-table-${i}`);

    const ulMatch = line.match(/^(\s*)[-*]\s+(.+)/);
    const olMatch = line.match(/^(\s*)\d+\.\s+(.+)/);
    if (ulMatch) {
      if (!currentList || currentList.type !== 'ul') {
        flushList(`flush-list-${i}`);
        currentList = { type: 'ul', items: [ulMatch[2]] };
      } else {
        currentList.items.push(ulMatch[2]);
      }
      continue;
    }
    if (olMatch) {
      if (!currentList || currentList.type !== 'ol') {
        flushList(`flush-list-${i}`);
        currentList = { type: 'ol', items: [olMatch[2]] };
      } else {
        currentList.items.push(olMatch[2]);
      }
      continue;
    }
    flushList(`flush-list-${i}`);

    if (!trimmed) continue;

    if (trimmed.startsWith('### ')) {
      blocks.push(
        <h3 key={`h3-${i}`} className="text-xs font-bold text-slate-900 mt-2.5 mb-1 tracking-tight flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-[#008689]" />
          {renderInlineContent(trimmed.slice(4))}
        </h3>
      );
      continue;
    }
    if (trimmed.startsWith('## ')) {
      blocks.push(
        <h2 key={`h2-${i}`} className="text-sm font-extrabold text-slate-900 mt-3 mb-1 tracking-tight border-b border-slate-200/60 pb-1">
          {renderInlineContent(trimmed.slice(3))}
        </h2>
      );
      continue;
    }
    if (trimmed.startsWith('# ')) {
      blocks.push(
        <h1 key={`h1-${i}`} className="text-base font-black text-slate-900 mt-3 mb-1 tracking-tight">
          {renderInlineContent(trimmed.slice(2))}
        </h1>
      );
      continue;
    }
    blocks.push(<p key={`p-${i}`} className="leading-relaxed my-1.5 text-slate-700">{renderInlineContent(line)}</p>);
  }

  flushList('flush-list-end');
  flushBlockquote('flush-quote-end');
  flushTable('flush-table-end');
  if (currentMathBlock && currentMathBlock.length > 0) {
    const mathContent = currentMathBlock.join('\n').trim();
    renderMath(mathContent, 'blockmath-end', `$$\n${mathContent}`);
  }
  if (currentCodeBlock) {
    blocks.push(<CodeBlock key="code-end" code={currentCodeBlock.lines.join('\n')} language={currentCodeBlock.lang} />);
  }
  return blocks;
}
