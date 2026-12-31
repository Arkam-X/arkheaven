import { memo } from "react";
import ReactMarkdown from "react-markdown";

const ALLOWED = ["p", "strong", "em", "ul", "ol", "li", "a"];

/**
 * Shows a reply. The text comes from an AI that has read other people's web pages, so only
 * simple formatting is allowed: HTML appears as plain text, and images are left out.
 */
export const Markdown = memo(function Markdown({ text }: { text: string }) {
  return (
    <div className="space-y-2">
      <ReactMarkdown
        allowedElements={ALLOWED}
        unwrapDisallowed
        components={{
          p: ({ children }) => <p className="whitespace-pre-line">{children}</p>,
          ul: ({ children }) => <ul className="list-disc pl-5">{children}</ul>,
          ol: ({ children, start }) => (
            <ol start={start} className="list-decimal pl-5">
              {children}
            </ol>
          ),
          a: ({ children, href }) =>
            /^(https?|mailto):/i.test(href ?? "") ? (
              <a href={href} target="_blank" rel="noopener noreferrer nofollow" className="underline">
                {children}
              </a>
            ) : (
              children
            ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
});
