// Keep numbers local to one response. Search rank is not a citation ID.
const token = /^```[^\n]*\n[\s\S]*?(?:^```[^\n]*|(?![\s\S]))|`[^`\n]*`|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)|<(https?:\/\/[^\s>]+)>|(https?:\/\/[^\s<>"|`]+)|(?:【(\d+)】|\[(\d+)\])/gm
const definition = /^\s*(?:[-*]\s+)?(?:\[(\d+)\]|【(\d+)】|([0-9]+)[.)])[:\s]+(.*)$/
const numberOf = label => /^\d+$/.test(label) ? Number(label) : null

export function citations(text) {
  const [main, ...tail] = text.split('\n### Search results consulted\n')
  const [body,...review] = main.split('**Unresolved review findings**')
  const byId = new Map(), byUrl = new Map(), reserved = new Set(), missing = new Set()
  const lines = body.split('\n')
  const definitions=new Map(), titles=new Map(), headings=[]
  let inRefs = false, code = false
  const bind = (id,url) => {
    reserved.add(id)
    byId.set(id,byId.has(id) && byId.get(id)!==url ? null : url)
  }
  // Read explicit definitions first, including references following the claims.
  for (const [index,line] of lines.entries()) {
    if(line.startsWith('```'))code=!code
    if(code)continue
    if(/^#{1,6} /.test(line))inRefs=/^#+\s+(references|sources|citations)\b/i.test(line)
    if(inRefs && /^#+\s+(references|sources|citations)[:\s]*$/i.test(line))headings.push(index)
    const def=line.match(definition)
    if(def && (inRefs || /^\[\d+\]:/.test(line) || /^<?https?:/.test(def[4]))){
      const url=def[4].match(/https?:\/\/[^\s<>|]+/)?.[0]?.replace(/[).,;]+$/,'')
      if(url){
        const id=Number(def[1]||def[2]||def[3])
        bind(id,url)
        definitions.set(index,id)
        const title=def[4].split(url)[0].replace(/[<([\s:–—-]+$/,'').replace(/^\[|\]$/g,'')
        if(title)titles.set(id,title)
      }
    }
  }
  for(const [,label,url,,,wide,plain] of body.matchAll(token)){
    if(numberOf(label))bind(Number(label),url)
    if(wide||plain)reserved.add(Number(wide||plain))
  }
  for(const [id,url] of byId)if(url)byUrl.set(url,id)
  let next=1
  for(const [index,id] of definitions)if(byId.get(id))lines[index]=''
  for(const index of headings){
    if(!lines.slice(index+1).join('\n').split(/^#+ /m)[0].trim())lines[index]=''
  }
  const rendered=lines.join('\n').replace(token,(whole,label,link,angle,bare,wide,plain)=>{
    if(whole.startsWith('`'))return whole
    if(wide||plain){
      const id=Number(wide||plain)
      if(byId.get(id))return `[${id}](${byId.get(id)})`
      if(wide || byId.has(id) || tail.length)missing.add(id)
      return whole
    }
    const url=link||angle||bare.replace(/[.,;:!?\])]+$/,'')
    if(!url)return whole
    let id=numberOf(label)||byUrl.get(url)
    if(!id){
      while(reserved.has(next))next++
      id=next++
      byUrl.set(url,id)
      byId.set(id,url)
    }
    const prefix=label&&!numberOf(label)?whole+' ':''
    return prefix+`[${id}](${url})`+(bare?bare.slice(url.length):'')
  })
  const parts=[rendered.trimEnd()]
  if(review.length)parts.push('**Unresolved review findings**'+review.join('**Unresolved review findings**'))
  if(missing.size)parts.push('**No matching source URL for** '+[...missing].map(n=>'['+n+']').join(', '))
  const refs=[...byId].filter(([,url])=>url).sort(([a],[b])=>a-b)
  if(refs.length)parts.push('### References\n'+refs.map(([n,url])=>`[${n}](${url}) ${titles.has(n)?titles.get(n)+' — ':''}<${url}>`).join('\n'))
  const other=tail.join('\n').split('\n').filter(line=>line.trim()&&!byUrl.has(line.match(/<([^>]+)>/)?.[1]))
  if(other.length)parts.push('### Search results consulted\n'+other.join('\n'))
  return parts.join('\n\n')
}
