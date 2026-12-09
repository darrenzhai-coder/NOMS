/**
 * HTTP transport for the NOM HarmonyOS client (H0-05).
 * API 22 uses @ohos.net.http basic capabilities: manual cookie persistence,
 * explicit redirect limits and strict TLS certificate validation.
 *
 * Backend authentication is a signed HttpOnly session cookie (C-SEC-10) plus a
 * double-submit CSRF token, so no Bearer header is sent (see Q-HM-07).
 */
import { http } from '@kit.NetworkKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { hilog } from '@kit.PerformanceAnalysisKit';
import { ApiEnvelope, ApiCode } from '../common/types/Common';
import { AppConfig } from '../common/AppConfig';
import { SecureStore } from '../storage/SecureStore';
import { ApiError } from './ApiError';

const DOMAIN: number = 0x1005;
const COOKIE_KEY: string = 'session_cookies';
const COOKIE_ATTRS: string[] = ['path', 'expires', 'max-age', 'domain', 'secure', 'httponly', 'samesite'];
/** Idempotent GET retry policy (H0-05): one retry, fixed 300 ms backoff. */
const RETRY_DELAY_MS: number = 300;

export type UnauthorizedListener = () => void;

export class HttpClient {
  private static cookieMap: Map<string, string> = new Map();
  private static cookiesLoaded: boolean = false;
  private static unauthorizedListener: UnauthorizedListener | null = null;

  static setUnauthorizedListener(listener: UnauthorizedListener): void {
    HttpClient.unauthorizedListener = listener;
  }

  static async loadCookies(): Promise<void> {
    if (HttpClient.cookiesLoaded) {
      return;
    }
    HttpClient.cookiesLoaded = true;
    const raw: string = await SecureStore.get(COOKIE_KEY);
    if (raw.length > 0) {
      HttpClient.parseCookies(raw, true);
    }
  }

  private static async persistCookies(): Promise<void> {
    const parts: string[] = [];
    HttpClient.cookieMap.forEach((value: string, name: string) => {
      parts.push(`${name}=${value}`);
    });
    await SecureStore.put(COOKIE_KEY, parts.join('; '));
  }

  static async clearCookies(): Promise<void> {
    HttpClient.cookieMap.clear();
    await SecureStore.remove(COOKIE_KEY);
  }

  static hasSessionCookie(): boolean {
    return HttpClient.cookieMap.has('nom_session');
  }

  /**
   * Parse the `cookies` field of HttpResponse ("name=value; Path=/; ...").
   * Multiple Set-Cookie entries may be comma separated.
   */
  static parseCookies(raw: string, replace: boolean): void {
    if (replace) {
      HttpClient.cookieMap.clear();
    }
    const chunks: string[] = raw.split(',');
    for (const chunk of chunks) {
      const pieces: string[] = chunk.split(';');
      for (const piece of pieces) {
        const pair: string = piece.trim();
        const eqIndex: number = pair.indexOf('=');
        if (eqIndex <= 0) {
          continue;
        }
        const name: string = pair.substring(0, eqIndex).trim();
        const value: string = pair.substring(eqIndex + 1).trim();
        if (name.length === 0 || COOKIE_ATTRS.indexOf(name.toLowerCase()) >= 0) {
          continue;
        }
        HttpClient.cookieMap.set(name, value);
      }
    }
  }

  /**
   * Parse the Netscape cookie file format returned by HttpResponse.cookies in
   * API 22. Each line is tab-separated: domain\tflag\tpath\tsecure\texpiry\tname\tvalue.
   * Lines starting with '#' (except #HttpOnly_ domain prefix) are comments.
   */
  static parseNetscapeCookies(raw: string, replace: boolean): void {
    if (replace) {
      HttpClient.cookieMap.clear();
    }
    const lines: string[] = raw.split('\n');
    for (const line of lines) {
      const trimmed: string = line.trim();
      if (trimmed.length === 0) {
        continue;
      }
      if (trimmed.startsWith('#') && !trimmed.startsWith('#HttpOnly_')) {
        continue;
      }
      const fields: string[] = trimmed.split('\t');
      if (fields.length < 7) {
        continue;
      }
      const name: string = fields[5].trim();
      const value: string = fields[6].trim();
      if (name.length === 0) {
        continue;
      }
      HttpClient.cookieMap.set(name, value);
    }
  }

  private static cookieHeader(): string {
    const parts: string[] = [];
    HttpClient.cookieMap.forEach((value: string, name: string) => {
      parts.push(`${name}=${value}`);
    });
    return parts.join('; ');
  }

  private static csrfToken(): string {
    const token: string | undefined = HttpClient.cookieMap.get('csrf_token');
    return token === undefined ? '' : token;
  }

  private static emitUnauthorized(): void {
    if (HttpClient.unauthorizedListener !== null) {
      HttpClient.unauthorizedListener();
    }
  }

