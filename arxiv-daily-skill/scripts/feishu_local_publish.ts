import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

type PayloadBlock = Record<string, any>;

function safeSerialize(value: unknown): string {
  const seen = new WeakSet<object>();
  return JSON.stringify(
    value,
    (_key, current) => {
      if (typeof current === 'object' && current !== null) {
        if (seen.has(current)) {
          return '[Circular]';
        }
        seen.add(current);
      }
      return current;
    },
    2,
  );
}

function formatUnknownError(error: unknown): string {
  if (error instanceof Error) {
    return error.stack || error.message;
  }
  if (typeof error === 'string') {
    return error;
  }
  if (error && typeof error === 'object') {
    const candidate = error as Record<string, unknown>;
    const payload: Record<string, unknown> = {};
    for (const key of ['name', 'message', 'err', 'code', 'status', 'response', 'data']) {
      if (candidate[key] !== undefined) {
        payload[key] = candidate[key];
      }
    }
    if (Object.keys(payload).length > 0) {
      return safeSerialize(payload);
    }
    return safeSerialize(error);
  }
  return String(error);
}

function parseArgs(argv: string[]): Record<string, string> {
  const args: Record<string, string> = {};
  for (let index = 0; index < argv.length; index += 2) {
    const key = argv[index];
    const value = argv[index + 1];
    if (!key?.startsWith('--') || value === undefined) {
      throw new Error(`Invalid arguments at position ${index}: ${key ?? '<missing>'}`);
    }
    args[key.slice(2)] = value;
  }
  return args;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function withRetry<T>(fn: () => Promise<T>): Promise<T> {
  let lastError: unknown;
  for (let attempt = 1; attempt <= 4; attempt += 1) {
    try {
      return await fn();
    } catch (error) {
      lastError = error;
      const message = String((error as any)?.err || (error as any)?.message || error);
      if (!message.includes('429') || attempt === 4) {
        throw error;
      }
      await sleep(800 * attempt);
    }
  }
  throw lastError;
}

async function main(): Promise<void> {
  const args = parseArgs(process.argv.slice(2));
  const feishuRoot = path.resolve(args['feishu-root']);
  const payloadPath = path.resolve(args.payload);
  const resultPath = path.resolve(args['result-path']);
  const sourceDocUrl = args['source-doc-url'];
  const title = args.title;

  process.env.NODE_ENV = process.env.NODE_ENV || 'cli';
  process.chdir(feishuRoot);

  const serviceModule = await import(pathToFileURL(path.join(feishuRoot, 'src/services/feishuApiService.ts')).href);
  const api = serviceModule.FeishuApiService.getInstance();
  const payload = JSON.parse(fs.readFileSync(payloadPath, 'utf8')) as { title: string; content: PayloadBlock[] };

  function createText(text: string) {
    return api.createBlockContent('text', { text: { textStyles: [{ text }] } });
  }

  function createHeading(text: string, level: number) {
    return api.createBlockContent('heading', { heading: { content: text, level } });
  }

  function createList(text: string) {
    return api.createBlockContent('list', { list: { content: text, isOrdered: false } });
  }

  function expand(item: PayloadBlock): any[] {
    if (item.tag === 'header') {
      return [createHeading(item.text?.content || '', 1)];
    }
    if (item.tag === 'heading') {
      const levelMap: Record<string, number> = {
        heading_1: 1,
        heading_2: 2,
        heading_3: 3,
        heading_4: 4,
      };
      return [createHeading(item.text?.content || '', levelMap[item.style] || 2)];
    }
    if (item.tag === 'text') {
      return [createText(item.text?.content || '')];
    }
    if (item.tag === 'callout') {
      return [createText('INFO: ' + (item.text?.content || ''))];
    }
    if (item.tag === 'bullet_list') {
      return (item.items || []).map((listItem: PayloadBlock) => {
        const child = (listItem.children || [])[0] || {};
        const textObject = child.text || {};
        const content = textObject.link?.url
          ? `${textObject.content || ''} ${textObject.link.url}`.trim()
          : (textObject.content || '');
        return createList(content);
      });
    }
    return [];
  }

  const sourceInfo = await withRetry(() => api.getDocumentInfo(sourceDocUrl, sourceDocUrl.includes('/wiki/') ? 'wiki' : undefined));
  if (sourceInfo?._type !== 'wiki') {
    throw new Error('Auto publish currently supports wiki anchor URLs only.');
  }

  const nodeResponse = await withRetry(() => api.createWikiSpaceNode(sourceInfo.space_id, title, sourceInfo.node_token));
  const node = nodeResponse.node || nodeResponse;
  const documentId = node.obj_token;

  let index = 0;
  let pending: any[] = [];

  async function flushPending(): Promise<void> {
    if (pending.length === 0) {
      return;
    }
    const blocks = pending;
    pending = [];
    await withRetry(() => api.createDocumentBlocks(documentId, documentId, blocks, index));
    index += blocks.length;
    await sleep(500);
  }

  for (const item of payload.content) {
    if (item.tag === 'divider') {
      continue;
    }

    if (item.tag === 'image' && item.source_path) {
      await flushPending();
      await withRetry(() =>
        api.createImageBlock(documentId, documentId, item.source_path, {
          width: item.width || 600,
          height: item.height || 350,
          index,
        })
      );
      index += 1;
      await sleep(700);
      if (item.caption?.content) {
        pending.push(createText(item.caption.content));
      }
      continue;
    }

    pending.push(...expand(item));
    if (pending.length >= 20) {
      await flushPending();
    }
  }

  await flushPending();
  const blocks = await withRetry(() => api.getDocumentBlocks(documentId));
  const result = {
    ok: true,
    source_doc_url: sourceDocUrl,
    source_node_token: sourceInfo.node_token,
    title: node.title || title,
    node_token: node.node_token,
    document_id: documentId,
    url: 'https://ea8i4r4rkr.feishu.cn/wiki/' + node.node_token,
    block_count: Array.isArray(blocks) ? blocks.length : null,
  };

  fs.writeFileSync(resultPath, JSON.stringify(result, null, 2), 'utf8');
  console.log(JSON.stringify(result));
  process.exit(0);
}

main().catch((error) => {
  console.error(formatUnknownError(error));
  process.exit(1);
});
