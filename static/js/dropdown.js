// 공용 드롭다운 — 화면의 모든 select 를 누르면 아래로 펼쳐지는 목록으로 그린다(WAI-ARIA select-only combobox).
// 원래 select 는 숨긴 채 값의 원본으로 남는다. 다른 스크립트는 지금처럼 select.value·change 이벤트·fillSelect(옵션 교체)·
// disabled 를 쓰고, 드롭다운은 그 변화를 따라 다시 그린다. 나중에 그려지는 select(기록 탭 필터 등)도 문서 감시로 잡는다.

const _DROPDOWN_TYPEAHEAD_MS = 500;
const _DROPDOWN_PAGE_STEP = 10;
const _dropdowns = new WeakSet();
let _dropdownSeq = 0;
let _closeOpenDropdown = null;      // 열린 드롭다운은 하나다 — 새로 열면 앞의 것을 닫는다

function _dropdownIcon(symbolId) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', `#${symbolId}`);
  svg.append(use);
  return svg;
}

// value·selectedIndex 대입은 이벤트가 없다 — 이 select 에만 접근자를 씌워 대입 뒤에 다시 그린다.
function _watchSelectValue(select, onChange) {
  for (const prop of ['value', 'selectedIndex']) {
    const native = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, prop);
    Object.defineProperty(select, prop, {
      configurable: true,
      get() { return native.get.call(this); },
      set(next) { native.set.call(this, next); onChange(); },
    });
  }
}

