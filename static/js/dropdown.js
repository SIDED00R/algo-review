// 공용 드롭다운 — 화면의 모든 select 를 누르면 아래로 펼쳐지는 목록으로 그린다(WAI-ARIA select-only combobox).
// 원래 select 는 숨긴 채 값의 원본으로 남는다. 다른 스크립트는 지금처럼 select.value·change 이벤트·fillSelect(옵션 교체)·
// disabled 를 쓰고, 드롭다운은 그 변화를 따라 다시 그린다. 나중에 그려지는 select(기록 탭 필터 등)도 문서 감시로 잡는다.

const _DROPDOWN_TYPEAHEAD_MILLISECONDS = 500;
const _DROPDOWN_PAGE_STEP = 10;
const _enhancedSelects = new WeakSet();
let _dropdownSeq = 0;
let _openDropdown = null; // 열린 드롭다운은 하나다 — 새로 열면 앞의 것을 닫는다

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
  for (const property of ['value', 'selectedIndex']) {
    const native = Object.getOwnPropertyDescriptor(
      HTMLSelectElement.prototype,
      property
    );
    Object.defineProperty(select, property, {
      configurable: true,
      get() {
        return native.get.call(this);
      },
      set(next) {
        native.set.call(this, next);
        onChange();
      },
    });
  }
}

const _isTypeaheadKey = event =>
  event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey;

class Dropdown {
  constructor(select) {
    this.select = select;
    this.base = `dd-${select.id || ++_dropdownSeq}`;
    this.items = []; // 보이는 option 과 그 li
    this.active = -1;
    this.typed = '';
    this.typedAt = 0;
    // 리스너로 넘기는 함수는 한 번만 묶어 둔다 — 붙인 것과 같은 참조여야 뗄 수 있다.
    this.sync = this.sync.bind(this);
    this.onOutsidePointer = this.onOutsidePointer.bind(this);
    this.build();
    this.bindEvents();
    this.sync();
  }

  build() {
    this.wrap = document.createElement('div');
    this.wrap.className = 'dropdown';
    // 배치용 클래스(filter-fixed 등)는 감싸개가 받는다. .select 는 입력칸 모양이라 옮기지 않는다.
    for (const className of this.select.classList)
      if (className !== 'select') this.wrap.classList.add(className);

    this.trigger = document.createElement('button');
    this.trigger.type = 'button';
    this.trigger.className = 'dropdown-trigger';
    this.trigger.setAttribute('role', 'combobox');
    this.trigger.setAttribute('aria-haspopup', 'listbox');
    this.trigger.setAttribute('aria-expanded', 'false');
    this.trigger.setAttribute('aria-controls', `${this.base}-list`);
    this.valueText = document.createElement('span');
    this.valueText.className = 'dropdown-value';
    // 선택지 이름을 모두 숨겨 값과 한 칸에 겹친다 — 내용 폭으로 놓인 트리거는 가장 긴 선택지보다 좁아지지 않는다.
    this.sizer = document.createElement('span');
    this.sizer.className = 'dropdown-sizer';
    this.sizer.setAttribute('aria-hidden', 'true');
    const label = document.createElement('span');
    label.className = 'dropdown-label';
    label.append(this.valueText, this.sizer);
    this.trigger.append(label, _dropdownIcon('i-caret'));

    this.list = document.createElement('ul');
    this.list.className = 'dropdown-menu';
    this.list.id = `${this.base}-list`;
    this.list.setAttribute('role', 'listbox');
    this.list.hidden = true;

    this.copyAccessibleName();
    this.select.before(this.wrap);
    this.wrap.append(this.select, this.trigger, this.list);
    this.select.hidden = true;
  }

  // 이름은 select 의 label 을 그대로 쓴다 — label 클릭도 트리거로 보낸다(숨은 select 는 포커스를 못 받는다).
  copyAccessibleName() {
    const label = this.select.labels?.[0];
    if (label) {
      if (!label.id) label.id = `${this.base}-label`;
      this.trigger.setAttribute('aria-labelledby', label.id);
      this.list.setAttribute('aria-labelledby', label.id);
      label.addEventListener('click', event => {
        event.preventDefault();
        this.trigger.focus();
      });
    } else if (this.select.hasAttribute('aria-label')) {
      this.trigger.setAttribute(
        'aria-label',
        this.select.getAttribute('aria-label')
      );
      this.list.setAttribute(
        'aria-label',
        this.select.getAttribute('aria-label')
      );
    }
    const describedBy = this.select.getAttribute('aria-describedby');
    if (describedBy) this.trigger.setAttribute('aria-describedby', describedBy);
  }

