import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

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

function extractAuthorizeUrl(text: string): string | null {
  const match = text.match(/https:\/\/accounts\.feishu\.cn\/open-apis\/authen\/v1\/authorize\?[^)\s]+/);
  return match ? match[0] : null;
}

async function main(): Promise<void> {
  const args = parseArgs(process.argv.slice(2));
  const feishuRoot = path.resolve(args['feishu-root']);
  const sourceDocUrl = args['source-doc-url'];
  const openBrowser = args['open-browser'] === '1';

  process.env.NODE_ENV = process.env.NODE_ENV || 'cli';
  process.chdir(feishuRoot);

  const serviceModule = await import(pathToFileURL(path.join(feishuRoot, 'src/services/feishuApiService.ts')).href);
  const api = serviceModule.FeishuApiService.getInstance();

  try {
    const info = await api.getDocumentInfo(sourceDocUrl, sourceDocUrl.includes('/wiki/') ? 'wiki' : undefined);
    console.log(
      JSON.stringify({
        status: 'ok',
        document_type: info?._type || 'document',
        title: info?.title || null,
        node_token: info?.node_token || null,
        document_id: info?.documentId || info?.document_id || info?.obj_token || null,
      })
    );
    process.exit(0);
  } catch (error) {
    const message = String((error as any)?.err || (error as any)?.message || error);
    const authorizeUrl = extractAuthorizeUrl(message);
    if (authorizeUrl) {
      if (openBrowser) {
        execFileSync('open', [authorizeUrl], { stdio: 'ignore' });
      }
      console.log(
        JSON.stringify({
          status: 'auth_required',
          opened_browser: openBrowser,
          message: 'Feishu user authorization is required. Complete browser authorization and rerun.',
        })
      );
      process.exit(0);
    }

    console.error(
      JSON.stringify({
        status: 'error',
        message,
      })
    );
    process.exit(1);
  }
}

main().catch((error) => {
  console.error(
    JSON.stringify({
      status: 'error',
      message: error instanceof Error ? error.message : String(error),
    })
  );
  process.exit(1);
});
