// 리뷰받은 코드와 다른 코드는 확인을 받고 올리는지, 기다리는 사이 바꾼 문제의 본문이 README 에 들어가지 않는지(static/js/review.js).
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {setImmediate as waitTick} from 'node:timers/promises';

import {loadPage, stubFunctions} from './browser-page.mjs';

/** 문제 번호와 코드 'reviewed' 를 넣은 리뷰 화면. 확인 창에는 늘 취소를 누르고, 물은 문구를 confirmMessages 에 남긴다. */
function loadReviewPage(postJson) {
  const confirmMessages = [];
  const {document, editor} = loadPage(['review.js'], 'code-input', {
    ...stubFunctions([
      'askDifficulty',
      'attachPaneSplitter',
      'buildHexagonHtml',
      'buildReviewFeedbackHtml',
      'buildReviewProblemHtml',
      'buildReviewSummaryHtml',
      'clearReviewRounds',
      'finishPendingReview',
      'finishReviewDraft',
      'loadReviewRounds',
      'readCssPixels',
      'resetReviewRun',
      'setLoading',
      'showSimilarWeaknesses',
      'startPendingReview',
    ]),
    currentProblem: null,
    debounce: () => () => {},
    detectLanguage: () => 'Python 3',
    getPlatformSpecification: () => ({referenceField: 'problem_id'}),
    confirm: message => {
      confirmMessages.push(message);
      return false;
    },
    postJson,
  });
  document.getElementById('problem-id').value = '1000';
  editor.setValue('reviewed');
  return {document, editor, confirmMessages};
}

test('GitHub push with code edited while waiting for review asks before sending', async () => {
  const requestedUrls = [];
  const review = Promise.withResolvers();
  const {document, editor, confirmMessages} = loadReviewPage(url => {
    requestedUrls.push(url);
    return review.promise;
  });
  document.getElementById('review-btn').dispatchEvent(new Event('click'));
  editor.setValue('edited');
  review.resolve({platform: 'boj', problem_reference: '1000'});
  await waitTick();

  document.getElementById('push-github-btn').dispatchEvent(new Event('click'));
  await waitTick();

  assert.equal(confirmMessages.length, 1);
  assert.deepEqual(requestedUrls, ['/api/review']);
});

test('GitHub push after switching problem while waiting keeps reviewed statement', async () => {
  const pushBodies = [];
  const review = Promise.withResolvers();
  const {document} = loadReviewPage((url, body) => {
    if (url === '/api/review') return review.promise;
    pushBodies.push(body);
    return Promise.resolve({});
  });
  document.getElementById('problem-statement').value = 'reviewed statement';
  document.getElementById('review-btn').dispatchEvent(new Event('click'));
  document.getElementById('problem-id').value = '2000';
  document.getElementById('problem-statement').value = 'other statement';
  review.resolve({platform: 'boj', problem_reference: '1000'});
  await waitTick();

  document.getElementById('push-github-btn').dispatchEvent(new Event('click'));
  await waitTick();

  assert.deepEqual(
    pushBodies.map(body => body.description),
    ['reviewed statement']
  );
});
