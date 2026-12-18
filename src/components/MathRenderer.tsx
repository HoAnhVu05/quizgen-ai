import React, { useMemo } from 'react';
import { InlineMath, BlockMath } from 'react-katex';
import { cleanMathForPlainText, normalizeVietnameseLegacyFont, repairLatexControlChars } from '../utils/vietnameseFontUtils';

export interface MathRendererProps {
  content?: string | null;
  className?: string;
  inline?: boolean;
}

export interface MathSegment {
  type: 'text' | 'inline' | 'block';
  value: string;
}

/**
 * Phân tích chuỗi văn bản chứa công thức Toán/Lý thành các phân đoạn:
 * - Block math: $$...$$ hoặc \[...\]
 * - Inline math: $...$ hoặc \(...\)
 * - Văn bản thông thường
 */
export const parseMathSegments = (rawText: string): MathSegment[] => {
  if (!rawText) return [];

  // Regex nhận diện Block Math ($$...$$ hoặc \[...\]) và Inline Math ($...$ hoặc \(...\))
  const mathRegex = /(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\$(?:\\\$|[^\$\n])+\$|\\\([\s\S]+?\\\))/g;
  const segments: MathSegment[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = mathRegex.exec(rawText)) !== null) {
    if (match[0].length === 0) {
      mathRegex.lastIndex += 1;
      continue;
    }
    if (match.index > lastIndex) {
      segments.push({
        type: 'text',
        value: rawText.substring(lastIndex, match.index),
      });
    }

    const token = match[0];
    if (token.startsWith('$$') && token.endsWith('$$')) {
      segments.push({
        type: 'block',
        value: token.slice(2, -2).trim(),
      });
    } else if (token.startsWith('\\[') && token.endsWith('\\]')) {
      segments.push({
        type: 'block',
        value: token.slice(2, -2).trim(),
      });
    } else if (token.startsWith('$') && token.endsWith('$')) {
      const inner = token.slice(1, -1).trim();
      const vnRegex = /[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]/i;
      if (vnRegex.test(inner)) {
        // Phân đoạn bị lỗi do LLM/AI để hở dấu $ bọc cả văn bản tiếng Việt (tránh bị KaTeX ép liền chữ)
        const subRegex = /((?:[a-zA-Z0-9_\^\{\}\(\)]+\s*)?(?:\\neq|\\le|\\ge|\\in|\\notin|=|≠|≤|≥|<|>)\s*(?:[a-zA-Z0-9_\^\{\}\(\)]+)?|\\[a-zA-Z]+(?:\{[^{}]*\}|_[a-zA-Z0-9{}]+|\^[a-zA-Z0-9{}]+)*(?:\s+[a-zA-Z0-9\(\)]+)*)/g;
        let subLast = 0;
        let subMatch: RegExpExecArray | null;
        while ((subMatch = subRegex.exec(inner)) !== null) {
          if (subMatch[0].length === 0) {
            subRegex.lastIndex += 1;
            continue;
          }
          if (subMatch.index > subLast) {
            const prose = inner.substring(subLast, subMatch.index);
            if (prose) {
              segments.push({ type: 'text', value: prose });
            }
          }
          segments.push({ type: 'inline', value: subMatch[0].trim() });
          subLast = subRegex.lastIndex;
        }
        if (subLast < inner.length) {
          const prose = inner.substring(subLast);
          if (prose) {
            segments.push({ type: 'text', value: prose });
          }
        }
      } else {
        segments.push({
          type: 'inline',
          value: inner,
        });
      }
    } else if (token.startsWith('\\(') && token.endsWith('\\)')) {
      segments.push({
        type: 'inline',
        value: token.slice(2, -2).trim(),
      });
    }

    lastIndex = mathRegex.lastIndex;
  }

  if (lastIndex < rawText.length) {
    segments.push({
      type: 'text',
      value: rawText.substring(lastIndex),
    });
  }

  return segments;
};

/**
 * Component hiển thị công thức Toán học, Vật lý và Kỹ thuật chuẩn KaTeX siêu sắc nét:
 * - Tự động tách text và công thức $...$ / $$...$$
 * - Chống tràn layout với thanh cuộn mượt cho công thức dài
 * - Xử lý fallback an toàn nếu cú pháp LaTeX bị lỗi
 */
/**
 * Làm sạch các lệnh LaTeX không chuẩn do OCR công thức sinh ra (vd: \boldmath, \\frac, \partialC)
 * trước khi đưa vào KaTeX để tránh báo lỗi chữ đỏ hàng loạt.
 */
