/** Unified API error carrying business code + request id. */
export class ApiError extends Error {
  code: number;
  requestId: string;

  constructor(code: number, message: string, requestId: string) {
    super(message);
    this.code = code;
    this.requestId = requestId;
  }

  isUnauthorized(): boolean {
    return this.code === 401;
  }

  isForbidden(): boolean {
    return this.code === 403;
  }

  /** Operator-facing suggestion (SEC-HM error mapping). */
  hint(): string {
    if (this.code === 401) {
      return '登录已过期，请重新登录';
    }
    if (this.code === 403) {
      return '当前账号无此操作权限';
    }
    if (this.code === 404) {
      return '目标数据不存在或已删除';
    }
    if (this.code === 409) {
      return '数据已被他人修改，请刷新后重试';
    }
    if (this.code === 429) {
      return '操作过于频繁，请稍后再试';
    }
    if (this.code === 500) {
      return '服务内部错误，请联系管理员';
    }
    if (this.code === 503) {
      return '依赖服务不可用，请稍后重试';
    }
    if (this.code === 507) {
      return '存储空间不足';
    }
    if (this.code === 0) {
      return '网络不可达，已展示离线缓存（如有）';
    }
    return this.message;
  }
}