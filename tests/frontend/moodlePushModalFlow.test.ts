// @vitest-environment jsdom
import React, { act } from 'react';
import { createRoot, Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const mockApiFetch = vi.fn();

vi.mock('../../src/services/apiClient', () => ({
  API_BASE: 'https://api.example.test/api/v1',
  default: { fetch: (...args: any[]) => mockApiFetch(...args) },
  apiClient: { fetch: (...args: any[]) => mockApiFetch(...args) },
}));

import { MoodlePushModal } from '../../src/components/questionbank/MoodlePushModal';
import { getInstitutionKey } from '../../src/components/questionbank/MoodleConnectionForm';

const INSTITUTIONS = [
  { domain: 'ut.edu.vn', name: 'UTH Courses', moodleUrl: 'https://courses.ut.edu.vn' },
  { domain: 'hoanhvu.id.vn', name: 'Courses-demo', moodleUrl: 'https://course-demo.hoanhvu.id.vn' },
];
const UTH_KEY = getInstitutionKey(INSTITUTIONS[0]);
const DEMO_KEY = getInstitutionKey(INSTITUTIONS[1]);

function makeJsonResponse(data: any, ok = true, status = 200) {
  return Promise.resolve({
    ok,
    status,
    json: () => Promise.resolve(data),
  });
}

function setNativeValue(el: HTMLInputElement | HTMLSelectElement, value: string) {
  const proto = el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
  setter?.call(el, value);
  el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? 'change' : 'input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
}

async function flushPromises(ticks = 5) {
  for (let i = 0; i < ticks; i++) {
    await Promise.resolve();
  }
}

describe('MoodlePushModal institution selection & switch flow', () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    (globalThis as any).IS_REACT_ACT_ENVIRONMENT = true;
    localStorage.clear();
    sessionStorage.clear();
    mockApiFetch.mockReset();
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);

    vi.stubGlobal(
      'fetch',
      vi.fn(() => makeJsonResponse({ institutions: INSTITUTIONS })),
    );
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
    vi.unstubAllGlobals();
  });

  async function renderModal() {
    await act(async () => {
      root.render(
        React.createElement(MoodlePushModal, {
          isOpen: true,
          onClose: () => {},
          examTitle: 'Đề kiểm tra',
          subjectName: 'Toán',
          questions: [],
          onShowToast: () => {},
        }),
      );
      await flushPromises();
    });
  }

  it('keeps Courses-demo selected and URL populated for fresh user without jumping back to UTH', async () => {
    mockApiFetch.mockImplementation((url: string) => {
      if (url.includes('/exams/moodle/connection')) return makeJsonResponse({ connected: false });
      return makeJsonResponse({});
    });

    await renderModal();

    const select = document.querySelector('[data-testid="qbank-moodle-institution-select"]') as HTMLSelectElement;
    const urlInput = document.querySelector('[data-testid="qbank-moodle-url-input"]') as HTMLInputElement;
    expect(select).toBeTruthy();
    expect(urlInput).toBeTruthy();
    expect(select.value).toBe(UTH_KEY);
    expect(urlInput.value).toBe('https://courses.ut.edu.vn');

    await act(async () => {
      setNativeValue(select, DEMO_KEY);
      await flushPromises();
    });

    expect(select.value).toBe(DEMO_KEY);
    expect(urlInput.value).toBe('https://course-demo.hoanhvu.id.vn');
    expect(mockApiFetch.mock.calls.filter(([u]) => String(u).includes('/exams/moodle/connection')).length).toBe(1);
  });

  it('allows switching from saved Courses-demo to UTH Courses without auto-relinking and supports cancel', async () => {
    mockApiFetch.mockImplementation((url: string) => {
      if (url.includes('/exams/moodle/connection')) {
        return makeJsonResponse({
          connected: true,
          moodleUrl: 'https://course-demo.hoanhvu.id.vn',
          institutionName: 'Courses-demo',
          username: 'giangvien',
          authMethod: 'credentials',
        });
      }
      if (url.includes('/exams/moodle/courses')) {
        return makeJsonResponse({
          moodleUrl: 'https://course-demo.hoanhvu.id.vn',
          courses: [{ id: 2, shortname: 'UTH-AI', fullname: 'Trí tuệ nhân tạo', categories: [{ id: 1, name: 'Default' }] }],
        });
      }
      return makeJsonResponse({});
    });

    await renderModal();
    expect(document.querySelector('[data-testid="qbank-moodle-switch-account-btn"]')).toBeTruthy();

    await act(async () => {
      (document.querySelector('[data-testid="qbank-moodle-switch-account-btn"]') as HTMLButtonElement).click();
      await flushPromises();
    });

    const select = document.querySelector('[data-testid="qbank-moodle-institution-select"]') as HTMLSelectElement;
    const urlInput = document.querySelector('[data-testid="qbank-moodle-url-input"]') as HTMLInputElement;
    expect(select.value).toBe(DEMO_KEY);

    await act(async () => {
      setNativeValue(select, UTH_KEY);
      await flushPromises();
    });

    expect(select.value).toBe(UTH_KEY);
    expect(urlInput.value).toBe('https://courses.ut.edu.vn');
    expect(document.querySelector('[data-testid="qbank-moodle-switch-account-btn"]')).toBeNull();
    expect(mockApiFetch.mock.calls.filter(([u]) => String(u).includes('/exams/moodle/connection')).length).toBe(1);

    await act(async () => {
      setNativeValue(urlInput, 'https://lms.custom.edu.vn');
      await flushPromises();
    });
    expect(select.value).toBe('__custom__');

    await act(async () => {
      (document.querySelector('[data-testid="qbank-moodle-cancel-switch-btn"]') as HTMLButtonElement).click();
      await flushPromises();
    });
    expect(document.querySelector('[data-testid="qbank-moodle-switch-account-btn"]')).toBeTruthy();
  });
});
