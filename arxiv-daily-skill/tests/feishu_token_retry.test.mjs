import assert from 'node:assert/strict';

process.env.NODE_ENV = 'cli';
const { default: axios } = await import(new URL('../../Feishu-MCP/node_modules/axios/index.js', import.meta.url));
const { requestTenantToken } = await import(new URL('../../Feishu-MCP/src/services/feishuAuthService.ts', import.meta.url));
const originalPost = axios.post;
const failure = (status, code) => Object.assign(new Error('test transport failure'), {
  isAxiosError: true, response: status ? { status } : undefined, code,
});

try {
  for (const error of [failure(502), failure(429), failure(undefined, 'ECONNRESET')]) {
    let calls = 0;
    const delays = [];
    axios.post = async (_url, _body, config) => {
      assert.equal(config.timeout, 20000);
      if (++calls === 1) throw error;
      return { data: { code: 0, tenant_access_token: 'test-token' } };
    };
    const result = await requestTenantToken('test-app', 'test-secret', async ms => { delays.push(ms); });
    assert.equal(result.code, 0);
    assert.equal(calls, 2);
    assert.deepEqual(delays, [1000]);
  }
  for (const [status, expected] of [[403, 1], [502, 3]]) {
    let calls = 0;
    axios.post = async () => { calls++; throw failure(status); };
    await assert.rejects(requestTenantToken('test-app', 'test-secret', async () => {}));
    assert.equal(calls, expected);
  }
  console.log('Feishu token retry checks passed (502, 429, connection reset, permissions, retry cap).');
} finally {
  axios.post = originalPost;
}
