import { useState } from 'react'
import MarkdownStream from './MarkdownStream'

/** 深度思考折叠区：思考过程中展开，结束后可折叠。 */
export default function ThinkingBlock({ text, streaming, seconds }) {
  const [open, setOpen] = useState(true)

  if (!text) return null

  return (
    <div className={`thinking ${streaming ? 'thinking-live' : ''}`}>
      <button className="thinking-header" onClick={() => setOpen((v) => !v)}>
        <span className="thinking-icon">{streaming ? '◐' : '✓'}</span>
        <span>{streaming ? '深度思考中…' : `已深度思考${seconds ? `（用时 ${seconds} 秒）` : ''}`}</span>
        <span className="thinking-chevron">{open ? '▴' : '▾'}</span>
      </button>
      {open && (
        <div className="thinking-body">
          <MarkdownStream text={text} streaming={streaming} />
        </div>
      )}
    </div>
  )
}
