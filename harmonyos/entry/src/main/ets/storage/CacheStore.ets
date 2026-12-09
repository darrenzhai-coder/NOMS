/**
 * Offline cache (L1/L2/L3).
 * API 22 lacks PersistenceV2 globalConnect collection API, so JSON strings are
 * persisted through Preferences and decoded manually (§3.3 / §3.5).
 */
import { preferences } from '@kit.ArkData';
import { common } from '@kit.AbilityKit';
import { hilog } from '@kit.PerformanceAnalysisKit';
import { AppConfig } from '../common/AppConfig';

const DOMAIN: number = 0x1002;
const STORE_NAME: string = 'nom_cache';
const META_SUFFIX: string = '::meta';

/** Cache envelope persisted for every key. */
interface CacheEnvelope {
  savedAt: number;
  payload: string;
}

export class CacheEntry<T> {
  payload: T;
  savedAt: number;
  stale: boolean;
  offline: boolean;

  constructor(payload: T, savedAt: number, stale: boolean, offline: boolean) {
    this.payload = payload;
    this.savedAt = savedAt;
    this.stale = stale;
    this.offline = offline;
  }
}

export class CacheStore {
  private static store: preferences.Preferences | null = null;

  static async init(context: common.Context): Promise<void> {
    if (CacheStore.store !== null) {
      return;
    }
    try {
      CacheStore.store = await preferences.getPreferences(context, STORE_NAME);
    } catch (err) {
      hilog.error(DOMAIN, 'NOM', 'CacheStore init failed: %{public}s', JSON.stringify(err));
    }
  }

  static ready(): boolean {
    return CacheStore.store !== null;
  }

  static async put(key: string, payload: string): Promise<void> {
    if (CacheStore.store === null) {
      return;
    }
    const envelope: CacheEnvelope = { savedAt: Date.now(), payload: payload };
    await CacheStore.store.put(key, JSON.stringify(envelope));
    await CacheStore.store.flush();
  }

  static async get(key: string): Promise<CacheEnvelope | null> {
    if (CacheStore.store === null) {
      return null;
    }
    const raw: string = await CacheStore.store.get(key, '') as string;
    if (raw.length === 0) {
      return null;
    }
    try {
      return JSON.parse(raw) as CacheEnvelope;
    } catch (err) {
      return null;
    }
  }

  static async remove(key: string): Promise<void> {
    if (CacheStore.store === null) {
      return;
    }
    await CacheStore.store.delete(key);
    await CacheStore.store.flush();
  }

  static isStale(savedAt: number): boolean {
    const ageMs: number = Date.now() - savedAt;
    return ageMs > AppConfig.CACHE_STALE_ALERT_HOURS * 3600 * 1000;
  }

  static ageLabel(savedAt: number): string {
    const ageMinutes: number = Math.floor((Date.now() - savedAt) / 60000);
    if (ageMinutes < 1) {
      return '刚刚';
    }
    if (ageMinutes < 60) {
      return `${ageMinutes} 分钟前`;
    }
    const hours: number = Math.floor(ageMinutes / 60);
    if (hours < 24) {
      return `${hours} 小时前`;
    }
    return `${Math.floor(hours / 24)} 天前`;
  }

  static async clearSensitive(): Promise<void> {
    if (CacheStore.store === null) {
      return;
    }
    const keys: string[] = ['dashboard', 'equipment', 'warnings', 'kb', 'reports'];
    for (const key of keys) {
      await CacheStore.store.delete(key);
    }
    await CacheStore.store.flush();
  }

  static metaKey(key: string): string {
    return key + META_SUFFIX;
  }
}