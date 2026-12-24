// '모두 지우고 다시 가져오기'가 다시 가져올 수 없는데도 가져온 기록을 지우지 않는지(static/js/import-github.js).
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {setImmediate as waitTick} from 'node:timers/promises';

import {loadPage, stubFunctions} from './browser-page.mjs';

test('reimportFromGithub repository cleared after import keeps imported history', async () => {
  const requestedMethods = [];
  const {document} = loadPage(['import-github.js'], 'code-input', {
    ...stubFunctions([
      'buildImportCountText',
      'loadImportSources',
      'loadImportedHistory',
      'postJson',
      'setLoading',
      'showError',
    ]),
    confirm: () => true,
    fetchJsonOk: async (url, options) => {
      requestedMethods.push(options.method);
    },
    postJson: async () => ({}),
    selectedImportKeys: new Set(),
  });
  const importButton = document.getElementById('github-import-btn');
  importButton.click = () => {};
  document.getElementById('github-repository').value = 'owner/repository';
  importButton.dispatchEvent(new Event('click'));
  await waitTick();

  document.getElementById('github-repository').value = '';
  document
    .getElementById('github-reimport-btn')
    .dispatchEvent(new Event('click'));
  await waitTick();

  assert.deepEqual(requestedMethods, []);
});
