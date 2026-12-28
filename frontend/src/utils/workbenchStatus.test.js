import test from 'node:test';
import assert from 'node:assert/strict';
import { statusDisplay } from './workbenchStatus.js';

test('all seven validity states render distinctly without indicating verified remediation', () => {
  const states = ['ACTIVE', 'REVOKED', 'EXPIRED', 'INVALID', 'UNKNOWN', 'UNSUPPORTED', 'BLOCKED'];
  const results = states.map(state => statusDisplay(state));
  assert.equal(new Set(results.map(([label]) => label)).size, 7);
  assert.ok(results.every(([, tone]) => tone !== 'success'));
});

test('only a backend-accepted remediation decision displays a green verified status', () => {
  assert.equal(statusDisplay('REMEDIATION_VERIFIED', true)[1], 'success');
  for (const state of ['REMEDIATION_VERIFIED', 'HOLD', 'REOPENED', 'PARTIAL', 'ISSUER_ROTATION_VERIFIED']) {
    assert.notEqual(statusDisplay(state, false)[1], 'success');
  }
});
