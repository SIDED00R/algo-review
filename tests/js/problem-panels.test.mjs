// 문제 풀이 창의 메모 탭(static/js/problem-panels.js)이 저장 중인 메모 대신 옛 메모를 보이지 않는지.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {setImmediate as waitTick} from 'node:timers/promises';

import {loadPage, stubFunctions} from './browser-page.mjs';

test('resetProblemPanels reopened while note is saving shows new note', async () => {
  const noteSave = Promise.withResolvers();
  let savedNote = '옛 메모';
  const {context, document} = loadPage(['problem-panels.js'], 'pm-code', {
    ...stubFunctions([
      'bindProblemMark',
      'buildFavoriteButtonHtml',
      'buildProblemUrl',
      'markActiveButton',
    ]),
    buildNoteHtml: note => note,
    flushProblemNote: () => noteSave.promise,
    fetchJsonOk: async () => ({mark: {note: savedNote}, reviews: []}),
  });

  context.resetProblemPanels({platform: 'boj', reference: '1000'});
  await waitTick();
  savedNote = '새 메모';
  noteSave.resolve();
  await waitTick();

  assert.equal(document.getElementById('pm-note').innerHTML, '새 메모');
});
