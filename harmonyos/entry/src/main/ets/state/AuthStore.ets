/**
 * Authentication state (H1-02). Session is cookie based; role and profile are
 * cached in AppStorage for navigation guards.
 */
import { LoginData, LoginRequest, UserPayload, ChangePasswordRequest, PasswordPolicy } from '../common/types/Auth';
import { ApiPaths } from '../common/ApiPaths';
import { HttpClient } from '../network/HttpClient';
import { ApiError } from '../network/ApiError';
import { SecureStore } from '../storage/SecureStore';
import { CacheStore } from '../storage/CacheStore';
import { UserRole } from '../common/types/Common';
import { AppConfig } from '../common/AppConfig';

export class AuthKeys {
  static readonly LOGGED_IN: string = 'auth.loggedIn';
  static readonly USER_NAME: string = 'auth.username';
  static readonly USER_ROLE: string = 'auth.role';
  static readonly USER_ID: string = 'auth.userId';
  static readonly MUST_CHANGE: string = 'auth.mustChangePassword';
  static readonly LAST_ACTIVE: string = 'auth.lastActiveAt';
}

export class AuthStore {
  static clearState(): void {
    AppStorage.setOrCreate(AuthKeys.LOGGED_IN, false);
    AppStorage.setOrCreate(AuthKeys.USER_NAME, '');
    AppStorage.setOrCreate(AuthKeys.USER_ROLE, '');
    AppStorage.setOrCreate(AuthKeys.USER_ID, '');
    AppStorage.setOrCreate(AuthKeys.MUST_CHANGE, false);
    AppStorage.setOrCreate(AuthKeys.LAST_ACTIVE, 0);
  }

  private static apply(user: UserPayload): void {
    AppStorage.setOrCreate(AuthKeys.LOGGED_IN, true);
    AppStorage.setOrCreate(AuthKeys.USER_NAME, user.username);
    AppStorage.setOrCreate(AuthKeys.USER_ROLE, user.role);
    AppStorage.setOrCreate(AuthKeys.USER_ID, user.id);
    AppStorage.setOrCreate(AuthKeys.MUST_CHANGE, user.mustChangePassword);
    AppStorage.setOrCreate(AuthKeys.LAST_ACTIVE, Date.now());
  }

  static async login(username: string, password: string, newPassword: string): Promise<UserPayload> {
    const request: LoginRequest = { username: username, password: password };
    if (newPassword.length > 0) {
      request.new_password = newPassword;
    }
    const data: LoginData = await HttpClient.post<LoginData>(
      ApiPaths.LOGIN,
      JSON.stringify(request),
      []
    );
    AuthStore.apply(data.user);
    await SecureStore.put('last_username', data.user.username);
    return data.user;
  }

  static async restoreSession(): Promise<boolean> {
    await HttpClient.loadCookies();
    if (!HttpClient.hasSessionCookie()) {
      AuthStore.clearState();
      return false;
    }
    try {
      const data: LoginData = await HttpClient.get<LoginData>(ApiPaths.ME, []);
      AuthStore.apply(data.user);
      return true;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (error.isUnauthorized()) {
        await AuthStore.logoutLocal();
      }
      return false;
    }
  }

  static async logout(): Promise<void> {
    try {
      await HttpClient.post<object>(ApiPaths.LOGOUT, '', []);
    } catch (err) {
      // Local logout must succeed even when the server is unreachable.
    }
    await AuthStore.logoutLocal();
  }

  static async logoutLocal(): Promise<void> {
    await HttpClient.clearCookies();
    await CacheStore.clearSensitive();
    AuthStore.clearState();
  }

  static async changePassword(oldPassword: string, newPassword: string): Promise<void> {
    const policyError: string = PasswordPolicy.validate(newPassword);
    if (policyError.length > 0) {
      throw new ApiError(400, policyError, '');
    }
    const request: ChangePasswordRequest = {
      old_password: oldPassword,
      new_password: newPassword
    };
    await HttpClient.post<object>(ApiPaths.CHANGE_PASSWORD, JSON.stringify(request), []);
    AppStorage.setOrCreate(AuthKeys.MUST_CHANGE, false);
  }

  static loggedIn(): boolean {
    return AppStorage.get<boolean>(AuthKeys.LOGGED_IN) === true;
  }

  static role(): string {
    const role: string | undefined = AppStorage.get<string>(AuthKeys.USER_ROLE);
    return role === undefined ? '' : role;
  }

  static username(): string {
    const name: string | undefined = AppStorage.get<string>(AuthKeys.USER_NAME);
    return name === undefined ? '' : name;
  }

  static mustChangePassword(): boolean {
    return AppStorage.get<boolean>(AuthKeys.MUST_CHANGE) === true;
  }

  static touch(): void {
    AppStorage.setOrCreate(AuthKeys.LAST_ACTIVE, Date.now());
  }

  static checkForegroundTimeout(): boolean {
    const last: number | undefined = AppStorage.get<number>(AuthKeys.LAST_ACTIVE);
    if (last === undefined || last <= 0) {
      return false;
    }
    const timeoutMs: number =
      AppConfig.SESSION_FOREGROUND_MINUTES * 60000;
    return Date.now() - last > timeoutMs;
  }

  /** Background timeout uses the timestamp recorded by EntryAbility.onBackground. */
  static checkBackgroundTimeout(): boolean {
    const backgroundAt: number | undefined = AppStorage.get<number>('auth.backgroundAt');
    if (backgroundAt === undefined || backgroundAt <= 0) {
      return false;
    }
    return Date.now() - backgroundAt > AppConfig.SESSION_BACKGROUND_MINUTES * 60000;
  }

  static canExecuteDiagnosis(): boolean {
    const role: string = AuthStore.role();
    return role === UserRole.OPERATOR || role === UserRole.ADMIN;
  }

  static canHandleWarning(): boolean {
    const role: string = AuthStore.role();
    return role === UserRole.OPERATOR || role === UserRole.ADMIN;
  }

  static isAdmin(): boolean {
    return AuthStore.role() === UserRole.ADMIN;
  }
}