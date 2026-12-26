import test from 'node:test'
import assert from 'node:assert/strict'
import {citations} from '../src/citations.mjs'

test('preserves explicit reference numbers and titles in one bibliography',()=>{
  const answer=citations('| Claim 【7】 | [2] |\n### References\n2. Paper <https://b.org>\n7. Study https://a.org')
  assert.ok(answer.includes('| Claim [7](https://a.org) | [2](https://b.org) |'))
  assert.equal(answer.match(/### References/g).length,1)
  assert.ok(answer.includes('[7](https://a.org) Study — <https://a.org>'))
})
test('reuses numbers, keeps code and separates unused search results',()=>{
  const code='```py\nprint("https://code.org")\n```'
  const answer=citations('https://a.org. <https://a.org>\n'+code+'\n### Search results consulted\n- <https://a.org>\n- <https://other.org>')
  assert.ok(answer.startsWith('[1](https://a.org). [1](https://a.org)'))
  assert.ok(answer.includes(code))
  assert.equal(answer.match(/<https:\/\/a.org>/g).length,1)
  assert.ok(answer.endsWith('consulted\n- <https://other.org>'))
})
test('never assigns a placeholder to a search result by position',()=>{
  const answer=citations('Claim 【1】\n### Search results consulted\n- <https://a.org>')
  assert.ok(answer.includes('No matching source URL'))
  assert.ok(!answer.includes('[1](https://a.org)'))
})
