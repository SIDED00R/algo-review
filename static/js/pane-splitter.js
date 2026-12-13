// 분할 손잡이 — 두 패널 사이의 role="separator" 요소를 끌거나(포인터 캡처) 화살표 키로 움직여 첫 패널의
// 비율을 컨테이너의 CSS 변수(`NN%`)에 쓴다. 비율을 % 로 두므로 창 크기가 바뀌어도 레이아웃이 따라오고,
// 저장값도 화면 크기에 묶이지 않는다. 저장은 local-storage.js 의 readLocalStorage/writeLocalStorage 를 쓴다.
// 최소 크기는 CSS 가 실제로 지키고(clamp() 의 양 끝 — 상하 분할의 아래 패널은 낮은 창에서 min-height 가 지킨다),
// 여기서는 같은 수치로 aria-valuenow·저장값을 맞춘다(컨테이너가 첫 패널 최소보다 작으면 100 으로 막는다).
(function () {
  const KEY_STEP_PERCENT = 2;
  const PAGE_STEP_PERCENT = 10;

  function readSavedPercent(key) {
    const value = readLocalStorage(key, Infinity);
    return typeof value === 'number' && Number.isFinite(value) ? value : null;
  }

  class PaneSplitter {
    constructor(options) {
      this.handle = options.handle;
      this.container = options.container;
      this.isVertical = options.orientation === 'vertical';
      this.cssVariable = options.cssVariable;
      this.storageKey = options.storageKey;
      this.defaultPercent = options.defaultPercent;
      this.minPixels = options.minPixels;
      this.minRemainingPixels = options.minRemainingPixels;
      this.handleResize = options.handleResize;
      this.percent = options.defaultPercent;
      this.animationFrameId = 0;
      this.pendingPercent = null;
      // 잡은 순간 포인터와 분할선 사이 거리. 빼지 않으면 첫 움직임에 분할선이 포인터 자리로 튄다
      // (손잡이 폭·gap 만큼). 비율은 CSS clamp 와 같은 범위로 먼저 눌러 화면의 실제 위치와 맞춘다.
      this.grabOffsetPixels = 0;
    }

    // 컨테이너 content-box 의 축 방향 시작·길이. CSS 의 % 도 같은 상자를 기준으로 풀린다.
    measureContainer() {
      const rectangle = this.container.getBoundingClientRect();
      const style = getComputedStyle(this.container);
      if (this.isVertical) {
        const paddingStart = parseFloat(style.paddingLeft) || 0;
        const paddingEnd = parseFloat(style.paddingRight) || 0;
        return {
          startPixels: rectangle.left + paddingStart,
          sizePixels: rectangle.width - paddingStart - paddingEnd,
        };
      }
      const paddingStart = parseFloat(style.paddingTop) || 0;
      const paddingEnd = parseFloat(style.paddingBottom) || 0;
      return {
        startPixels: rectangle.top + paddingStart,
        sizePixels: rectangle.height - paddingStart - paddingEnd,
      };
    }

    clampPercent(value, sizePixels) {
      if (!(sizePixels > 0)) return value;
      const low = (this.minPixels / sizePixels) * 100;
      const high = 100 - (this.minRemainingPixels / sizePixels) * 100;
      // 두 최소 합이 컨테이너보다 크면(낮은 창) 범위가 비어 첫 패널 최소를 택한다 — 100% 는 넘기지 않는다
      // (aria-valuemax 가 100 이다).
      if (high <= low) return Math.min(low, 100);
      return Math.min(high, Math.max(low, value));
    }

    clampToContainer(value) {
      return this.clampPercent(value, this.measureContainer().sizePixels);
    }

    applyPercent(value, shouldPersist) {
      this.percent = value;
      this.container.style.setProperty(
        this.cssVariable,
        this.percent.toFixed(2) + '%'
      );
      this.handle.setAttribute(
        'aria-valuenow',
        String(Math.round(this.percent))
      );
      if (shouldPersist) writeLocalStorage(this.storageKey, this.percent);
      if (this.handleResize) this.handleResize();
    }

    applyPendingPercent() {
      if (this.pendingPercent === null) return;
      this.applyPercent(this.pendingPercent, false);
      this.pendingPercent = null;
    }

    // pointerup 뒤 lostpointercapture 가 한 번 더 오므로 is-dragging 으로 중복을 막는다.
    endDrag() {
      if (!this.handle.classList.contains('is-dragging')) return;
      this.handle.classList.remove('is-dragging');
      this.container.classList.remove('is-resizing');
      if (this.animationFrameId) {
        cancelAnimationFrame(this.animationFrameId);
        this.animationFrameId = 0;
      }
      this.applyPendingPercent();
      this.applyPercent(this.percent, true);
    }

    handlePointerDown(event) {
      if (event.button !== 0) return;
      // 텍스트 선택 시작과 호환 마우스 이벤트를 막는다 — 대신 포커스는 직접 준다.
      event.preventDefault();
      const {startPixels, sizePixels} = this.measureContainer();
      const position = this.isVertical ? event.clientX : event.clientY;
      this.grabOffsetPixels =
        position -
        (startPixels +
          (this.clampPercent(this.percent, sizePixels) / 100) * sizePixels);
      this.handle.setPointerCapture(event.pointerId);
      this.handle.classList.add('is-dragging');
      this.container.classList.add('is-resizing');
      this.handle.focus();
    }

    handlePointerMove(event) {
      if (!this.handle.hasPointerCapture(event.pointerId)) return;
      const {startPixels, sizePixels} = this.measureContainer();
      const position = this.isVertical ? event.clientX : event.clientY;
      this.pendingPercent = this.clampPercent(
        ((position - this.grabOffsetPixels - startPixels) / sizePixels) * 100,
        sizePixels
      );
      if (!this.animationFrameId) {
        this.animationFrameId = requestAnimationFrame(() => {
          this.animationFrameId = 0;
          this.applyPendingPercent();
        });
      }
    }

    // 키에 대응하는 목표 비율. 손잡이가 다루지 않는 키면 null.
    findKeyTargetPercent(key) {
      const decrease = this.isVertical ? 'ArrowLeft' : 'ArrowUp';
      const increase = this.isVertical ? 'ArrowRight' : 'ArrowDown';
      if (key === decrease) return this.percent - KEY_STEP_PERCENT;
      if (key === increase) return this.percent + KEY_STEP_PERCENT;
      if (key === 'PageUp') return this.percent - PAGE_STEP_PERCENT;
      if (key === 'PageDown') return this.percent + PAGE_STEP_PERCENT;
      if (key === 'Home') return 0;
      if (key === 'End') return 100;
      return null;
    }

    handleKeydown(event) {
      const targetPercent = this.findKeyTargetPercent(event.key);
      if (targetPercent === null) return;
      event.preventDefault();
      this.applyPercent(this.clampToContainer(targetPercent), true);
    }

    bindEvents() {
      const endDrag = () => this.endDrag();
      this.handle.addEventListener('pointerdown', event =>
        this.handlePointerDown(event)
      );
      this.handle.addEventListener('pointermove', event =>
        this.handlePointerMove(event)
      );
      this.handle.addEventListener('pointerup', endDrag);
      this.handle.addEventListener('pointercancel', endDrag);
      this.handle.addEventListener('lostpointercapture', endDrag);
      this.handle.addEventListener('keydown', event =>
        this.handleKeydown(event)
      );
      this.handle.addEventListener('dblclick', () =>
        this.applyPercent(this.clampToContainer(this.defaultPercent), true)
      );
    }
  }

  /**
   * @param {object} options
   * @param {HTMLElement} options.handle        role="separator", tabindex=0
   * @param {HTMLElement} options.container     비율의 기준(content-box)이자 CSS 변수를 받는 요소
   * @param {'vertical'|'horizontal'} options.orientation  vertical = 좌우 분할(손잡이가 세로 선)
   * @param {string} options.cssVariable        예: '--pm-left-w'
   * @param {string} options.storageKey         예: 'viewer:split:v1:left'
   * @param {number} options.defaultPercent
   * @param {number} options.minPixels          첫 패널 최소 px — CSS clamp() 의 첫 인자와 같다
   * @param {number} options.minRemainingPixels 둘째 패널 최소 px(손잡이·gap 포함) — clamp() 의 calc 와 같다
   * @param {function} [options.handleResize]   비율을 적용한 뒤(드래그 중 프레임당 1회)
   * @returns {{get: function(): number, set: function(number): void}|null}
   */
  function attachPaneSplitter(options) {
    if (!options.handle || !options.container) return null;
    const splitter = new PaneSplitter(options);
    splitter.handle.setAttribute('aria-valuemin', '0');
    splitter.handle.setAttribute('aria-valuemax', '100');
    // 모달이 hidden 이어도 CSS 변수는 먹는다 — 첫 열림부터 저장 비율이 적용된다.
    splitter.applyPercent(
      readSavedPercent(splitter.storageKey) ?? splitter.defaultPercent,
      false
    );
    splitter.bindEvents();
    return {
      get: () => splitter.percent,
      set: value =>
        splitter.applyPercent(splitter.clampToContainer(value), true),
    };
  }

  window.attachPaneSplitter = attachPaneSplitter;
})();
