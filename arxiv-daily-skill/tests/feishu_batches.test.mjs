import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { appendBlockBatches, filterPublishedPapers, paperIdsInBlocks } from '../scripts/feishu_local_publish.ts';

const input = Array.from({ length: 130 }, (_, index) => ({ text: `block ${index}` }));
const writes = new Map();
const calls = [];
let droppedResponse = false;
const api = { createDocumentBlocks: async (_doc, _parent, blocks, index, token) => {
  calls.push({ blocks, index, token });
  assert.ok(blocks.length <= 20);
  if (!writes.has(token)) writes.set(token, blocks);
  if (!droppedResponse) {
    droppedResponse = true;
    throw { status: 502, err: 'gateway lost the response after commit' };
  }
  return { children: writes.get(token) };
} };
const end = await appendBlockBatches(api, 'test-document', input, 1354, async () => {});
assert.equal(end, 1484);
assert.equal(writes.size, 7);
assert.deepEqual([...writes.values()].flat(), input);
assert.equal(calls[0].token, calls[1].token);
assert.equal(calls[0].index, calls[1].index);

let deniedCalls = 0;
await assert.rejects(appendBlockBatches({ createDocumentBlocks: async () => {
  deniedCalls++; throw { status: 403, err: 'denied' };
} }, 'test', input, 0, async () => {}));
assert.equal(deniedCalls, 1);
await assert.rejects(appendBlockBatches({ createDocumentBlocks: async () => ({ children: [] }) }, 'test', input, 0, async () => {}));

const item = id => ({ tag: 'list_item', children: [{ tag: 'text', text: {
  content: id, link: { url: `https://arxiv.org/abs/${id}` },
} }] });
const content = [{ tag: 'heading', text: { content: 'Backfill' } },
  { tag: 'bullet_list', items: [item('2611.12345v2'), item('2611.23456v1')] }];
const existing = [{ text: { elements: [{ text_run: { content: 'Earlier paper https://arxiv.org/abs/2611.12345v1' } }] } }];
const remaining = filterPublishedPapers(content, existing);
assert.equal(remaining.alreadyPresent, 1);
assert.deepEqual(remaining.missing, ['2611.23456']);
assert.equal(remaining.content[1].items.length, 1);
assert.deepEqual([...paperIdsInBlocks(remaining.content)], ['2611.23456']);
assert.deepEqual(filterPublishedPapers(content, content).content, []);
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'feishu-inspect-test-'));
try {
  fs.mkdirSync(path.join(root, 'src/services'), { recursive: true });
  fs.writeFileSync(path.join(root, 'src/services/feishuApiService.ts'), `
    export class FeishuApiService {
      static getInstance() { setInterval(() => {}, 1000); return new FeishuApiService(); }
      async getDocumentInfo() { return { _type: 'document', document: { document_id: 'test-doc' } }; }
      async getDocumentBlocks() { return [{ block_id: 'test-doc', children: [] }]; }
      async createDocumentBlocks() { throw new Error('Inspection must not write'); }
    }
  `);
  const payload = path.join(root, 'payload.json');
  const result = path.join(root, 'result.json');
  fs.writeFileSync(payload, JSON.stringify({ title: 'Audit', content }));
  const child = spawnSync(process.execPath, ['--import', 'tsx',
    fileURLToPath(new URL('../scripts/feishu_local_publish.ts', import.meta.url)),
    '--feishu-root', root, '--payload', payload, '--source-doc-url', 'https://example.feishu.cn/docx/test-doc',
    '--title', 'Audit', '--result-path', result, '--list-only', '1', '--inspect-only', '1',
  ], { cwd: fileURLToPath(new URL('../../Feishu-MCP/', import.meta.url)), timeout: 5000, encoding: 'utf8' });
  assert.equal(child.status, 0, child.error?.message || child.stderr);
  const audit = JSON.parse(fs.readFileSync(result, 'utf8'));
  assert.equal(audit.missing_papers, 2);
  assert.equal(audit.inspect_only, true);
} finally {
  fs.rmSync(root, { recursive: true, force: true });
}
console.log('Publication tests passed: 130 blocks batched, lost-response retry uses one token, document deduplication.');
