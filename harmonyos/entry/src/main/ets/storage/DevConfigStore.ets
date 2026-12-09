/**
 * 联调环境配置（仅测试用途，不参与生产部署）。
 * 与 CacheStore 分离：这里是「配置」，不是业务缓存，登出清理敏感缓存时
 * 不得清除；Preferences 名称固定为 nom_dev_config。
 *
 * AppStorage 键（与 AppConfig.DEV_MOCK_KEY / DEV_BASE_URL_KEY 一致）：
 *   dev.mockMode  boolean  是否使用 Mock 服务
 *   dev.baseUrl   string   真实后端基地址
 */
import { preferences } from '@kit.ArkData';
import { common } from '@kit.AbilityKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { hilog } from '@kit.PerformanceAnalysisKit';
import { AppConfig } from '../common/AppConfig';

const DOMAIN: number = 0x1005;
const STORE_NAME: string = 'nom_dev_config';
const KEY_MOCK_MODE: string = 'mockMode';
const KEY_BASE_URL: string = 'baseUrl';

export class DevConfigStore {
  private static store: preferences.Preferences | null = null;

  /** 打开 Preferences（幂等）。 */
  static async init(context: common.Context): Promise<void> {
    if (DevConfigStore.store !== null) {
      return;
    }
    try {
      DevConfigStore.store = await preferences.getPreferences(context, STORE_NAME);
    } catch (err) {
      const error: BusinessError = err as BusinessError;
      hilog.error(DOMAIN, 'NOM', 'DevConfigStore init failed: %{public}s', error.message);
    }
  }

  private static apply(mockMode: boolean, baseUrl: string): void {
    AppStorage.setOrCreate(AppConfig.DEV_MOCK_KEY, mockMode);
    AppStorage.setOrCreate(AppConfig.DEV_BASE_URL_KEY, baseUrl);
  }

  /**
   * 读取已保存的联调配置并写入 AppStorage。
   * 未初始化或读取失败时回退 AppConfig 默认值（不抛异常，启动流程不被阻断）。
   */
  static async load(): Promise<void> {
    if (DevConfigStore.store === null) {
      DevConfigStore.apply(AppConfig.MOCK_MODE, AppConfig.DEFAULT_BASE_URL);
      return;
    }
    try {
      const rawMock: string = await DevConfigStore.store.get(KEY_MOCK_MODE, '') as string;
      const rawUrl: string = await DevConfigStore.store.get(KEY_BASE_URL, '') as string;
      const mockMode: boolean = rawMock.length === 0 ? AppConfig.MOCK_MODE : rawMock === 'true';
      const baseUrl: string = rawUrl.length === 0 ? AppConfig.DEFAULT_BASE_URL : rawUrl;
      DevConfigStore.apply(mockMode, baseUrl);
    } catch (err) {
      const error: BusinessError = err as BusinessError;
      hilog.error(DOMAIN, 'NOM', 'DevConfigStore load failed: %{public}s', error.message);
      DevConfigStore.apply(AppConfig.MOCK_MODE, AppConfig.DEFAULT_BASE_URL);
    }
  }

  /** 持久化并立即更新 AppStorage；持久化失败抛出 Error 由页面提示。 */
  static async save(mockMode: boolean, baseUrl: string): Promise<void> {
    DevConfigStore.apply(mockMode, baseUrl);
    if (DevConfigStore.store === null) {
      return;
    }
    try {
      await DevConfigStore.store.put(KEY_MOCK_MODE, mockMode ? 'true' : 'false');
      await DevConfigStore.store.put(KEY_BASE_URL, baseUrl);
      await DevConfigStore.store.flush();
    } catch (err) {
      const error: BusinessError = err as BusinessError;
      hilog.error(DOMAIN, 'NOM', 'DevConfigStore save failed: %{public}s', error.message);
      throw new Error(`配置写入失败：${error.message}`);
    }
  }

  /** 优先取 AppStorage，缺省回退 AppConfig 默认值。 */
  static currentMockMode(): boolean {
    const value: boolean | undefined = AppStorage.get<boolean>(AppConfig.DEV_MOCK_KEY);
    return value === undefined ? AppConfig.MOCK_MODE : value;
  }

  static currentBaseUrl(): string {
    const value: string | undefined = AppStorage.get<string>(AppConfig.DEV_BASE_URL_KEY);
    if (value === undefined || value.length === 0) {
      return AppConfig.DEFAULT_BASE_URL;
    }
    return value;
  }
}