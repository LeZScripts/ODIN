import React from 'react'

// Render a small Markdown subset as React text. Never inject model HTML.
function inline(text) {
  return text.split(/(\x60[^\x60]+\x60|\*\*[^*]+\*\*|\[[^\]]+\]\(https?:\/\/[^\s)]+\)|<https?:\/\/[^>]+>)/g)
    .map((token, i) => {
      if (!(i % 2)) return token
      if (token.startsWith('*')) return <strong key={i}>{inline(token.slice(2,-2))}</strong>
      if (token.charCodeAt(0) === 96) return <code key={i}>{token.slice(1,-1)}</code>
      const [label, url] = token.slice(1,-1).split('](')
      const href = url || label
      if(url && /^\d+$/.test(label))return <a key={i} className="citation" href={url} title={url} aria-label={'Open reference '+label} target="_blank" rel="noreferrer">[{label}]</a>
      return /^https?:\/\//.test(href) ? <a key={i} href={href} target="_blank" rel="noreferrer">{label}</a> : token
    })
}

const cells=line=>line.trim().replace(/^\||\|$/g,'').split('|').map(c=>c.trim())
const listItem=/^\s*([-*+]|\d+\.)\s+(.+)/
function blocks(part){
  const lines=part.trim().split(/\r?\n/)
  const nodes=[]
  for(let i=0;i<lines.length;){
    const line=lines[i++],heading=line.match(/^#{1,6}\s+(.+)/)
    if(!line.trim())continue
    if(heading){
      nodes.push(<h3 key={i}>{inline(heading[1])}</h3>)
    }else if(line.includes('|') && lines[i]?.includes('|') && cells(lines[i]).every(c=>/^:?-{3,}:?$/.test(c))){
      i++
      const rows=[]
      while(lines[i]?.includes('|'))rows.push(cells(lines[i++]))
      nodes.push(<div className="table" key={i}><table>
        <thead><tr>{cells(line).map((c,j)=><th key={j}>{inline(c)}</th>)}</tr></thead>
        <tbody>{rows.map((row,k)=><tr key={k}>{row.map((c,j)=><td key={j}>{inline(c)}</td>)}</tr>)}</tbody>
      </table></div>)
    }else if(listItem.test(line)){
      const Tag=/^\s*\d/.test(line)?'ol':'ul'
      const items=[line]
      while(lines[i] && listItem.test(lines[i]) && (/^\s*\d/.test(lines[i])===(Tag==='ol')))items.push(lines[i++])
      nodes.push(<Tag key={i}>{items.map((item,j)=><li key={j}>{inline(item.match(listItem)[2])}</li>)}</Tag>)
    }else nodes.push(<p key={i}>{inline(line)}</p>)
  }
  return nodes
}

export default function Markdown({text}){
  return <div className="markdown">{text.split(/^\x60{3}[^\n]*\n?/gm).map((part,i)=>
    i%2?<pre key={i}><code>{part}</code></pre>:<section key={i}>{blocks(part)}</section>
  )}</div>
}
