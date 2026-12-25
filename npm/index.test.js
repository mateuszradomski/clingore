import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ClingoreError, format, lint } from './index.js'

test('formats, whatever the characters', () => {
  assert.equal(format('a:-b,c.'), 'a :- b, c.\n')
  assert.equal(format(''), '')
  assert.equal(format('a:-b.', { path: '', lineWidth: undefined }), 'a :- b.\n')
  assert.equal(format('a("żółć 🎉"):-b.'), 'a("żółć 🎉") :- b.\n')
  assert.equal(format('a:-b,c.', { lineWidth: 5, indentStyle: 'tab' }), 'a :-\n\tb,\n\tc.\n')
})

test('refuses to format what does not parse', () => {
  assert.throws(
    () => format('a :- X.', { path: 'x.lp' }),
    (error) =>
      error instanceof ClingoreError &&
      error.message.includes('x.lp:1:6 parse') &&
      error.diagnostics.length === 1 &&
      error.diagnostics[0].column === 6,
  )
})

test('lints parts and whole programs', () => {
  const source = 'a(X) :- b(X, Y).'
  const [diagnostic] = lint(source, { path: 'x.lp' }).diagnostics
  assert.equal(diagnostic.message, 'The variable `Y` occurs only once in this statement.')
  assert.deepEqual([diagnostic.severity, diagnostic.line, diagnostic.column], ['warning', 1, 14])
  assert.ok(diagnostic.text.startsWith('x.lp:1:14 lint/unusedVariable\n') && diagnostic.text.endsWith(diagnostic.hint))
  const categories = (options) => lint(source, options).diagnostics.map((diagnostic) => diagnostic.category)
  assert.deepEqual(categories(), ['lint/unusedVariable'])
  assert.deepEqual(categories({ rules: { unusedVariable: 'off' } }), [])
  assert.deepEqual(categories({ isWholeProgram: true }), ['lint/undefinedPredicate', 'lint/unusedVariable'])
  assert.equal(lint('#script (lua) x #end.', { isWholeProgram: true }).programObstacle, '<source> has a `#script`')
})

test('refuses wrong input and goes on', () => {
  for (const options of [{ lineWidht: 5 }, { lineWidth: 0 }, { lineWidth: '5' }, { indentWidth: 1.5 }, { indentStyle: 'both' }]) {
    assert.throws(() => format('a.', options), ClingoreError)
  }
  for (const options of [{ whole: true }, { isWholeProgram: 1 }, { rules: { unusedVarible: 'off' } }, { rules: { unusedVariable: 'loud' } }]) {
    assert.throws(() => lint('a.', options), ClingoreError)
  }
  assert.throws(() => format(undefined), TypeError)
  assert.throws(() => format('a("\ud800").'), TypeError)
  assert.equal(format('a:-b.'), 'a :- b.\n')
})

test('gets answers that are longer than expected', () => {
  const { diagnostics } = lint('a(X) :- b(X, Y).\n'.repeat(2000), { rules: { duplicateStatement: 'off' } })
  assert.equal(diagnostics.length, 2000)
  assert.equal(diagnostics[1999].line, 2000)
})
