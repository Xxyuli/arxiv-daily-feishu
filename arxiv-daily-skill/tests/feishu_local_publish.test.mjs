import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';

const moduleUrl = pathToFileURL(new URL('../scripts/feishu_local_publish.ts', import.meta.url).pathname).href;
const { buildDocxAppendContent, mapHeadingStyleToLevel } = await import(moduleUrl);

const blocks = buildDocxAppendContent(
  {
    title: '2026-05-06',
    content: [
      { tag: 'header', style: 'title_1', text: { content: 'Report', link: null } },
      { tag: 'divider' },
      { tag: 'header', style: 'title_1', text: { content: 'Nested header', link: null } },
      { tag: 'heading', style: 'heading_2', text: { content: 'Paper list', link: null } },
      { tag: 'heading', style: 'heading_3', text: { content: '1. Paper', link: null } },
      { tag: 'heading', style: 'heading_4', text: { content: 'Details', link: null } },
    ],
  },
  '2026-05-06',
);

assert.equal(blocks[0].tag, 'divider');
assert.equal(blocks[1].tag, 'heading');
assert.equal(blocks[1].style, 'heading_2');
assert.equal(blocks[1].text.content, '2026-05-06');
assert.equal(blocks[2].tag, 'heading');
assert.equal(blocks[2].style, 'heading_2');
assert.equal(blocks[3].style, 'heading_3');
assert.equal(blocks[4].style, 'heading_4');
assert.equal(blocks[5].style, 'heading_5');

assert.equal(mapHeadingStyleToLevel('heading_2'), 2);
assert.equal(mapHeadingStyleToLevel('heading_3'), 3);
assert.equal(mapHeadingStyleToLevel('heading_4'), 4);
assert.equal(mapHeadingStyleToLevel('heading_5'), 5);
