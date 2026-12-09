/**
 * Sensitive local storage.
 * API 22 has no HUKS group keys, so each module keeps its own key material.
 * The platform Asset Store (backed by HUKS) is used instead of raw HUKS
 * sessions to avoid exposing key material to application code (SEC-HM-02/03).
 */
import { asset } from '@kit.AssetStoreKit';
import { util } from '@kit.ArkTS';
import { hilog } from '@kit.PerformanceAnalysisKit';

const DOMAIN: number = 0x1001;
const ALIAS_PREFIX: string = 'nom_hm_';

export class SecureStore {
  private static encode(text: string): Uint8Array {
    return new util.TextEncoder().encodeInto(text);
  }

  private static decode(value: asset.Value | undefined): string {
    if (value === undefined) {
      return '';
    }
    if (value instanceof Uint8Array) {
      return new util.TextDecoder().decodeToString(value);
    }
    return '';
  }

  private static aliasQuery(key: string): asset.AssetMap {
    const query: asset.AssetMap = new Map();
    query.set(asset.Tag.ALIAS, SecureStore.encode(ALIAS_PREFIX + key));
    query.set(asset.Tag.RETURN_TYPE, asset.ReturnType.ALL);
    return query;
  }

  static async put(key: string, value: string): Promise<void> {
    await SecureStore.remove(key);
    const attrs: asset.AssetMap = new Map();
    attrs.set(asset.Tag.ALIAS, SecureStore.encode(ALIAS_PREFIX + key));
    attrs.set(asset.Tag.SECRET, SecureStore.encode(value));
    attrs.set(asset.Tag.ACCESSIBILITY, asset.Accessibility.DEVICE_FIRST_UNLOCKED);
    try {
      await asset.add(attrs);
    } catch (err) {
      hilog.error(DOMAIN, 'NOM', 'SecureStore.put failed: %{public}s', JSON.stringify(err));
    }
  }

  static async get(key: string): Promise<string> {
    try {
      const rows: Array<asset.AssetMap> = await asset.query(SecureStore.aliasQuery(key));
      if (rows.length === 0) {
        return '';
      }
      return SecureStore.decode(rows[0].get(asset.Tag.SECRET));
    } catch (err) {
      return '';
    }
  }

  static async remove(key: string): Promise<void> {
    try {
      await asset.remove(SecureStore.aliasQuery(key));
    } catch (err) {
      // NOT_FOUND is expected when the key has never been written.
    }
  }

  static async clearAll(keys: string[]): Promise<void> {
    for (const key of keys) {
      await SecureStore.remove(key);
    }
  }
}