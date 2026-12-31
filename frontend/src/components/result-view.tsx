import { ChartView } from '@/components/chart-view'
import { CodeBlock, CodeBlockContent, CodeBlockCopyButton, CodeBlockHeader, CodeBlockTitle, CodeBlockActions } from '@/components/ui/code-block'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import type { Part } from '@/lib/api'

const MAX_TABLE_ROWS = 100

function ResultTable({ part }: { part: Part }) {
  const rows = part.rows.slice(0, MAX_TABLE_ROWS)
  return (
    <div className="rounded-xl border">
      <Table>
        <TableHeader>
          <TableRow>
            {part.columns.map((c) => (
              <TableHead key={c}>{c}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row, i) => (
            <TableRow key={i}>
              {row.map((value, j) => (
                <TableCell key={j}>{String(value ?? '')}</TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {part.rows.length > MAX_TABLE_ROWS && (
        <p className="border-t px-3 py-2 text-xs text-muted-foreground">
          Showing {MAX_TABLE_ROWS} of {part.rows.length} rows.
        </p>
      )}
    </div>
  )
}

// What one answered question shows below the written answer: chart or table, then the SQL that produced it.
// The SQL lives in the trace panel; it is shown here only for chats stored without a trace.
export function ResultView({ part, showSql = true }: { part: Part; showSql?: boolean }) {
  if (part.error) return null
  return (
    <div className="flex flex-col gap-3">
      {part.format === 'chart' && part.chart_spec && <ChartView spec={part.chart_spec} />}
      {part.format === 'table' && part.rows.length > 0 && <ResultTable part={part} />}
      {showSql && <SqlBlock part={part} />}
    </div>
  )
}

export function SqlBlock({ part }: { part: Part }) {
  return (
      <details className="text-sm text-muted-foreground">
        <summary className="cursor-pointer select-none">SQL{part.entities.length ? ` · ${part.entities.join(', ')}` : ''}</summary>
        <CodeBlock className="mt-2">
          <CodeBlockHeader>
            <CodeBlockTitle>sql</CodeBlockTitle>
            <CodeBlockActions>
              <CodeBlockCopyButton value={part.sql} />
            </CodeBlockActions>
          </CodeBlockHeader>
          <CodeBlockContent>{part.sql}</CodeBlockContent>
        </CodeBlock>
      </details>
  )
}