  private static async send(
    method: http.RequestMethod,
    path: string,
    query: string[],
    body: string
  ): Promise<string> {
    await HttpClient.loadCookies();
    let url: string = AppConfig.baseUrl() + path;
    if (query.length > 0) {
      url += '?' + query.join('&');
    }
    const headers: Record<string, string> = { 'Accept': 'application/json' };
    if (body.length > 0) {
      headers['Content-Type'] = 'application/json';
    }
    const cookieValue: string = HttpClient.cookieHeader();
    if (cookieValue.length > 0) {
      headers['Cookie'] = cookieValue;
    }
    const isWrite: boolean =
      method === http.RequestMethod.POST ||
      method === http.RequestMethod.PUT ||
      method === http.RequestMethod.DELETE;
    if (isWrite && HttpClient.csrfToken().length > 0) {
      headers['X-CSRF-Token'] = HttpClient.csrfToken();
    }

    const request = http.createHttp();
    try {
      const options: http.HttpRequestOptions = {
        method: method,
        header: headers,
        expectDataType: http.HttpDataType.STRING,
        connectTimeout: AppConfig.CONNECT_TIMEOUT_MS,
        readTimeout: AppConfig.READ_TIMEOUT_MS,
        extraData: body
      };
      const response: http.HttpResponse = await request.request(url, options);
      const cookiesRaw: string = response.cookies !== undefined ? response.cookies : '';
      hilog.info(DOMAIN, 'NOM', 'HTTP response: url=%{public}s status=%{public}d cookiesLen=%{public}d',
        url, response.responseCode, cookiesRaw.length);
      if (cookiesRaw.length > 0) {
        hilog.info(DOMAIN, 'NOM', 'response.cookies: %{public}s', cookiesRaw.substring(0, 512));
        HttpClient.parseNetscapeCookies(cookiesRaw, false);
        await HttpClient.persistCookies();
      }
      hilog.info(DOMAIN, 'NOM', 'cookieMap size after parse: %{public}d', HttpClient.cookieMap.size);
      return String(response.result);
    } catch (err) {
      const error: BusinessError = err as BusinessError;
      hilog.error(DOMAIN, 'NOM', 'HTTP request failed: url=%{public}s code=%{public}d msg=%{public}s', url, error.code, error.message);
      throw new ApiError(0, `网络请求失败: ${error.message}`, '');
    } finally {
      request.destroy();
    }
  }

  private static async decode<T>(text: string): Promise<T> {
    if (text.length === 0) {
      throw new ApiError(ApiCode.SERVER_ERROR, '服务返回空响应', '');
    }
    let envelope: ApiEnvelope<T>;
    try {
      envelope = JSON.parse(text) as ApiEnvelope<T>;
    } catch (err) {
      throw new ApiError(ApiCode.SERVER_ERROR, '响应格式无法解析', '');
    }
    if (envelope.code === ApiCode.UNAUTHORIZED) {
      HttpClient.emitUnauthorized();
    }
    if (envelope.code < 200 || envelope.code >= 300) {
      throw new ApiError(envelope.code, envelope.message, envelope.request_id);
    }
    return envelope.data;
  }

  /** Transport failure (code 0) or "dependency unavailable" (503) are safe to retry. */
  private static isRetryableGetError(error: ApiError): boolean {
    return error.code === 0 || error.code === ApiCode.UNAVAILABLE;
  }

  /** Fixed backoff before the single GET retry; injected clock is unnecessary here. */
  private static async retryDelay(): Promise<void> {
    await new Promise<void>((resolve: (value: void) => void) => {
      setTimeout(() => {
        resolve();
      }, RETRY_DELAY_MS);
    });
  }

  /**
   * GET is idempotent, so transport failure (code 0) or 503 gets exactly one
   * retry after 300 ms. POST/PUT/DELETE never retry to avoid duplicate writes.
   * Retry lives here, not in send(), so the body/cookie flow is not recursive.
   */
  static async get<T>(path: string, query: string[]): Promise<T> {
    try {
      const text: string = await HttpClient.send(http.RequestMethod.GET, path, query, '');
      const data: T = await HttpClient.decode<T>(text);
      return data;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (!HttpClient.isRetryableGetError(error)) {
        throw error;
      }
      await HttpClient.retryDelay();
      const retryText: string = await HttpClient.send(http.RequestMethod.GET, path, query, '');
      const retryData: T = await HttpClient.decode<T>(retryText);
      return retryData;
    }
  }

  static async post<T>(path: string, body: string, query: string[]): Promise<T> {
    const text: string = await HttpClient.send(http.RequestMethod.POST, path, query, body);
    return HttpClient.decode<T>(text);
  }

  static async put<T>(path: string, body: string, query: string[]): Promise<T> {
    const text: string = await HttpClient.send(http.RequestMethod.PUT, path, query, body);
    return HttpClient.decode<T>(text);
  }

  static async del<T>(path: string, query: string[]): Promise<T> {
    const text: string = await HttpClient.send(http.RequestMethod.DELETE, path, query, '');
    return HttpClient.decode<T>(text);
  }
}