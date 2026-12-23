/** 联网搜索来源卡片：展示检索词与结果，点击可跳转。 */
export default function Sources({ queries, sources }) {
  if (!sources?.length) return null
  return (
    <div className="sources">
      <div className="sources-title">
        <span className="src-icon">🌐</span>
        已搜索 {queries?.length ? `“${queries[0]}”` : ''} · {sources.length} 个结果
      </div>
      <div className="sources-list">
        {sources.map((s, i) => (
          <a key={s.url + i} className="source-card" href={s.url} target="_blank" rel="noreferrer">
            <span className="source-index">{i + 1}</span>
            <span className="source-text">
              <span className="source-title">{s.title || s.url}</span>
              {s.site_name && <span className="source-site">{s.site_name}</span>}
            </span>
          </a>
        ))}
      </div>
    </div>
  )
}