  bindEvents() {
    this.trigger.addEventListener('click', event => {
      // 키보드로 생긴 click(detail 0)은 keydown 이 이미 처리했다.
      if (event.detail === 0) return;
      if (this.isOpen()) this.close();
      else this.open();
    });
    this.trigger.addEventListener('keydown', event => {
      if (this.isOpen()) this.onOpenKeydown(event);
      else this.onClosedKeydown(event);
    });
    // 항목을 누르는 동안 트리거가 포커스를 잃지 않게 한다 — 포커스가 목록으로 가면 aria-activedescendant 가 끊긴다.
    this.list.addEventListener('pointerdown', event => event.preventDefault());
    this.list.addEventListener('click', event => {
      const index = this.indexOfItem(event.target);
      if (index !== -1) this.choose(index);
    });
    this.list.addEventListener('pointermove', event => {
      const index = this.indexOfItem(event.target);
      if (index !== -1 && index !== this.active) this.setActive(index);
    });
    _watchSelectValue(this.select, this.sync);
    this.select.addEventListener('change', this.sync);
    // 옵션 교체(fillSelect)·숨김(SQL 전용 언어)·disabled 를 따라 그린다.
    new MutationObserver(this.sync).observe(this.select, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ['disabled', 'hidden'],
    });
  }

  isOpen() {
    return !this.list.hidden;
  }

  indexOfItem(target) {
    const li = target.closest('.dropdown-item');
    return this.items.findIndex(item => item.li === li);
  }

  selectedIndex() {
    return Math.max(
      0,
      this.items.findIndex(item => item.option.selected)
    );
  }

  renderItems() {
    this.items = [...this.select.options]
      .filter(option => !option.hidden)
      .map(option => {
        const li = document.createElement('li');
        li.id = `${this.base}-opt-${option.index}`;
        li.className = 'dropdown-item';
        li.setAttribute('role', 'option');
        li.setAttribute('aria-selected', String(option.selected));
        if (option.disabled) li.setAttribute('aria-disabled', 'true');
        const text = document.createElement('span');
        text.textContent = option.textContent;
        li.append(text, _dropdownIcon('i-check'));
        return {option, li};
      });
    this.list.replaceChildren(...this.items.map(item => item.li));
  }

  sync() {
    this.valueText.textContent =
      this.select.selectedOptions[0]?.textContent ?? '';
    this.sizer.replaceChildren(
      ...[...this.select.options]
        .filter(option => !option.hidden)
        .map(option => {
          const span = document.createElement('span');
          span.textContent = option.textContent;
          return span;
        })
    );
    this.trigger.disabled = this.select.disabled;
    if (this.select.disabled && this.isOpen()) this.close();
    if (this.isOpen()) {
      this.renderItems();
      this.setActive(this.selectedIndex());
    }
  }

  setActive(index) {
    if (!this.items.length) return;
    this.active = Math.min(Math.max(index, 0), this.items.length - 1);
    this.items.forEach((item, i) =>
      item.li.classList.toggle('is-active', i === this.active)
    );
    const li = this.items[this.active].li;
    this.trigger.setAttribute('aria-activedescendant', li.id);
    // 목록 안에서만 스크롤한다 — scrollIntoView 는 페이지까지 움직인다.
    if (li.offsetTop < this.list.scrollTop) this.list.scrollTop = li.offsetTop;
    else if (
      li.offsetTop + li.offsetHeight >
      this.list.scrollTop + this.list.clientHeight
    ) {
      this.list.scrollTop =
        li.offsetTop + li.offsetHeight - this.list.clientHeight;
    }
  }

  onOutsidePointer(event) {
    if (!this.wrap.contains(event.target)) this.close();
  }

  open() {
    if (this.select.disabled || this.isOpen()) return;
    _openDropdown?.close();
    this.renderItems();
    this.list.hidden = false;
    this.wrap.classList.add('is-open');
    this.trigger.setAttribute('aria-expanded', 'true');
    this.setActive(this.selectedIndex());
    _openDropdown = this;
    document.addEventListener('pointerdown', this.onOutsidePointer, true);
  }

  close() {
    if (!this.isOpen()) return;
    this.list.hidden = true;
    this.wrap.classList.remove('is-open');
    this.trigger.setAttribute('aria-expanded', 'false');
    this.trigger.removeAttribute('aria-activedescendant');
    if (_openDropdown === this) _openDropdown = null;
    document.removeEventListener('pointerdown', this.onOutsidePointer, true);
  }

  choose(index) {
    const item = this.items[index];
    if (!item || item.option.disabled) return;
    const changed = !item.option.selected;
    // 먼저 닫는다 — 열린 채 값을 넣으면 다시 그리기가 누른 항목을 문서에서 떼어, 같은 click 을
    // 받는 바깥 클릭 판정(GitHub 팝오버 등)이 목록 밖 클릭으로 읽는다.
    this.close();
    this.select.value = item.option.value;
    this.trigger.focus();
    // 네이티브 select 와 같은 순서로 알린다 — 듣는 쪽은 지금처럼 select 의 change 를 받는다.
    if (changed) {
      this.select.dispatchEvent(new Event('input', {bubbles: true}));
      this.select.dispatchEvent(new Event('change', {bubbles: true}));
    }
  }

  // 글자를 치면 그 글자로 시작하는 항목으로 간다. 이어 치면 앞 글자와 합쳐 찾는다.
  typeahead(key) {
    const now = Date.now();
    this.typed =
      now - this.typedAt > _DROPDOWN_TYPEAHEAD_MILLISECONDS
        ? key
        : this.typed + key;
    this.typedAt = now;
    const needle = this.typed.toLowerCase();
    const start = this.typed.length === 1 ? this.active + 1 : this.active;
    const order = this.items.map((_, i) => (start + i) % this.items.length);
    const hit = order.find(i =>
      this.items[i].option.textContent.trim().toLowerCase().startsWith(needle)
    );
    if (hit !== undefined) this.setActive(hit);
  }

  onClosedKeydown(event) {
    const key = event.key;
    if (['ArrowDown', 'ArrowUp', 'Enter', ' ', 'Home', 'End'].includes(key)) {
      event.preventDefault();
      this.open();
      if (key === 'Home') this.setActive(0);
      if (key === 'End') this.setActive(this.items.length - 1);
    } else if (_isTypeaheadKey(event)) {
      this.open();
      this.typeahead(key);
    }
  }

  onOpenKeydown(event) {
    const key = event.key;
    const step = {
      ArrowDown: 1,
      ArrowUp: -1,
      PageDown: _DROPDOWN_PAGE_STEP,
      PageUp: -_DROPDOWN_PAGE_STEP,
    }[key];
    if (key === 'Escape') {
      // 열린 목록만 닫는다 — 바깥 모달의 Esc 처리까지 가지 않게 막는다.
      event.preventDefault();
      event.stopPropagation();
      this.close();
    } else if (key === 'Tab') {
      this.close();
    } else if (
      key === 'Enter' ||
      key === ' ' ||
      (key === 'ArrowUp' && event.altKey)
    ) {
      event.preventDefault();
      this.choose(this.active);
    } else if (step !== undefined || key === 'Home' || key === 'End') {
      event.preventDefault();
      if (key === 'Home') this.setActive(0);
      else if (key === 'End') this.setActive(this.items.length - 1);
      else this.setActive(this.active + step);
    } else if (_isTypeaheadKey(event)) {
      this.typeahead(key);
    }
  }
}

function enhanceSelects(root) {
  const selects =
    root instanceof HTMLSelectElement
      ? [root]
      : [...(root.querySelectorAll?.('select') ?? [])];
  for (const select of selects) {
    if (_enhancedSelects.has(select)) continue;
    _enhancedSelects.add(select);
    new Dropdown(select);
  }
}

enhanceSelects(document);
// 기록 탭 필터처럼 나중에 innerHTML 로 그려지는 select 도 같은 드롭다운으로 바꾼다.
new MutationObserver(records => {
  for (const record of records)
    record.addedNodes.forEach(node => enhanceSelects(node));
}).observe(document.body, {childList: true, subtree: true});
