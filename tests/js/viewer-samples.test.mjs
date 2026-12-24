// 예제 실행이 틀린 출력을 '통과'로 판정하지 않는지(static/js/viewer-samples.js).
import assert from 'node:assert/strict';
import {test} from 'node:test';

import {loadPage, stubFunctions} from './browser-page.mjs';

test('runSampleCase integer beyond double precision off by one is not passed', async () => {
  const {context} = loadPage(['viewer-samples.js'], 'pm-code', {
    ...stubFunctions(['escapeHtml']),
    fetchJsonOk: async () => ({stdout: '9007199254740993\n', exit_code: 0}),
  });

  const {passed} = await context.runSampleCase(
    {input: '', output: '9007199254740992'},
    '예제 1',
    '',
    'cpp'
  );

  assert.equal(passed, false);
});
