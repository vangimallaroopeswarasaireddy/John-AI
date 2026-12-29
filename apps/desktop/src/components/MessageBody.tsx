import { Fragment, useState } from 'react';
import { Check, Copy } from 'lucide-react';

interface MessageBodyProps {
  content: string;
}

function CodeBlock({ language, code }: { language: string; code: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard?.writeText(code).catch(() => {});
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="my-2 overflow-hidden rounded-lg border border-slate-700/70 bg-slate-950/90">
      <div className="flex items-center justify-between border-b border-slate-800/90 bg-slate-900/70 px-3 py-1.5">
        <span className="font-mono text-[10px] font-medium text-slate-400">
          {language || 'code'}
        </span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-[10px] text-slate-400 transition hover:bg-slate-800 hover:text-slate-100"
        >
          {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre className="overflow-x-auto p-3 font-mono text-[12px] leading-relaxed text-slate-200">
        <code>{code}</code>
      </pre>
    </div>
  );
}

function renderInline(text: string): React.ReactNode[] {
  // Safe tokenizer for inline `code`, **bold**, and *italic* without dangerouslySetInnerHTML
  const tokens = text.split(/(`[^`]+`|\*\*[^*]+\*\*|\*[^*\n]+\*)/g);
  return tokens.map((tok, idx) => {
    if (tok.startsWith('`') && tok.endsWith('`') && tok.length > 2) {
      return (
        <code
          key={idx}
          className="rounded bg-slate-800/90 px-1.5 py-0.5 font-mono text-[0.88em] text-sky-200"
        >
          {tok.slice(1, -1)}
        </code>
      );
    }
    if (tok.startsWith('**') && tok.endsWith('**') && tok.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-white">
          {tok.slice(2, -2)}
        </strong>
      );
    }
    if (tok.startsWith('*') && tok.endsWith('*') && tok.length > 2) {
      return (
        <em key={idx} className="italic text-slate-300">
          {tok.slice(1, -1)}
        </em>
      );
    }
    return <Fragment key={idx}>{tok}</Fragment>;
  });
}

function renderTextSegment(segment: string, keyPrefix: string) {
  const lines = segment.split('\n');
  const blocks: React.ReactNode[] = [];
  let listItems: { ordered: boolean; text: string }[] = [];

  const flushList = (idx: number) => {
    if (listItems.length === 0) return;
    const isOrdered = listItems[0].ordered;
    const Tag = isOrdered ? 'ol' : 'ul';
    blocks.push(
      <Tag
        key={`${keyPrefix}-list-${idx}`}
        className={`my-1.5 space-y-1 pl-5 ${isOrdered ? 'list-decimal' : 'list-disc'} marker:text-slate-500`}
      >
        {listItems.map((item, i) => (
          <li key={i} className="leading-relaxed">
            {renderInline(item.text)}
          </li>
        ))}
      </Tag>
    );
    listItems = [];
  };

  lines.forEach((rawLine, i) => {
    const trimmed = rawLine.trim();
    const bulletMatch = trimmed.match(/^(?:[-•*])\s+(.*)$/);
    const numMatch = trimmed.match(/^\d+\.\s+(.*)$/);
    const headingMatch = trimmed.match(/^(#{1,3})\s+(.*)$/);

    if (bulletMatch) {
      if (listItems.length > 0 && listItems[0].ordered) flushList(i);
      listItems.push({ ordered: false, text: bulletMatch[1] });
    } else if (numMatch) {
      if (listItems.length > 0 && !listItems[0].ordered) flushList(i);
      listItems.push({ ordered: true, text: numMatch[1] });
    } else {
      flushList(i);
      if (!trimmed) {
        blocks.push(<div key={`${keyPrefix}-sp-${i}`} className="h-1.5" />);
      } else if (headingMatch) {
        blocks.push(
          <div
            key={`${keyPrefix}-h-${i}`}
            className="mt-2 mb-1 font-semibold tracking-tight text-white"
          >
            {renderInline(headingMatch[2])}
          </div>
        );
      } else {
        blocks.push(
          <p key={`${keyPrefix}-p-${i}`} className="leading-relaxed">
            {renderInline(rawLine)}
          </p>
        );
      }
    }
  });
  flushList(lines.length);
  return blocks;
}

export function MessageBody({ content }: MessageBodyProps) {
  const parts: React.ReactNode[] = [];
  const fenceRegex = /```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let blockIdx = 0;

  while ((match = fenceRegex.exec(content)) !== null) {
    if (match.index > lastIndex) {
      parts.push(...renderTextSegment(content.slice(lastIndex, match.index), `t${blockIdx}`));
    }
    parts.push(<CodeBlock key={`c${blockIdx}`} language={match[1]} code={match[2].replace(/\n$/, '')} />);
    lastIndex = fenceRegex.lastIndex;
    blockIdx += 1;
  }

  if (lastIndex < content.length) {
    parts.push(...renderTextSegment(content.slice(lastIndex), `t${blockIdx}`));
  }

  return <div className="space-y-0.5 break-words">{parts}</div>;
}
