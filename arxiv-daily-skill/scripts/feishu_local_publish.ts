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

function extractDocToken(url: string): string | null {
  const docxMatch = url.match(/\/docx\/([A-Za-z0-9_-]+)/i);
  if (docxMatch) {
    return docxMatch[1];
  }
  const docsMatch = url.match(/\/docs\/([A-Za-z0-9_-]+)/i);
  if (docsMatch) {
    return docsMatch[1];
  }
  return null;
}

function buildDocUrl(sourceDocUrl: string, documentId: string): string {
  const url = new URL(sourceDocUrl);
  return `${url.origin}/docx/${documentId}`;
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

function normalizeSourceDocUrl(sourceDocUrl: string, documentId: string): string {
  if (sourceDocUrl.includes('/docx/') || sourceDocUrl.includes('/docs/')) {
    return buildDocUrl(sourceDocUrl, documentId);
  }
  return sourceDocUrl;
}

export function mapHeadingStyleToLevel(style: string): number {
  const levelMap: Record<string, number> = {
    heading_1: 1,
    heading_2: 2,
    heading_3: 3,
    heading_4: 4,
    heading_5: 5,
  };
  return levelMap[style] || 2;
}

function demoteHeadingBlock(item: PayloadBlock): PayloadBlock {
  if (item.tag === 'header') {
    return { ...item, tag: 'heading', style: 'heading_2' };
  }
  if (item.tag !== 'heading') {
    return item;
  }
  const levelMap: Record<string, string> = {
    heading_1: 'heading_2',
    heading_2: 'heading_3',
    heading_3: 'heading_4',
    heading_4: 'heading_5',
  };
  return { ...item, style: levelMap[item.style] || item.style };
}

export function buildDocxAppendContent(payload: { title: string; content: PayloadBlock[] }, title: string): PayloadBlock[] {
  const trimmedContent = [...payload.content];
  if (trimmedContent[0]?.tag === 'header') {
    trimmedContent.shift();
  }
  if (trimmedContent[0]?.tag === 'divider') {
    trimmedContent.shift();
  }

  const content: PayloadBlock[] = [
    { tag: 'divider' },
    {
      tag: 'heading',
      style: 'heading_2',
      text: { content: title, link: null },
    },
  ];
  return content.concat(trimmedContent.map(demoteHeadingBlock));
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
      return [createHeading(item.text?.content || '', mapHeadingStyleToLevel(item.style))];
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
  let documentId: string;
  let resultUrl: string;
  let resultTitle: string;
  let sourceContext: Record<string, unknown>;
  let appendContent = payload.content;

  if (sourceInfo?._type === 'wiki') {
    documentId = sourceInfo.documentId || sourceInfo.obj_token;
    if (!documentId) {
      throw new Error('Unable to resolve target document_id for wiki append publish.');
    }
    resultUrl = sourceDocUrl;
    resultTitle = sourceInfo.title || title;
    appendContent = buildDocxAppendContent(payload, title);
    sourceContext = {
      source_node_token: sourceInfo.node_token,
      source_space_id: sourceInfo.space_id,
      source_document_id: documentId,
      publish_mode: 'append_to_wiki_document',
    };
  } else if (sourceInfo?._type === 'document') {
    documentId = sourceInfo.document?.document_id || sourceInfo.document_id || extractDocToken(sourceDocUrl);
    if (!documentId) {
      throw new Error('Unable to resolve target document_id for docx append publish.');
    }
    resultUrl = normalizeSourceDocUrl(sourceDocUrl, documentId);
    resultTitle = sourceInfo.document?.title || sourceInfo.title || title;
    appendContent = buildDocxAppendContent(payload, title);
    sourceContext = {
      source_document_id: documentId,
      publish_mode: 'append_to_document',
    };
  } else {
    throw new Error('Auto publish currently supports wiki or docx anchor URLs only.');
  }

  let index = 0;
  let pending: any[] = [];
  const existingBlocks = await withRetry(() => api.getDocumentBlocks(documentId));
  const rootBlock = Array.isArray(existingBlocks)
    ? existingBlocks.find((block: any) => String(block?.block_id || '') === documentId)
    : null;
  index = Array.isArray(rootBlock?.children) ? rootBlock.children.length : 0;
  const startIndex = index;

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

  for (const item of appendContent) {
    if (item.tag === 'divider') {
      pending.push(createText('----------------------------------------'));
      if (pending.length >= 20) {
        await flushPending();
      }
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
    title: resultTitle,
    document_id: documentId,
    url: resultUrl,
    block_count: Array.isArray(blocks) ? blocks.length : null,
    appended_from_index: startIndex,
    ...sourceContext,
  };

  fs.writeFileSync(resultPath, JSON.stringify(result, null, 2), 'utf8');
  console.log(JSON.stringify(result));
  process.exit(0);
}

if (import.meta.url === pathToFileURL(process.argv[1] || '').href) {
  main().catch((error) => {
    console.error(formatUnknownError(error));
    process.exit(1);
  });
}
