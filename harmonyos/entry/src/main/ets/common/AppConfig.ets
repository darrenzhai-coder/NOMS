/**
 * NOM HarmonyOS runtime configuration.
 * Base URL is injected at build time through build-profile.json5 or a static
 * settings page. Cleartext HTTP is only allowed when MOCK_MODE is enabled.
 */
export class AppConfig {
  static readonly APP_NAME: string = 'NOM 鸿蒙端';
  static readonly APP_VERSION: string = '1.0.0';
  static readonly API_VERSION: string = 'v1';

  /** Default backend endpoint (production/联调). */
  static readonly DEFAULT_BASE_URL: string = 'http://127.0.0.1:8080';

  /** Mock server endpoint (H0-H3 development). */
  static readonly MOCK_BASE_URL: string = 'http://127.0.0.1:8787';

  /** Toggle mock transport. Acts as the default when AppStorage has no value. */
  static MOCK_MODE: boolean = false;

  /** AppStorage keys written by storage/DevConfigStore (联调环境切换). */
  static readonly DEV_MOCK_KEY: string = 'dev.mockMode';
  static readonly DEV_BASE_URL_KEY: string = 'dev.baseUrl';

  static readonly CONNECT_TIMEOUT_MS: number = 10000;
  static readonly READ_TIMEOUT_MS: number = 30000;

  static readonly SESSION_FOREGROUND_MINUTES: number = 30;
  static readonly SESSION_BACKGROUND_MINUTES: number = 15;

  static readonly CACHE_STALE_ALERT_HOURS: number = 2;
  static readonly LIST_PAGE_SIZE: number = 20;

  static readonly COMPLIANCE_NOTICE: string =
    '本系统为运维辅助决策系统，不参与安全级保护、联锁、自动停机。' +
      '所有诊断结论仅供参考，运行决策须由授权运行人员依据正式规程做出。';

  /**
   * Effective base URL: AppStorage override (set by the dev settings page),
   * falling back to the compile-time constants. Mock mode always wins.
   */
  static baseUrl(): string {
    const storedMock: boolean | undefined = AppStorage.get<boolean>(AppConfig.DEV_MOCK_KEY);
    const useMock: boolean = storedMock === undefined ? AppConfig.MOCK_MODE : storedMock;
    if (useMock) {
      return AppConfig.MOCK_BASE_URL;
    }
    const storedUrl: string | undefined = AppStorage.get<string>(AppConfig.DEV_BASE_URL_KEY);
    if (storedUrl === undefined || storedUrl.length === 0) {
      return AppConfig.DEFAULT_BASE_URL;
    }
    return storedUrl;
  }
}