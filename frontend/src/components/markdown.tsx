import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

// Answers may contain bold text, lists and code. Plain elements get light styling (no typography plugin needed).
export function Markdown({ children }: { children: string }) {
  return (
    <div className="flex flex-col gap-3 leading-relaxed">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          p: (props) => <p {...props} />,
          ul: (props) => <ul className="list-disc space-y-1 pl-5" {...props} />,
          ol: (props) => <ol className="list-decimal space-y-1 pl-5" {...props} />,
          strong: (props) => <strong className="font-semibold" {...props} />,
          code: (props) => <code className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]" {...props} />,
          a: (props) => <a className="underline underline-offset-2" target="_blank" rel="noreferrer" {...props} />,
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  )
}
