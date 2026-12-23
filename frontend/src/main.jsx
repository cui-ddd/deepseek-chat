import React from 'react'
import ReactDOM from 'react-dom/client'
import PromptApp from './PromptApp'
import 'highlight.js/styles/github-dark.css'
import './styles.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <PromptApp />
  </React.StrictMode>,
)
