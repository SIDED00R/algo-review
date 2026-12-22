(function () {
  const PYTHON_WORDS = [
    'False',
    'None',
    'True',
    'and',
    'as',
    'assert',
    'async',
    'await',
    'break',
    'class',
    'continue',
    'def',
    'del',
    'elif',
    'else',
    'except',
    'finally',
    'for',
    'from',
    'global',
    'if',
    'import',
    'in',
    'is',
    'lambda',
    'nonlocal',
    'not',
    'or',
    'pass',
    'raise',
    'return',
    'try',
    'while',
    'with',
    'yield',
    'print',
    'input',
    'len',
    'range',
    'int',
    'str',
    'float',
    'list',
    'dict',
    'set',
    'tuple',
    'bool',
    'type',
    'isinstance',
    'enumerate',
    'zip',
    'map',
    'filter',
    'sorted',
    'reversed',
    'sum',
    'min',
    'max',
    'abs',
    'round',
    'open',
    'append',
    'extend',
    'insert',
    'remove',
    'pop',
    'index',
    'count',
    'sort',
    'upper',
    'lower',
    'strip',
    'split',
    'join',
    'format',
    'replace',
    'startswith',
    'endswith',
    'find',
    'sys',
    'math',
    'collections',
    'defaultdict',
    'Counter',
    'deque',
    'heapq',
    'bisect',
  ];
  const CPP_WORDS = [
    'int',
    'long',
    'double',
    'float',
    'char',
    'bool',
    'void',
    'string',
    'vector',
    'map',
    'set',
    'pair',
    'queue',
    'stack',
    'deque',
    'unordered_map',
    'unordered_set',
    'priority_queue',
    'if',
    'else',
    'for',
    'while',
    'do',
    'return',
    'break',
    'continue',
    'class',
    'struct',
    'namespace',
    'using',
    'include',
    'define',
    'cout',
    'cin',
    'endl',
    'printf',
    'scanf',
    'auto',
    'const',
    'static',
    'typedef',
    'typename',
    'sort',
    'reverse',
    'find',
    'lower_bound',
    'upper_bound',
    'push_back',
    'pop_back',
    'begin',
    'end',
    'size',
    'empty',
    'first',
    'second',
    'make_pair',
    'min',
    'max',
    'abs',
    'swap',
    'ios_base',
    'sync_with_stdio',
    'tie',
    'NULL',
    'nullptr',
  ];

  const MODE_WORDS = {
    python: PYTHON_WORDS,
    'text/x-c++src': CPP_WORDS,
    'text/x-csrc': CPP_WORDS,
  };

  function createHintFunction(keywords) {
    return function (editor) {
      const cursor = editor.getCursor();
      const token = editor.getTokenAt(cursor);
      if (token.type === 'string' || token.type === 'comment') return;
      const prefix = token.string;
      if (!prefix || prefix.length < 1) return;
      // 숫자 리터럴 입력 중에는 자동완성하지 않음 (식별자는 숫자로 시작 불가)
      if (/^\d/.test(prefix)) return;

      const anywordResult = CodeMirror.hint.anyword(editor) || {
        list: [],
        from: cursor,
        to: cursor,
      };
      // anyword는 문서 전체 단어를 반환하므로 prefix + 식별자 형태로 필터 (숫자 리터럴 제외)
      const documentWords = anywordResult.list.filter(
        word => word.startsWith(prefix) && !/^\d/.test(word)
      );
      const documentWordSet = new Set(documentWords);
      const keywordMatches = keywords.filter(
        keyword => keyword.startsWith(prefix) && !documentWordSet.has(keyword)
      );
      const list = [...keywordMatches, ...documentWords];
      return list.length
        ? {list, from: anywordResult.from, to: anywordResult.to}
        : undefined;
    };
  }

  // 언어 → CodeMirror 모드는 서버 언어 목록(APPLICATION_METADATA)에 함께 온다. 없는 값('자동 감지')은 기본 언어의 모드다.
  const DEFAULT_MODE = getLanguageMode(
    APPLICATION_METADATA.review_languages,
    APPLICATION_METADATA.default_review_language
  );
  const getReviewMode = value =>
    getLanguageMode(APPLICATION_METADATA.review_languages, value) ||
    DEFAULT_MODE;
  const getRunMode = value =>
    getLanguageMode(APPLICATION_METADATA.run_languages, value) || DEFAULT_MODE;

  window.codeMirrorEditors = {};

  const INDENT_WIDTH = 4;

  // 들여쓰기 단위는 탭 1칸이다. 선행 공백이 전부 INDENT_WIDTH 의 배수가 아니면 변환하지
  // 않는다 — 어중간한 폭을 탭/스페이스로 섞으면 파이썬이 TabError 로 거부한다.
  function tabifyIndent(code) {
    const indents = code.match(/^[ \t]+/gm) || [];
    const getColumn = whitespace => {
      let column = 0;
      for (const character of whitespace)
        column =
          character === '\t'
            ? column + INDENT_WIDTH - (column % INDENT_WIDTH)
            : column + 1;
      return column;
    };
    if (
      !indents.every(whitespace => getColumn(whitespace) % INDENT_WIDTH === 0)
    )
      return code;
    return code.replace(/^[ \t]+/gm, whitespace => {
      const column = getColumn(whitespace);
      return (
        '\t'.repeat(Math.floor(column / INDENT_WIDTH)) +
        ' '.repeat(column % INDENT_WIDTH)
      );
    });
  }

  // 파이썬 모드는 else:·elif·except·finally: 를 치면 줄을 '가장 안쪽 블록 − 1단'으로 다시 맞춘다.
  // 블록 끝이 들여쓰기로만 정해져 어느 블록의 짝인지 모르므로, 바깥에 내어 쓴 줄까지 안쪽으로
  // 끌려간다. 파이썬에서는 내장 재정렬을 끄고 줄을 왼쪽으로 당길 때만 따른다.
  const usesBuiltinElectric = mode => mode !== 'python';

  function dedentElectricLine(instance) {
    const mode = instance.getMode();
    const ranges = instance.listSelections();
    // 내장 재정렬(triggerElectric)처럼 아래 커서부터, 같은 줄의 커서는 한 번만 맞춘다.
    for (let index = ranges.length - 1; index >= 0; index--) {
      const cursor = ranges[index].head;
      if (index > 0 && ranges[index - 1].head.line === cursor.line) continue;
      const text = instance.getLine(cursor.line);
      if (
        cursor.line === 0 ||
        !mode.electricInput?.test(text.slice(0, cursor.ch))
      )
        continue;
      const target = mode.indent(
        instance.getStateAfter(cursor.line - 1, true),
        text.trimStart(),
        text
      );
      const current = CodeMirror.countColumn(
        text.match(/^\s*/)[0],
        null,
        instance.getOption('tabSize')
      );
      if (typeof target === 'number' && target < current)
        instance.indentLine(cursor.line, target - current);
    }
  }

  function isDark() {
    return document.documentElement.getAttribute('data-theme') !== 'light';
  }

  function buildEditorOptions(mode) {
    return {
      value: '',
      mode: mode || DEFAULT_MODE,
      theme: isDark() ? 'dracula' : 'default',
      lineNumbers: true,
      autoCloseBrackets: true,
      matchBrackets: true,
      indentUnit: INDENT_WIDTH,
      tabSize: INDENT_WIDTH,
      indentWithTabs: true,
      electricChars: usesBuiltinElectric(mode || DEFAULT_MODE),
      lineWrapping: false,
      styleActiveLine: true,
      extraKeys: {
        'Ctrl-/': 'toggleComment',
        'Cmd-/': 'toggleComment',
        // 기본 Shift-Tab 은 indentAuto(줄 재정렬)다 — 내어쓰기로 바꾼다.
        'Shift-Tab': instance => instance.indentSelection('subtract'),
        // Esc 는 에디터에서 포커스를 뺀다 — Tab·Shift-Tab 은 들여쓰기가 소비한다.
        Esc: instance => instance.getInputField().blur(),
        // instance.getHints 를 참조해 언어 변경 후에도 올바른 목록 사용
        'Ctrl-Space': instance =>
          CodeMirror.showHint(instance, instance.getHints, {
            completeSingle: false,
          }),
      },
    };
  }

  function createEditor(id, mode) {
    const container = document.getElementById(id);
    if (!container) return;

    const editor = CodeMirror(container, buildEditorOptions(mode));

    // aria-describedby 는 조상에서 상속되지 않는다 — 포커스를 받는 textarea 에 직접 건다.
    editor
      .getInputField()
      .setAttribute('aria-describedby', `${id}-escape-help`);

    editor.getHints = createHintFunction(
      MODE_WORDS[mode || DEFAULT_MODE] || []
    );
    bindInputHandlers(editor);

    window.codeMirrorEditors[id] = editor;
    return editor;
  }

  /** 붙여넣은 들여쓰기를 탭으로 맞추고, 입력할 때 내어쓰기와 자동완성을 돌린다. */
  function bindInputHandlers(editor) {
    editor.on('beforeChange', (instance, change) => {
      if (change.origin === 'paste') {
        change.update(
          change.from,
          change.to,
          tabifyIndent(change.text.join('\n')).split('\n')
        );
      }
    });

    editor.on('inputRead', (instance, change) => {
      // 내장 재정렬(applyTextInput 의 inserted && !paste)처럼 붙여넣기와 글자 없는 입력(잘라내기·삭제)은 맞추지 않는다.
      if (
        !instance.getOption('electricChars') &&
        change.origin !== 'paste' &&
        change.text.join('\n')
      )
        dedentElectricLine(instance);
      if (!instance.state.completionActive && /\w/.test(change.text[0])) {
        CodeMirror.showHint(instance, instance.getHints, {
          completeSingle: false,
        });
      }
    });
  }

  window.getEditorValue = id => window.codeMirrorEditors[id]?.getValue() ?? '';
  window.setEditorValue = (id, value) => {
    const editor = window.codeMirrorEditors[id];
    if (!editor) return;
    editor.setValue(tabifyIndent(value ?? ''));
    setTimeout(() => editor.refresh(), 0);
  };
  window.switchEditorLanguage = (id, mode) => {
    const editor = window.codeMirrorEditors[id];
    if (!editor) return;
    editor.setOption('mode', mode);
    editor.setOption('electricChars', usesBuiltinElectric(mode));
    editor.getHints = createHintFunction(MODE_WORDS[mode] || []);
  };

  createEditor(
    'code-input',
    getReviewMode(document.getElementById('code-language')?.value)
  );
  createEditor(
    'pm-code',
    getRunMode(document.getElementById('pm-language')?.value)
  );
  createEditor(
    'scratch-code',
    getRunMode(document.getElementById('scratch-language')?.value)
  );

  document
    .getElementById('code-language')
    ?.addEventListener('change', event => {
      window.switchEditorLanguage(
        'code-input',
        getReviewMode(event.target.value)
      );
    });
  document.getElementById('pm-language')?.addEventListener('change', event => {
    window.switchEditorLanguage('pm-code', getRunMode(event.target.value));
  });
  // 연습장 언어 값은 뷰어와 같은 실행기 값이다.
  document
    .getElementById('scratch-language')
    ?.addEventListener('change', event => {
      window.switchEditorLanguage(
        'scratch-code',
        getRunMode(event.target.value)
      );
    });

  new MutationObserver(() => {
    const theme = isDark() ? 'dracula' : 'default';
    Object.values(window.codeMirrorEditors).forEach(editor =>
      editor.setOption('theme', theme)
    );
  }).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['data-theme'],
  });

  const modal = document.getElementById('problem-modal');
  if (modal) {
    new MutationObserver(() => {
      if (!modal.classList.contains('hidden')) {
        setTimeout(() => window.codeMirrorEditors['pm-code']?.refresh(), 50);
      }
    }).observe(modal, {attributes: true, attributeFilter: ['class']});
  }
})();
