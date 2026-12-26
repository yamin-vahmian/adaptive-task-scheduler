const assert = require('node:assert/strict')
const {readFileSync} = require('node:fs')
const {test} = require('node:test')
const {setImmediate} = require('node:timers/promises')
const vm = require('node:vm')

const source = readFileSync('scheduler/static/app.js', 'utf8')

function dashboard() {
  const elements = {}
  const pending = new Map()
  const document = {getElementById: id => elements[id] ??= {}}
  const response = data => ({ok: true, json: async () => data})

  async function fetch(path, options) {
    if (path === '/demo') return response({tasks: [], workers: []})
    if (path === '/runs') return response([])
    if (path === '/compare') {
      const {run_id} = JSON.parse(options.body)
      return new Promise(resolve => pending.set(run_id, span => resolve(response([
        {policy: 'fcfs', makespan: span, completed: 1, miss_rate: 0}
      ]))))
    }
    return response({
      id: path.slice(6), policy: 'fcfs', state: 'finished', tasks: [],
      attempts: [], workers: [], metrics: {}
    })
  }

  const context = {document, fetch, clearTimeout}
  vm.runInNewContext(source, context)
  const select = value => elements.history.onchange({target: {value}})
  return {elements, pending, select, render: context.render}
}

test('switching history clears comparisons and ignores late run and demo responses', async () => {
  const {elements, pending, select} = dashboard()
  await setImmediate()
  const first = select('first')
  const second = select('second')
  pending.get('second')(2)
  await second
  assert.match(elements.compare.innerHTML, /2\.00/)
  const third = select('third')
  assert.equal(elements.compare.innerHTML, '')
  pending.get('third')(3)
  await third
  pending.get('first')(1)
  pending.get(undefined)(4)
  await first
  await setImmediate()
  assert.match(elements.compare.innerHTML, /3\.00/)
  assert.match(elements.subtitle.textContent, /third/)
})

test('active and historical rows prefer exact decimal results with numeric fallback', () => {
  const {elements, render} = dashboard()
  for (const state of ['active', 'finished']) {
    for (const exact of ['41641659171333666500', '41666654166667500000']) {
      render({
        state, metrics: {}, workers: [],
        tasks: [{id: 'a', parents: [], deadline: 1}, {id: 'b', parents: [], deadline: 1}],
        attempts: [
          {task: 'a', result: Number(exact), result_decimal: exact},
          {task: 'b', result: 42}
        ]
      })
      assert.ok(elements.tasks.innerHTML.includes('>' + exact + '<'))
      assert.match(elements.tasks.innerHTML, />42</)
    }
  }
})
