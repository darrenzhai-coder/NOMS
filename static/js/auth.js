/**
 * 认证模块 - 登录、会话、CSRF、首启强制改密
 * C-SEC-10/11/12
 */

(function() {
    'use strict';

    /**
     * 用户值对象
     * @typedef {Object} User
     * @property {string} id - 用户ID
     * @property {string} username - 用户名
     * @property {string} role - 角色（admin/operator/viewer）
     * @property {boolean} mustChangePassword - 是否需要改密
     * @property {number} lockedUntil - 锁定截止时间（时间戳）
     */

    /**
     * 认证管理器
     */
    class AuthManager {
        /**
         * @param {ApiClient} apiClient - API 客户端实例
         */
        constructor(apiClient) {
            this.api = apiClient;
            this.currentUser = null;
            this.sessionKey = 'nom_session';
            this.lockoutKey = 'login_lockout_until';
            this.maxAttempts = 5;
            this.lockoutMinutes = 15;
        }

        /**
         * 用户登录
         * @param {string} username - 用户名
         * @param {string} password - 密码
         * @param {string} [newPassword] - 新密码（首启改密）
         * @returns {Promise<{success: boolean, requiresChange: boolean, message: string}>}
         */
        async login(username, password, newPassword) {
            try {
                // 检查锁定状态
                if (this.isLockedOut()) {
                    const remaining = this.getRemainingLockout();
                    return {
                        success: false,
                        requiresChange: false,
                        message: `登录失败次数过多，请 ${remaining} 分钟后再试`
                    };
                }

                const data = {
                    username: username,
                    password: password
                };

                if (newPassword) {
                    data.new_password = newPassword;
                }

                const response = await this.api.post('/auth/login', data);

                if (response.code === 200) {
                    // 存储用户信息
                    this.currentUser = {
                        id: response.data.user?.id,
                        username: response.data.user?.username,
                        role: response.data.user?.role,
                        mustChangePassword: response.data.user?.mustChangePassword || false
                    };

                    // 存储会话
                    sessionStorage.setItem(this.sessionKey, JSON.stringify(this.currentUser));

                    // 清除锁定状态
                    sessionStorage.removeItem(this.lockoutKey);

                    return {
                        success: true,
                        requiresChange: this.currentUser.mustChangePassword,
                        message: '登录成功'
                    };
                } else {
                    // 记录失败次数
                    this._recordFailedAttempt();

                    return {
                        success: false,
                        requiresChange: false,
                        message: response.message || '登录失败'
                    };
                }
            } catch (err) {
                console.error('Login error:', err);
                return {
                    success: false,
                    requiresChange: false,
                    message: err.message || '网络错误'
                };
            }
        }

        /**
         * 用户注销
         */
        async logout() {
            try {
                await this.api.post('/auth/logout');
            } catch (err) {
                console.error('Logout error:', err);
            } finally {
                this.currentUser = null;
                sessionStorage.removeItem(this.sessionKey);
                window.location.href = '/login';
            }
        }

        /**
         * 修改密码
         * @param {string} oldPassword - 旧密码
         * @param {string} newPassword - 新密码
         * @returns {Promise<{success: boolean, message: string}>}
         */
        async changePassword(oldPassword, newPassword) {
            try {
                const response = await this.api.put('/auth/password', {
                    old_password: oldPassword,
                    new_password: newPassword
                });

                if (response.code === 200) {
                    if (this.currentUser) {
                        this.currentUser.mustChangePassword = false;
                        sessionStorage.setItem(this.sessionKey, JSON.stringify(this.currentUser));
                    }
                    return { success: true, message: '密码修改成功' };
                } else {
                    return { success: false, message: response.message || '修改失败' };
                }
            } catch (err) {
                console.error('Change password error:', err);
                return { success: false, message: '网络错误' };
            }
        }

        /**
         * 获取当前用户
         * @returns {User|null}
         */
        getCurrentUser() {
            if (this.currentUser) {
                return this.currentUser;
            }

            try {
                const stored = sessionStorage.getItem(this.sessionKey);
                if (stored) {
                    this.currentUser = JSON.parse(stored);
                    return this.currentUser;
                }
            } catch (e) {
                console.error('Parse session error:', e);
            }

            return null;
        }

        /**
         * 检查会话是否有效
         * @returns {Promise<boolean>}
         */
        async checkSession() {
            const user = this.getCurrentUser();
            if (!user) {
                return false;
            }

            try {
                const response = await this.api.get('/auth/session');
                return response.code === 200;
            } catch (err) {
                return false;
            }
        }

        /**
         * 检查是否被锁定
         * @returns {boolean}
         */
        isLockedOut() {
            const until = sessionStorage.getItem(this.lockoutKey);
            if (until) {
                const remaining = parseInt(until) - Date.now();
                if (remaining > 0) {
                    return true;
                } else {
                    sessionStorage.removeItem(this.lockoutKey);
                }
            }
            return false;
        }

        /**
         * 获取剩余锁定时间（分钟）
         * @returns {number}
         */
        getRemainingLockout() {
            const until = sessionStorage.getItem(this.lockoutKey);
            if (until) {
                const remaining = Math.ceil((parseInt(until) - Date.now()) / 60000);
                return Math.max(0, remaining);
            }
            return 0;
        }

        /**
         * 记录失败尝试
         * @private
         */
        _recordFailedAttempt() {
            const key = 'login_failed_attempts';
            const attempts = parseInt(sessionStorage.getItem(key) || '0') + 1;
            sessionStorage.setItem(key, attempts);

            if (attempts >= this.maxAttempts) {
                sessionStorage.setItem(this.lockoutKey, Date.now().getTime() + this.lockoutMinutes * 60000);
            }
        }

        /**
         * 检查密码强度
         * @param {string} password - 密码
         * @returns {{score: number, valid: boolean, suggestions: string[]}}
         */
        checkPasswordStrength(password) {
            const suggestions = [];
            let score = 0;

            // 长度检查
            if (password.length >= 8) {
                score += 25;
            } else {
                suggestions.push('至少 8 个字符');
            }

            // 小写字母
            if (/[a-z]/.test(password)) {
                score += 25;
            } else {
                suggestions.push('包含小写字母');
            }

            // 大写字母
            if (/[A-Z]/.test(password)) {
                score += 25;
            } else {
                suggestions.push('包含大写字母');
            }

            // 数字
            if (/[0-9]/.test(password)) {
                score += 25;
            } else {
                suggestions.push('包含数字');
            }

            return {
                score,
                valid: score >= 75,
                suggestions
            };
        }
    }

    // 导出
    window.AuthManager = AuthManager;

    // 初始化
    document.addEventListener('DOMContentLoaded', function() {
        if (window.api) {
            window.auth = new AuthManager(window.api);
        }
    });

})();