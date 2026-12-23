import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'

/**
 * 流式 markdown 渲染。
 * 关键点：模型输出是逐 token 到达的，`**加粗`、```代码块 这类结构在流式过程中必然
 * 处于「未闭合」状态。若直接交给解析器，会出现半截符号闪烁。这里做两层处理：
 *  1. 补齐未闭合的代码围栏，避免整段内容被错误吞进代码块；
 *  2. 对末尾未闭合的行内标记做安全截断，等闭合字符到达再显示。
 */
function stabilize(md) {
  if (!md) return ''

  // 1) 未闭合的 ``` 围栏 → 补上
  const fences = (md.match(/```/g) || []).length
  let out = md
  if (fences % 2 === 1) out = out + '\n```'

  // 2) 行尾孤立的 ** / ` / ~~ 会导致后面所有文本被误判，先摘掉尾部残缺标记
  out = out.replace(/(\*\*|__|~~|`)$/, '')

  return out
}

export default function MarkdownStream({ text, streaming = false }) {
  return (
    <div className="markdown-body">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight]}
        components={{
          a: ({ node, ...props }) => <a {...props} target="_blank" rel="noopener noreferrer" />,
        }}
      >
        {stabilize(text)}
      </ReactMarkdown>
      {streaming && <span className="caret" aria-hidden="true" />}
    </div>
  )
}