export const sanitizeLatexForKatex = (expr: string): string => {
  if (!expr) return '';
  let out = repairLatexControlChars(expr).trim();
  out = out.replace(/(?<!\\)\\\\(?=(?:frac|dfrac|tfrac|sqrt|sum|int|lim|prod|left|right|mathrm|mathbf)\b)/g, '\\');
  out = out.replace(
    /\\(partial|nabla|Delta|Sigma|Omega|Gamma|Theta|Lambda|Phi|Psi|alpha|beta|gamma|delta|epsilon|lambda|mu|pi|rho|sigma|tau|phi|omega|times|cdot|div|pm|leq|geq|neq|approx|to|rightarrow|leftrightarrow)([A-Za-z])/g,
    '\\$1 $2'
  );
  out = out.replace(/\\boldmath\s*\{/g, '\\mathbf{');
  out = out.replace(/\\boldmath\b/g, '');
  out = out.replace(/\\bm\s*\{/g, '\\boldsymbol{');
  out = out.replace(/\\bm\b/g, '\\boldsymbol');
  out = out.replace(/\{\s*\\bf\b([^}]*)\}/g, '\\mathbf{$1}');
  return out.replace(/[ \t]{2,}/g, ' ').trim();
};

const BARE_LATEX_CMD_REGEX =
  /\\(?:frac|dfrac|tfrac|sqrt|sum|prod|int|oint|lim|infty|alpha|beta|gamma|delta|Delta|theta|lambda|mu|pi|sigma|phi|omega|Omega|le|leq|ge|geq|neq|approx|equiv|pm|mp|times|div|cdot|in|notin|subset|subseteq|cup|cap|vec|overrightarrow|hat|bar|overline|underline|sin|cos|tan|cot|log|ln|text|mathrm|mathbb)\b/;

const hasMathSyntax = (text: string): boolean =>
  text.includes('$') ||
  text.includes('\\(') ||
  text.includes('\\[') ||
  BARE_LATEX_CMD_REGEX.test(text);

const wrapBareLatexCommands = (text: string): string => {
  if (text.includes('$') || text.includes('\\(') || text.includes('\\[')) return text;
  // Wrap contiguous bare LaTeX expressions like \frac{1}{2}, \sqrt{x+1}, \alpha, \le into $...$
  return text.replace(
    /(\\(?:frac|dfrac|tfrac|sqrt|sum|prod|int|oint|lim|vec|overrightarrow|hat|bar|overline|underline|text|mathrm|mathbb)(?:\{[^{}]*(?:\{[^{}]*\}[^{}]*)?\})*(?:_[a-zA-Z0-9{}]+|\^[a-zA-Z0-9{}]+)*|\\(?:infty|alpha|beta|gamma|delta|Delta|theta|lambda|mu|pi|sigma|phi|omega|Omega|le|leq|ge|geq|neq|approx|equiv|pm|mp|times|div|cdot|in|notin|subset|subseteq|cup|cap|sin|cos|tan|cot|log|ln)\b(?:_[a-zA-Z0-9{}]+|\^[a-zA-Z0-9{}]+)*)/g,
    (m) => `$${m}$`
  );
};

export const MathRenderer: React.FC<MathRendererProps> = ({
  content,
  className = '',
  inline = false,
}) => {
  const normalizedContent = useMemo(() => {
    if (!content) return '';
    const cleaned = repairLatexControlChars(normalizeVietnameseLegacyFont(content));
    return wrapBareLatexCommands(cleaned);
  }, [content]);

  const segments = useMemo(() => {
    if (!normalizedContent) return [];
    if (!hasMathSyntax(normalizedContent)) {
      return [{ type: 'text' as const, value: normalizedContent }];
    }
    return parseMathSegments(normalizedContent);
  }, [normalizedContent]);

  if (!normalizedContent) return null;

  // Fast-path: Nếu chuỗi không chứa dấu công thức, render text thuần để đạt hiệu năng tối đa
  if (!hasMathSyntax(normalizedContent)) {
    return <span className={className}>{normalizedContent}</span>;
  }

  const renderedContent = segments.map((seg, idx) => {
    if (seg.type === 'text') {
      return <React.Fragment key={idx}>{seg.value}</React.Fragment>;
    }

    if (seg.type === 'block') {
      const katexExpr = sanitizeLatexForKatex(seg.value);
      return (
        <span
          key={idx}
          className="block my-2 overflow-x-auto overflow-y-hidden max-w-full text-center py-1 math-block-scroll"
        >
          <BlockMath
            math={katexExpr}
            renderError={(error: any) => (
              <span
                className="text-slate-700 font-mono text-xs px-2 py-1 bg-slate-50 rounded-lg border border-slate-200 inline-block max-w-full overflow-x-auto"
                title={error?.message || seg.value}
              >
                {cleanMathForPlainText(`$$${katexExpr}$$`) || katexExpr}
              </span>
            )}
          />
        </span>
      );
    }

    // Inline math: căn chỉnh line-height và lề sắc nét với văn bản tiếng Việt
    const katexInlineExpr = sanitizeLatexForKatex(seg.value);
    return (
      <span key={idx} className="inline-math-wrapper mx-0.5 inline-block align-baseline">
        <InlineMath
          math={katexInlineExpr}
          renderError={(error: any) => (
            <span
              className="text-slate-700 font-mono text-xs px-1 py-0.5 bg-slate-50 rounded border border-slate-200"
              title={error?.message || seg.value}
            >
              {cleanMathForPlainText(`$${katexInlineExpr}$`) || katexInlineExpr}
            </span>
          )}
        />
      </span>
    );
  });

  return (
    <span className={`math-renderer select-text ${inline ? 'inline' : 'inline-block'} ${className}`}>
      {renderedContent}
    </span>
  );
};

export default MathRenderer;
