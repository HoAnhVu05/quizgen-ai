import React from 'react';
import { Copy } from 'lucide-react';

export interface WorkspaceSession {
  id: string;
  title: string;
  mtime: number;
  formattedTime: string;
  isCurrent?: boolean;
}

export interface LiveFeedEvent {
  id: string;
  stepIndex?: number;
  kind: 'tool_call' | 'user_prompt' | 'agent_reply' | 'terminal_result';
  category?: 'code' | 'terminal' | 'system';
  name?: string;
  title: string;
  command?: string;
  filePath?: string;
  fileName?: string;
  content?: string;
  timestamp?: string;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'agent';
  senderName: string;
  text: string;
  timestamp: string;
  imageUrl?: string;
}

export interface SystemStats {
  status?: string;
  host?: string;
  workspace?: string;
  agent?: string;
  cpuUsage?: string;
  ramUsage?: string;
}

const renderInlineMarkdown = (line: string): React.ReactNode => {
  const parts: React.ReactNode[] = [];
  let remaining = line;
  let key = 0;

  while (remaining.length > 0) {
    const codeMatch = remaining.match(/^`([^`]+)`/);
    if (codeMatch) {
      parts.push(
        <code
          key={key++}
          className="px-1.5 py-0.5 rounded bg-zinc-800 text-emerald-300 font-mono text-[11px] border border-zinc-700/60 mx-0.5"
        >
          {codeMatch[1]}
        </code>
      );
      remaining = remaining.slice(codeMatch[0].length);
      continue;
    }

    const boldMatch = remaining.match(/^(\*\*|__)(.*?)\1/);
    if (boldMatch) {
      parts.push(
        <strong key={key++} className="font-semibold text-zinc-100">
          {boldMatch[2]}
        </strong>
      );
      remaining = remaining.slice(boldMatch[0].length);
      continue;
    }

    const italicMatch = remaining.match(/^(\*|_)(.*?)\1/);
    if (italicMatch && !italicMatch[2].includes('*') && !italicMatch[2].includes('_')) {
      parts.push(
        <em key={key++} className="italic text-zinc-300">
          {italicMatch[2]}
        </em>
      );
      remaining = remaining.slice(italicMatch[0].length);
      continue;
    }

    const linkMatch = remaining.match(/^\[(.*?)\]\((.*?)\)/);
    if (linkMatch) {
      parts.push(
        <span key={key++} className="text-emerald-400 font-medium underline underline-offset-2">
          {linkMatch[1]}
        </span>
      );
      remaining = remaining.slice(linkMatch[0].length);
      continue;
    }

    const nextSpecial = remaining.search(/[`\*_\[]/);
    if (nextSpecial === -1) {
      parts.push(remaining);
      break;
    } else if (nextSpecial === 0) {
      parts.push(remaining[0]);
      remaining = remaining.slice(1);
    } else {
      parts.push(remaining.slice(0, nextSpecial));
      remaining = remaining.slice(nextSpecial);
    }
  }

  return parts;
};

export const renderMarkdownContent = (text: string): React.ReactNode => {
  if (!text) return null;

  const blocks = text.split(/(```[\s\S]*?```)/g);

  return blocks.map((block, bIdx) => {
    if (block.startsWith('```') && block.endsWith('```')) {
      const firstLineEnd = block.indexOf('\n');
      const lang = firstLineEnd !== -1 ? block.slice(3, firstLineEnd).trim() : '';
      const code = firstLineEnd !== -1 ? block.slice(firstLineEnd + 1, -3) : block.slice(3, -3);

      return (
        <div key={bIdx} className="my-2.5 rounded-xl overflow-hidden border border-zinc-800 bg-[#0d0e12] font-mono text-xs">
          <div className="px-3 py-1.5 bg-zinc-900/80 border-b border-zinc-800 flex items-center justify-between text-[11px] text-zinc-400">
            <span className="text-zinc-500">{lang || 'terminal'}</span>
            <button
              type="button"
              data-testid={`admin-secret-code-copy-${bIdx}-btn`}
              onClick={() => navigator.clipboard.writeText(code)}
              className="text-zinc-500 hover:text-white transition-colors cursor-pointer"
            >
              <Copy className="w-3 h-3" />
            </button>
          </div>
          <pre className="p-3 overflow-x-auto text-zinc-200 leading-relaxed whitespace-pre font-mono text-[11px]">
            <code>{code}</code>
          </pre>
        </div>
      );
    }

    const lines = block.split('\n');
    return (
      <div key={bIdx} className="space-y-1.5">
        {lines.map((line, lIdx) => {
          const trimmed = line.trim();
          if (!trimmed) return <div key={lIdx} className="h-1.5" />;

          if (trimmed.startsWith('### ')) {
            return (
              <h3 key={lIdx} className="text-[13px] font-bold text-white mt-2.5 mb-1">
                {renderInlineMarkdown(trimmed.slice(4))}
              </h3>
            );
          }
          if (trimmed.startsWith('## ')) {
            return (
              <h2 key={lIdx} className="text-sm font-bold text-white mt-3 mb-1.5">
                {renderInlineMarkdown(trimmed.slice(3))}
              </h2>
            );
          }
          if (trimmed.startsWith('# ')) {
            return (
              <h1 key={lIdx} className="text-base font-bold text-white mt-3.5 mb-2">
                {renderInlineMarkdown(trimmed.slice(2))}
              </h1>
            );
          }
          if (trimmed === '---' || trimmed === '***') {
            return <hr key={lIdx} className="border-zinc-800/80 my-2" />;
          }
          if (trimmed.startsWith('* ') || trimmed.startsWith('- ')) {
            return (
              <div key={lIdx} className="flex items-start gap-2 pl-1.5 text-zinc-200">
                <span className="text-zinc-500 font-bold mt-0.5 text-[11px]">•</span>
                <span className="flex-1 leading-relaxed">{renderInlineMarkdown(trimmed.slice(2))}</span>
              </div>
            );
          }

          return (
            <p key={lIdx} className="leading-relaxed text-zinc-200">
              {renderInlineMarkdown(line)}
            </p>
          );
        })}
      </div>
    );
  });
};
