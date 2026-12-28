/**
 * Quanta Tree Runner - Bộ giải mã & thực thi theo File Địa Chỉ (`quantaUIAddressMap.json`)
 */

import {
  collectVisibleContextSummaryImpl,
  type ElementDef,
  ensureTreeMapLoaded,
  extractDomDisabledReasonImpl,
  findForumPostCardImpl,
  findQGroupConversationItemImpl,
  getElementDefImpl,
  getZoneDefImpl,
  isTreeMapLoaded,
  resolveZoneChainImpl,
  type TreeExecOptions,
  type ZoneDef,
} from './quantaTreeRunnerMap';
import { ensureZoneOpenImpl } from './quantaTreeRunnerOpen';
import {
  clickAddressImpl,
  setAddressValueImpl,
  type TreeActionDeps,
  typeAddressImpl,
} from './quantaTreeRunnerActions';
import { selectDynamicItemImpl, waitForTargetImpl } from './quantaTreeRunnerWait';

export type { ElementDef, TreeExecOptions, ZoneDef };

export class QuantaTreeRunner {
  public static async ensureMapLoaded(): Promise<void> {
    return ensureTreeMapLoaded();
  }

  public static async preloadMap(): Promise<void> {
    return ensureTreeMapLoaded();
  }

  public static isMapLoaded(): boolean {
    return isTreeMapLoaded();
  }

  public static async getElementDefAsync(id: string): Promise<ElementDef | null> {
    await ensureTreeMapLoaded();
    return this.getElementDef(id);
  }

  public static getElementDef(id: string): ElementDef | null {
    return getElementDefImpl(id);
  }

  public static getZoneDef(zoneId: string): ZoneDef | null {
    return getZoneDefImpl(zoneId);
  }

  public static resolveZoneChain(zoneId: string): Array<{ id: string; def: ZoneDef }> {
    return resolveZoneChainImpl(zoneId);
  }

  public static findForumPostCard(opts: TreeExecOptions): HTMLElement | null {
    return findForumPostCardImpl(opts);
  }

  public static findQGroupConversationItem(opts: TreeExecOptions): HTMLElement | null {
    return findQGroupConversationItemImpl(opts);
  }

  public static async ensureZoneOpen(
    zoneId: string,
    opts: TreeExecOptions = {}
  ): Promise<{ ok: boolean; scopeRoot?: HTMLElement | null; error?: string }> {
    return ensureZoneOpenImpl(
      {
        resolveZoneChain: (z) => this.resolveZoneChain(z),
        findForumPostCard: (o) => this.findForumPostCard(o),
        findQGroupConversationItem: (o) => this.findQGroupConversationItem(o),
      },
      zoneId,
      opts
    );
  }

  public static collectVisibleContextSummary(): string {
    return collectVisibleContextSummaryImpl();
  }

  private static getActionDeps(): TreeActionDeps {
    return {
      getElementDef: (id) => this.getElementDef(id),
      ensureZoneOpen: (zoneId, opts) => this.ensureZoneOpen(zoneId, opts),
      collectVisibleContextSummary: () => this.collectVisibleContextSummary(),
      extractDomDisabledReason: (el) => extractDomDisabledReasonImpl(el),
    };
  }

  public static async clickAddress(
    elementId: string,
    opts: TreeExecOptions = {}
  ): Promise<{ ok: boolean; error?: string; popupBlocked?: boolean; href?: string }> {
    return clickAddressImpl(this.getActionDeps(), elementId, opts);
  }

  public static async typeAddress(
    elementId: string,
    text: string,
    opts: TreeExecOptions & { mode?: 'replace' | 'append' } = {}
  ): Promise<{ ok: boolean; error?: string }> {
    return typeAddressImpl(this.getActionDeps(), elementId, text, opts);
  }

  public static async setAddressValue(
    elementId: string,
    value: string | number | boolean,
    opts: TreeExecOptions & { checked?: boolean } = {}
  ): Promise<{ ok: boolean; error?: string }> {
    return setAddressValueImpl(this.getActionDeps(), elementId, value, opts);
  }

  public static async selectDynamicItem(
    targetOrId: string,
    matchQuery: string,
    opts: TreeExecOptions = {}
  ): Promise<{ ok: boolean; error?: string }> {
    return selectDynamicItemImpl(this.getActionDeps(), targetOrId, matchQuery, opts);
  }

  public static async waitForTarget(opts: {
    waitScreen?: string;
    waitZone?: string;
    selector?: string;
    text?: string;
    timeoutMs?: number;
    stallTimeoutMs?: number;
    onStatus?: TreeExecOptions['onStatus'];
  }): Promise<{ ok: boolean; error?: string; incidentTriggered?: boolean }> {
    return waitForTargetImpl(opts);
  }
}
