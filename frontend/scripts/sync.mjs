// Copies the Python engine and the sample file next to the site so the browser can fetch them.
// Runs automatically before `npm run dev` and `npm run build`. The copies are git-ignored:
// the single source of truth stays in ../pipeline.
import { createHash } from 'node:crypto'
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const root = join(here, '..', '..')
const pub = join(here, '..', 'public')
const MODULES = ['profiling', 'generic_clean', 'dashboard', 'ask', 'engine']

mkdirSync(join(pub, 'py'), { recursive: true })
mkdirSync(join(pub, 'sample'), { recursive: true })
const hash = createHash('sha256')
for (const name of MODULES) {
  const from = join(root, 'pipeline', `${name}.py`)
  hash.update(readFileSync(from))
  copyFileSync(from, join(pub, 'py', `${name}.py`))
}
writeFileSync(join(pub, 'py', 'manifest.json'), JSON.stringify({ modules: MODULES, version: hash.digest('hex').slice(0, 12) }))
copyFileSync(join(root, 'sample-data', 'dirty_cafe_sales.csv'), join(pub, 'sample', 'dirty_cafe_sales.csv'))
console.log(`synced ${MODULES.length} Python modules and the sample file`)
