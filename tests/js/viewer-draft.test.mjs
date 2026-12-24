// 문제 풀이 창의 임시 저장(static/js/viewer-draft.js, problem-modal.js)이 서버의 저장본을 빈 코드나 옛 코드로 덮지 않는지.
import assert from 'node:assert/strict';
import {beforeEach, mock, test} from 'node:test';
import {setImmediate as waitTick} from 'node:timers/promises';

import {loadPage, stubFunctions} from './browser-page.mjs';

const EDITOR_ID = 'pm-code';
// viewer-draft.js 의 디바운스(1.5초)보다 길게 흘려보내는 시간.
const AUTOSAVE_WAIT_MILLISECONDS = 2000;

let server;

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({apis: ['setTimeout']});
  server = createDraftServer();
});

/**
 * 임시 저장 API 대역. holdSaves 로 막은 키의 저장은 releaseSaves 를 부를 때까지 끝나지 않는다.
 * 문제 본문 요청에는 답하지 않는다.
 */
function createDraftServer() {
  const codes = new Map();
  const languages = new Map();
  const heldSaves = new Map();
  let isReadable = true;
  return {
    codes,
    languages,
    failReads: () => (isReadable = false),
    holdSaves: key => heldSaves.set(key, Promise.withResolvers()),
    releaseSaves: key => heldSaves.get(key).resolve(),
    async fetchJsonOk(url, options) {
      if (url === '/api/problem') return new Promise(() => {});
      const key = decodeURIComponent(url.replace('/api/drafts/', ''));
      if (options?.method === 'POST') {
        await heldSaves.get(key)?.promise;
        const {code, language} = JSON.parse(options.body);
        codes.set(key, code);
        languages.set(key, language);
        return {updated_at: '2026-12-01T00:00:00Z'};
      }
      if (!isReadable) throw new Error('조회 실패');
      return {code: codes.get(key) ?? '', language: ''};
    },
  };
}

function loadDraftPage() {
  return loadPage(['time-format.js', 'viewer-draft.js'], EDITOR_ID, {
    fetchJsonOk: server.fetchJsonOk,
  });
}

function loadProblemPage() {
  return loadPage(
    [
      'time-format.js',
      'viewer-draft.js',
      'viewer-samples.js',
      'problem-modal.js',
    ],
    EDITOR_ID,
    {
      ...stubFunctions([
        'attachPaneSplitter',
        'bindSaveButtons',
        'buildHexagonHtml',
        'buildIconHtml',
        'buildProblemAttributes',
        'buildSaveButtonHtml',
        'escapeHtml',
        'fillSavedSolution',
        'getProblemName',
        'getProblemUrl',
        'readCssPixels',
        'registerModal',
        'resetProblemAsk',
        'resetProblemHints',
        'resetProblemPanels',
        'startSolveTimer',
        'startViewerSolutionMode',
        'syncWorkingLayout',
      ]),
      getPlatformSpecification: () => ({getViewerUrl: () => '/api/problem'}),
      fetchJsonOk: server.fetchJsonOk,
    }
  );
}

test('bindDraft typing after failed load keeps saved draft', async () => {
  server.codes.set('boj:1000', 'saved');
  server.failReads();
  const {window, editor} = loadDraftPage();
  await window.bindDraft(EDITOR_ID, 'boj:1000', {});

  editor.setValue('typed');
  mock.timers.tick(AUTOSAVE_WAIT_MILLISECONDS);
  await waitTick();

  assert.equal(server.codes.get('boj:1000'), 'saved');
});

test('draft save button clicked while loading keeps saved draft', async () => {
  server.codes.set('boj:1000', 'saved');
  const {window, document} = loadDraftPage();
  const bound = window.bindDraft(EDITOR_ID, 'boj:1000', {});

  document
    .getElementById(`${EDITOR_ID}-draft-btn`)
    .dispatchEvent(new Event('click'));
  await bound;
  await waitTick();

  assert.equal(server.codes.get('boj:1000'), 'saved');
});

test('bindDraft reopened through another problem before save finishes restores new code', async () => {
  server.codes.set('boj:1000', 'old');
  const {window, editor} = loadDraftPage();
  await window.bindDraft(EDITOR_ID, 'boj:1000', {});
  editor.setValue('new');
  server.holdSaves('boj:1000');
  window.unbindDraft(EDITOR_ID);
  editor.setValue('');
  window.bindDraft(EDITOR_ID, 'boj:1001', {});
  window.unbindDraft(EDITOR_ID);

  const bound = window.bindDraft(EDITOR_ID, 'boj:1000', {});
  await waitTick();
  server.releaseSaves('boj:1000');
  await bound;

  assert.equal(editor.getValue(), 'new');
});

test('unbindDraft with only language changed saves new language', async () => {
  const {window, document, editor} = loadDraftPage();
  const languageSelect = document.getElementById('pm-language');
  languageSelect.value = 'python3';
  await window.bindDraft(EDITOR_ID, 'boj:1000', {});
  editor.setValue('typed');
  mock.timers.tick(AUTOSAVE_WAIT_MILLISECONDS);
  await waitTick();

  languageSelect.value = 'cpp';
  await window.unbindDraft(EDITOR_ID);

  assert.equal(server.languages.get('boj:1000'), 'cpp');
});

test('openProblemModal called with another problem open saves its typed code', async () => {
  const {editor, context} = loadProblemPage();
  context.openProblemModal('boj', '1000', '', '');
  await waitTick();

  editor.setValue('typed');
  context.openProblemModal('boj', '1001', '', '');
  await waitTick();

  assert.equal(server.codes.get('boj:1000'), 'typed');
});
