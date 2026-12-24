// static/js 의 일반 script 를 브라우저 없이 읽어 실행하는 대역. 화면 요소와 에디터는 시험에 쓰는 만큼만 흉내 낸다.
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

class FakeElement extends EventTarget {
  value = '';
  textContent = '';
  innerHTML = '';
  dataset = {};
  options = [];
  classList = {add() {}, remove() {}, toggle() {}};

  appendChild() {}

  querySelectorAll() {
    return [];
  }
}

/** CodeMirror 대역. setValue 도 change 로 알린다. */
class FakeEditor {
  #value = '';
  #isReadOnly = false;
  #changeListeners = [];

  getValue() {
    return this.#value;
  }

  setValue(value) {
    this.#value = value;
    this.#changeListeners.forEach(listener => listener());
  }

  setOption(name, value) {
    if (name === 'readOnly') this.#isReadOnly = value;
  }

  isReadOnly() {
    return this.#isReadOnly;
  }

  on(name, listener) {
    if (name === 'change') this.#changeListeners.push(listener);
  }

  refresh() {}
}

function createDocument() {
  const elements = new Map();
  const getElement = key => {
    if (!elements.has(key)) elements.set(key, new FakeElement());
    return elements.get(key);
  };
  return {
    getElementById: id => getElement(`#${id}`),
    querySelector: getElement,
    querySelectorAll: () => [],
    createElement: () => new FakeElement(),
  };
}

/**
 * 스크립트를 순서대로 읽은 페이지를 만든다.
 * @param {string[]} fileNames  static/js 아래 파일 이름
 * @param {string} editorId  페이지에 둘 에디터의 id
 * @param {object} globals  이 스크립트들이 쓰는 다른 파일의 이름과 그 대역
 */
export function loadPage(fileNames, editorId, globals) {
  const editor = new FakeEditor();
  const window = new EventTarget();
  Object.assign(window, {
    codeMirrorEditors: {[editorId]: editor},
    getEditorValue: () => editor.getValue(),
    setEditorValue: (id, value) => editor.setValue(value),
  });
  const document = createDocument();
  const context = vm.createContext({
    window,
    document,
    Event,
    setTimeout,
    clearTimeout,
    ...globals,
  });
  for (const fileName of fileNames) {
    const url = new URL(`../../static/js/${fileName}`, import.meta.url);
    vm.runInContext(readFileSync(url, 'utf8'), context, {filename: fileName});
  }
  return {window, document, editor, context};
}

/** 이름마다 빈 문자열을 돌려주는 함수를 만든다. 결과가 시험과 상관없는 다른 파일의 함수에 쓴다. */
export function stubFunctions(names) {
  return Object.fromEntries(names.map(name => [name, () => '']));
}
