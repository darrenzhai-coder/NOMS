/** Authentication contract (Cookie session + CSRF, aligned with backend). */

export interface LoginRequest {
  username: string;
  password: string;
  new_password?: string;
}

export interface UserPayload {
  id: string;
  username: string;
  role: string;
  mustChangePassword: boolean;
}

export interface LoginData {
  user: UserPayload;
}

export interface ChangePasswordRequest {
  old_password: string;
  new_password: string;
}

export interface SessionState {
  loggedIn: boolean;
  user: UserPayload | null;
  lastActiveAt: number;
}

export class PasswordPolicy {
  static readonly MIN_LENGTH: number = 8;
  static readonly MAX_LENGTH: number = 128;

  static validate(password: string): string {
    if (password.length < PasswordPolicy.MIN_LENGTH) {
      return `口令长度不得少于 ${PasswordPolicy.MIN_LENGTH} 位`;
    }
    if (password.length > PasswordPolicy.MAX_LENGTH) {
      return `口令长度不得超过 ${PasswordPolicy.MAX_LENGTH} 位`;
    }
    if (!/[A-Za-z]/.test(password) || !/[0-9]/.test(password)) {
      return '口令须同时包含字母与数字';
    }
    return '';
  }
}