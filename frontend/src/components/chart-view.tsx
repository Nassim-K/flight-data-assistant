import { useEffect, useRef } from 'react'

// Draws a complete Vega-Lite spec (data included). The library is loaded on first use: it is large.
export function ChartView({ spec }: { spec: Record<string, unknown> }) {
  const container = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let view: { finalize: () => void } | undefined
    let cancelled = false
    const dark = document.documentElement.classList.contains('dark')
    // Layered/simple charts can use the full width; other shapes keep their own size.
    const fits = 'mark' in spec || 'layer' in spec
    const sized = fits ? { ...spec, width: 'container', autosize: { type: 'fit', contains: 'padding' } } : spec
    import('vega-embed').then(async ({ default: embed }) => {
      if (cancelled || !container.current) return
      const result = await embed(container.current, sized as never, {
        actions: false,
        theme: dark ? 'dark' : undefined,
        config: { background: 'transparent' }, // the page background shows through
      })
      if (cancelled) result.finalize()
      else view = result
    })
    return () => {
      cancelled = true
      view?.finalize()
    }
  }, [spec])

  return <div className="w-full overflow-hidden rounded-xl border p-3">
      <div ref={container} className="w-full" />
    </div>
}
