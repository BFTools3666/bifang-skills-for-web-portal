import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';

test('门户站点的技能、模板、配置和来源锁可用', () => {
  const root = path.dirname(import.meta.dirname);
  execFileSync(process.platform === 'win32' ? 'python' : 'python3',
    ['-X', 'utf8', '-B', 'scripts/validate_harness.py'], { cwd: root, windowsHide: true });
  assert.equal(JSON.parse(fs.readFileSync(path.join(root, 'harness.json'))).bifangMember, true);
  assert.equal(fs.existsSync(path.join(root, 'AGENTS.md')), false);
  assert.equal(fs.readFileSync(path.join(root, 'assets/logo.png')).subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
});