function enhanceSelect(select) {
  if (_dropdowns.has(select)) return;
  _dropdowns.add(select);
  const base = `dd-${select.id || ++_dropdownSeq}`;

  const wrap = document.createElement('div');
  wrap.className = 'dropdown';
  // 배치용 클래스(filter-fixed 등)는 감싸개가 받는다. .select 는 입력칸 모양이라 옮기지 않는다.
  for (const cls of select.classList) if (cls !== 'select') wrap.classList.add(cls);

  const trigger = document.createElement('button');
  trigger.type = 'button';
  trigger.className = 'dropdown-trigger';
  trigger.setAttribute('role', 'combobox');
  trigger.setAttribute('aria-haspopup', 'listbox');
  trigger.setAttribute('aria-expanded', 'false');
  trigger.setAttribute('aria-controls', `${base}-list`);
  const valueText = document.createElement('span');
  valueText.className = 'dropdown-value';
  trigger.append(valueText, _dropdownIcon('i-caret'));

  const list = document.createElement('ul');
  list.className = 'dropdown-menu';
  list.id = `${base}-list`;
  list.setAttribute('role', 'listbox');
  list.hidden = true;

  // 이름은 select 의 label 을 그대로 쓴다 — label 클릭도 트리거로 보낸다(숨은 select 는 포커스를 못 받는다).
  const label = select.labels?.[0];
  if (label) {
    if (!label.id) label.id = `${base}-label`;
    trigger.setAttribute('aria-labelledby', label.id);
    list.setAttribute('aria-labelledby', label.id);
    label.addEventListener('click', e => { e.preventDefault(); trigger.focus(); });
  } else if (select.hasAttribute('aria-label')) {
    trigger.setAttribute('aria-label', select.getAttribute('aria-label'));
    list.setAttribute('aria-label', select.getAttribute('aria-label'));
  }
  const describedBy = select.getAttribute('aria-describedby');
  if (describedBy) trigger.setAttribute('aria-describedby', describedBy);

  select.before(wrap);
  wrap.append(select, trigger, list);
  select.hidden = true;

  let items = [];       // 보이는 option 과 그 li
  let active = -1;
  let typed = '';
  let typedAt = 0;

  const isOpen = () => !list.hidden;

  function renderItems() {
    items = [...select.options].filter(opt => !opt.hidden).map(opt => {
      const li = document.createElement('li');
      li.id = `${base}-opt-${opt.index}`;
      li.className = 'dropdown-item';
      li.setAttribute('role', 'option');
      li.setAttribute('aria-selected', String(opt.selected));
      if (opt.disabled) li.setAttribute('aria-disabled', 'true');
      const text = document.createElement('span');
      text.textContent = opt.textContent;
      li.append(_dropdownIcon('i-check'), text);
      return { opt, li };
    });
    list.replaceChildren(...items.map(item => item.li));
  }

  function sync() {
    valueText.textContent = select.selectedOptions[0]?.textContent ?? '';
    trigger.disabled = select.disabled;
    if (select.disabled && isOpen()) close();
    if (isOpen()) {
      renderItems();
      setActive(Math.max(0, items.findIndex(item => item.opt.selected)));
    }
  }

  function setActive(index) {
    if (!items.length) return;
    active = Math.min(Math.max(index, 0), items.length - 1);
    items.forEach((item, i) => item.li.classList.toggle('is-active', i === active));
    const li = items[active].li;
    trigger.setAttribute('aria-activedescendant', li.id);
    // 목록 안에서만 스크롤한다 — scrollIntoView 는 페이지까지 움직인다.
    if (li.offsetTop < list.scrollTop) list.scrollTop = li.offsetTop;
    else if (li.offsetTop + li.offsetHeight > list.scrollTop + list.clientHeight) {
      list.scrollTop = li.offsetTop + li.offsetHeight - list.clientHeight;
    }
  }

  function onOutsidePointer(e) {
    if (!wrap.contains(e.target)) close();
  }

  function open() {
    if (select.disabled || isOpen()) return;
    _closeOpenDropdown?.();
    renderItems();
    list.hidden = false;
    wrap.classList.add('is-open');
    trigger.setAttribute('aria-expanded', 'true');
    setActive(Math.max(0, items.findIndex(item => item.opt.selected)));
    _closeOpenDropdown = close;
    document.addEventListener('pointerdown', onOutsidePointer, true);
  }

  function close() {
    if (!isOpen()) return;
    list.hidden = true;
    wrap.classList.remove('is-open');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.removeAttribute('aria-activedescendant');
    if (_closeOpenDropdown === close) _closeOpenDropdown = null;
    document.removeEventListener('pointerdown', onOutsidePointer, true);
  }

  function choose(index) {
    const item = items[index];
    if (!item || item.opt.disabled) return;
    const changed = !item.opt.selected;
    select.value = item.opt.value;
    close();
    trigger.focus();
    // 네이티브 select 와 같은 순서로 알린다 — 듣는 쪽은 지금처럼 select 의 change 를 받는다.
    if (changed) {
      select.dispatchEvent(new Event('input', { bubbles: true }));
      select.dispatchEvent(new Event('change', { bubbles: true }));
    }
  }

  // 글자를 치면 그 글자로 시작하는 항목으로 간다. 이어 치면 앞 글자와 합쳐 찾는다.
  function typeahead(key) {
    const now = Date.now();
    typed = now - typedAt > _DROPDOWN_TYPEAHEAD_MS ? key : typed + key;
    typedAt = now;
    const needle = typed.toLowerCase();
    const start = typed.length === 1 ? active + 1 : active;
    const order = items.map((_, i) => (start + i) % items.length);
    const hit = order.find(i => items[i].opt.textContent.trim().toLowerCase().startsWith(needle));
    return hit ?? -1;
  }

  trigger.addEventListener('click', e => {
    // 키보드로 생긴 click(detail 0)은 keydown 이 이미 처리했다.
    if (e.detail === 0) return;
    if (isOpen()) close(); else open();
  });

  trigger.addEventListener('keydown', e => {
    const key = e.key;
    if (!isOpen()) {
      if (['ArrowDown', 'ArrowUp', 'Enter', ' ', 'Home', 'End'].includes(key)) {
        e.preventDefault();
        open();
        if (key === 'Home') setActive(0);
        if (key === 'End') setActive(items.length - 1);
      } else if (key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
        open();
        const hit = typeahead(key);
        if (hit !== -1) setActive(hit);
      }
      return;
    }
    if (key === 'Escape') {
      // 열린 목록만 닫는다 — 바깥 모달의 Esc 처리까지 가지 않게 막는다.
      e.preventDefault();
      e.stopPropagation();
      close();
    } else if (key === 'Tab') {
      close();
    } else if (key === 'Enter' || key === ' ' || (key === 'ArrowUp' && e.altKey)) {
      e.preventDefault();
      choose(active);
    } else if (key === 'ArrowDown') {
      e.preventDefault(); setActive(active + 1);
    } else if (key === 'ArrowUp') {
      e.preventDefault(); setActive(active - 1);
    } else if (key === 'Home') {
      e.preventDefault(); setActive(0);
    } else if (key === 'End') {
      e.preventDefault(); setActive(items.length - 1);
    } else if (key === 'PageDown') {
      e.preventDefault(); setActive(active + _DROPDOWN_PAGE_STEP);
    } else if (key === 'PageUp') {
      e.preventDefault(); setActive(active - _DROPDOWN_PAGE_STEP);
    } else if (key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
      const hit = typeahead(key);
      if (hit !== -1) setActive(hit);
    }
  });

  // 항목을 누르는 동안 트리거가 포커스를 잃지 않게 한다 — 포커스가 목록으로 가면 aria-activedescendant 가 끊긴다.
  list.addEventListener('pointerdown', e => e.preventDefault());
  list.addEventListener('click', e => {
    const li = e.target.closest('.dropdown-item');
    if (li) choose(items.findIndex(item => item.li === li));
  });
  list.addEventListener('pointermove', e => {
    const li = e.target.closest('.dropdown-item');
    const index = items.findIndex(item => item.li === li);
    if (index !== -1 && index !== active) setActive(index);
  });

  _watchSelectValue(select, sync);
  select.addEventListener('change', sync);
  // 옵션 교체(fillSelect)·숨김(SQL 전용 언어)·disabled 를 따라 그린다.
  new MutationObserver(sync).observe(select, {
    childList: true, subtree: true, attributes: true, attributeFilter: ['disabled', 'hidden', 'label'],
  });
  sync();
}

function enhanceSelects(root) {
  if (root instanceof HTMLSelectElement) enhanceSelect(root);
  else root.querySelectorAll?.('select').forEach(enhanceSelect);
}

enhanceSelects(document);
// 기록 탭 필터처럼 나중에 innerHTML 로 그려지는 select 도 같은 드롭다운으로 바꾼다.
new MutationObserver(records => {
  for (const record of records) record.addedNodes.forEach(node => enhanceSelects(node));
}).observe(document.body, { childList: true, subtree: true });
