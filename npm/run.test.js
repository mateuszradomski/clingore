import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ClingoreError } from './index.js'
import { run, solve } from './run.js'

/** More pigeons than holes, which takes this solver far longer than any test. */
const ENDLESS = '1 {in(P, H) : H = 1..12} 1 :- P = 1..13. :- in(P, H), in(Q, H), P < Q.'

test('finds answers', () => {
  const answers = [{ atoms: ['b'], costs: [] }]
  assert.deepEqual(solve('1 {a; b} 1. :- a.', { arguments: ['0'] }), { isSatisfiable: true, isComplete: true, answers, messages: '' })
  const none = solve('a. :- a.')
  assert.deepEqual([none.isSatisfiable, none.isComplete, none.answers], [false, true, []])
  const one = solve('{a}.')
  assert.deepEqual([one.isSatisfiable, one.isComplete, one.answers.length], [true, false, 1])
  assert.deepEqual(solve('a("żółć 🎉").').answers[0].atoms, ['a("żółć 🎉")'])
})

test('finds the best answer last', () => {
  const { isComplete, answers } = solve('1 {a(1..3)}. #minimize {4 - X, X : a(X)}.')
  assert.equal(isComplete, true)
  assert.deepEqual(answers.at(-1), { atoms: ['a(3)'], costs: [1] })
})

test('takes arguments and files', () => {
  const files = { 'data/n.lp': '#include "more.lp". a(1..n).', 'data/more.lp': new TextEncoder().encode('b.') }
  const { answers } = solve('#include "data/n.lp".', { arguments: ['-c', 'n=2'], files })
  assert.deepEqual(answers[0].atoms.sort(), ['a(1)', 'a(2)', 'b'])
  const printed = run(['x.lp', '--verbose=0'], { files: { 'x.lp': 'a.' } })
  assert.deepEqual(printed, { exitStatus: 30, output: 'a\nSATISFIABLE\n', messages: '' })
})

test('finds all answers', () => {
  const { answers } = solve('{a; b}.', { arguments: ['0'] })
  const texts = answers.map(({ atoms }) => atoms.sort().join(' '))
  assert.deepEqual(texts.sort(), ['', 'a', 'a b', 'b'])
})

test('includes a file once, whatever path leads to it', () => {
  const files = { 'data/a.lp': '#include "../data/b.lp". #include "./b.lp".', 'data/b.lp': 'b.' }
  const { answers, messages } = solve('#include "./data/a.lp".', { files })
  assert.deepEqual(answers[0].atoms, ['b'])
  assert.match(messages, /file was read already/)
  assert.throws(() => solve('#include "toString".', { files }), ClingoreError)
})

test('writes ground programs', () => {
  const { output } = run(['--mode=gringo', '--text'], { input: 'a(1..2).' })
  assert.deepEqual(output.trimEnd().split('\n').sort(), ['a(1).', 'a(2).'])
})

test('solves step by step', () => {
  const source = '#include <incmode>. #program check(t). :- query(t), t < 3. a(t) :- query(t). #show a/1.'
  const { isSatisfiable, answers } = solve(source)
  assert.deepEqual([isSatisfiable, answers.at(-1).atoms], [true, ['a(3)']])
})

test('says what is wrong', () => {
  const refused = (text) => (error) => error instanceof ClingoreError && error.message.includes(text)
  assert.throws(() => solve('a :- '), refused('<stdin>:1:6 parse'))
  assert.throws(() => solve('#include "x.lp".'), refused('file could not be opened'))
  assert.throws(() => solve('a.', { arguments: ['--no-such-option'] }), refused('no-such-option'))
  assert.throws(() => solve('a.', { arguments: ['--help'] }), refused('nothing to solve'))
  assert.throws(() => solve('a.', { models: 0 }), refused('there is no option `models`'))
  assert.throws(() => solve(5), TypeError)
  assert.throws(() => run(['a\0b']), TypeError)
  assert.match(solve('a :- b.').messages, /no rule has b\/0 in its head/)
  assert.equal(run(['missing.lp']).exitStatus, 65)
})

test('stops at the time limit', () => {
  const start = performance.now()
  const { isSatisfiable, isComplete, answers } = solve(ENDLESS, { arguments: ['--time-limit=1'] })
  assert.deepEqual([isSatisfiable, isComplete, answers], [null, false, []])
  assert.ok(performance.now() - start < 5000)
})
