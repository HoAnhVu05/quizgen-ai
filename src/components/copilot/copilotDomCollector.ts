import { QuantaDOMOperator } from '../../services/quantaDOMOperator';

export interface VisibleDomIdsSnapshot {
  visibleTestIds: string[];
  disabledTestIds: string[];
}

/**
 * Thu thập nhanh danh sách `data-testid` đang hiển thị và bị khóa trên DOM hiện tại
 * (loại trừ khung UI của chính Quanta Copilot), giới hạn số lượng để tối ưu hiệu năng.
 */
export function collectVisibleTestIds(
  maxVisible = 120,
  maxDisabled = 60
): VisibleDomIdsSnapshot {
  if (typeof document === 'undefined') {
    return { visibleTestIds: [], disabledTestIds: [] };
  }

  const visibleSet = new Set<string>();
  const disabledSet = new Set<string>();
  const nodes = document.querySelectorAll<HTMLElement>('[data-testid]');

  for (let i = 0; i < nodes.length; i++) {
    if (visibleSet.size >= maxVisible && disabledSet.size >= maxDisabled) {
      break;
    }
    const el = nodes[i];
    const testId = el.getAttribute('data-testid')?.trim();
    if (!testId || QuantaDOMOperator.isInsideCopilotUI(el)) {
      continue;
    }

    const alreadyVisible = visibleSet.has(testId);
    const alreadyDisabled = disabledSet.has(testId);
    if (alreadyVisible && !alreadyDisabled) {
      continue;
    }

    if (!QuantaDOMOperator.isVisible(el)) {
      continue;
    }

    if (!alreadyVisible && visibleSet.size < maxVisible) {
      visibleSet.add(testId);
    }

    if (QuantaDOMOperator.isElementDisabled(el)) {
      if (!alreadyDisabled && disabledSet.size < maxDisabled) {
        disabledSet.add(testId);
      }
    } else if (alreadyDisabled) {
      disabledSet.delete(testId);
    }
  }

  return {
    visibleTestIds: Array.from(visibleSet),
    disabledTestIds: Array.from(disabledSet),
  };
}
