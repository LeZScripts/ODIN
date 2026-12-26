import test from 'node:test'
import assert from 'node:assert/strict'
import {mkdtemp, readFile, rm} from 'node:fs/promises'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
import React from 'react'
import {renderToStaticMarkup} from 'react-dom/server'
import {build} from 'vite'

const directory = process.env.ODIN_TEST_OUTPUT
test('renders saved FastAPI responses in the dashboard', {
  skip: directory ? false : 'Use ./verify.sh to generate the API responses'
}, async t => {
  const [done, failed] = JSON.parse(await readFile(resolve(directory, 'runs.json'), 'utf8'))
  const outDir = await mkdtemp(resolve('.odin-render-'))
  t.after(() => rm(outDir, {recursive:true, force:true}))
  await build({configFile:false, logLevel:'error', build:{
    ssr:'src/main.jsx', outDir, rollupOptions:{output:{entryFileNames:'results.mjs'}}
  }})
  const {Results} = await import(pathToFileURL(resolve(outDir, 'results.mjs')))
  const render = run => renderToStaticMarkup(React.createElement(Results, {run}))
  const html = render(done)
  for(const label of ['Final response', 'Revision 1', 'Approved', 'Revised choice',
                      'Updated code', 'href="https://example.org/docs"', 'Open reference 1']){
    assert.ok(html.includes(label), label)
  }
  assert.doesNotMatch(html, /Old code|Original choice|Partial draft/)
  const partial = render(failed)
  assert.match(partial, /Partial draft/)
  assert.match(partial, /Explain the choice/)
  assert.match(partial, /Earlier evidence/)
  assert.doesNotMatch(partial, /Final response|sensitive/)
})
