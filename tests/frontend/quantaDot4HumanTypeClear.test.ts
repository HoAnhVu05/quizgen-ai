import { describe, expect, it } from 'vitest';
import { QuantaDOMOperator } from '../../src/services/quantaDOMOperator';
import { QuantaTreeRunner } from '../../src/services/quantaTreeRunner';

describe('Đợt 4 — QuantaDOMOperator.humanType clear bug (visual mode ON)', () => {
  it('clears an existing input value to empty string in replace mode even when visual mode is enabled', async () => {
    const input = document.createElement('input');
    input.type = 'text';
    input.value = '__CAP_PW_QG__';
    input.scrollIntoView = () => {};
    document.body.appendChild(input);

    const prevMode = QuantaDOMOperator.isVisualMode();
    QuantaDOMOperator.setVisualMode(true);
    try {
      const ok = await QuantaDOMOperator.humanType(input, '', { mode: 'replace', delayPerCharMs: 1 });
      expect(ok).toBe(true);
      expect(input.value).toBe('');
    } finally {
      QuantaDOMOperator.setVisualMode(prevMode);
      input.remove();
    }
  });

  it('selectDynamicItem does not type raw internal IDs like qg-... into search input before list hydrates', async () => {
    const origGetRect = HTMLElement.prototype.getBoundingClientRect;
    const origScroll = HTMLElement.prototype.scrollIntoView;
    HTMLElement.prototype.getBoundingClientRect = () =>
      ({ width: 200, height: 40, top: 0, left: 0, right: 200, bottom: 40, x: 0, y: 0, toJSON: () => ({}) } as DOMRect);
    HTMLElement.prototype.scrollIntoView = () => {};

    const search = document.createElement('input');
    search.setAttribute('data-testid', 'qgroup-search-input');
    search.type = 'text';
    document.body.appendChild(search);

    const prevMode = QuantaDOMOperator.isVisualMode();
    QuantaDOMOperator.setVisualMode(false);

    let clicked = false;
    const timer = setTimeout(() => {
      const item = document.createElement('button');
      item.setAttribute('data-testid', 'qgroup-conversation-item');
      item.setAttribute('data-group-id', 'qg-cap-hydrate-1');
      item.textContent = 'Nhóm Hydrate Test';
      item.addEventListener('click', () => { clicked = true; });
      document.body.appendChild(item);
    }, 80);

    try {
      const res = await QuantaTreeRunner.selectDynamicItem('[data-group-id]', 'qg-cap-hydrate-1');
      expect(res.ok).toBe(true);
      expect(search.value).toBe('');
      expect(clicked).toBe(true);
    } finally {
      clearTimeout(timer);
      QuantaDOMOperator.setVisualMode(prevMode);
      HTMLElement.prototype.getBoundingClientRect = origGetRect;
      HTMLElement.prototype.scrollIntoView = origScroll;
      search.remove();
      document.querySelector('[data-group-id="qg-cap-hydrate-1"]')?.remove();
    }
  });
});
