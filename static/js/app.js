/**
 * 应用入口 - SPA 路由与页面初始化
 * 渐进式 SPA：fetch + DOMParser + history API
 * 左侧导航固定，右侧 #app-content 动态替换，页面脚本从 #page-scripts 提取执行
 */

(function() {
    'use strict';

    class App {
        constructor() {
            this.currentRoute = window.location.pathname;
        }

        async init() {
            var isAuthenticated = await this.checkAuth();

            if (!isAuthenticated) {
                if (this.currentRoute !== '/login') {
                    window.location.href = '/login';
                    return;
                }
            } else {
                if (this.currentRoute === '/login') {
                    window.location.href = '/dashboard';
                    return;
                }
            }

            // 首次加载：内容已在 DOM 中，只需执行页面脚本
            this._executePageScripts();
            this._updateNavActive(this.currentRoute);
            this._bindEvents();
        }

        async checkAuth() {
            try {
                var response = await fetch('/api/auth/session', { credentials: 'include' });
                var result = await response.json();
                if (result.code === 200 && result.data && result.data.user) {
                    window.CURRENT_USER = {
                        id: result.data.user.id,
                        username: result.data.user.username,
                        name: result.data.user.username,
                        role: result.data.user.role,
                        is_authenticated: true,
                        mustChangePassword: result.data.user.mustChangePassword || false,
                        avatar: null
                    };
                    return true;
                }
                return false;
            } catch (err) {
                return !!window.CURRENT_USER && window.CURRENT_USER.is_authenticated;
            }
        }

        /**
         * SPA 路由：fetch 目标页面 → DOMParser 提取 #app-content + #page-scripts → 替换 DOM
         */
        async loadPage(route) {
            // 切页前清理上一页遗留的弹窗/菜单副作用（M1）：
            // SPA 只替换 #app-content，inert 会留在侧边栏与页脚上，导致导航永久不可交互。
            this._cleanupPageState();

            this.currentRoute = route;
            this._updateNavActive(route);

            var content = document.getElementById('app-content');
            if (!content) {
                window.location.href = route;
                return;
            }

            // 清理旧图表实例
            if (window.destroyAllCharts) {
                window.destroyAllCharts();
            }

            // 清理旧页面脚本
            document.querySelectorAll('script[data-page-script]').forEach(function(s) {
                s.remove();
            });

            content.style.opacity = '0.5';
            // 请求期间禁用旧页面的指针交互：清理已完成，若此时用户用鼠标重新打开弹窗，
            // 新产生的 inert/keydown 不会被本次清理覆盖，替换 DOM 后会局部复现 M1。
            // 注意：这里只挡指针路径，键盘聚焦仍可进入旧内容；改用 inert 需先评估
            // 与弹窗自身 inert 逻辑的叠加影响，属跨模块改动，暂不在此处理。
            content.style.pointerEvents = 'none';

            try {
                var response = await fetch(route, { credentials: 'include' });

                if (response.status === 401) {
                    window.location.href = '/login';
                    return;
                }

                if (!response.ok) throw new Error('HTTP ' + response.status);

                var html = await response.text();
                var doc = new DOMParser().parseFromString(html, 'text/html');

                // 提取并替换内容
                var newContent = doc.getElementById('app-content');
                if (newContent) {
                    content.innerHTML = newContent.innerHTML;
                }

                // 提取并执行页面脚本
                var pageScripts = doc.getElementById('page-scripts');
                if (pageScripts) {
                    this._runScripts(pageScripts.content.querySelectorAll('script'));
                }

                // 更新标题
                var newTitle = doc.querySelector('title');
                if (newTitle) document.title = newTitle.textContent;

                content.style.opacity = '1';
                content.style.pointerEvents = '';

            } catch (err) {
                console.error('Load page error:', err);
                content.style.opacity = '1';
                content.style.pointerEvents = '';
                if (typeof showToast === 'function') {
                    showToast('页面加载失败', 'error');
                }
            }
        }

        /**
         * 清理上一页遗留的交互副作用（M1/M2/M3）。
         *
         * SPA 只替换 #app-content，侧边栏、页脚与用户菜单不会重建，因此：
         * - 弹窗遗留的 inert 会锁死背景区域，popstate 后侧边栏永久不可交互；
         * - document 上的 keydown 监听会残留在当前页，拦截后续页面的 Esc/Tab；
         * - 菜单展开态与 aria-expanded 必须同时复位，避免视觉与语义不一致。
         */
        _cleanupPageState() {
            // 1) 让页面模板释放自己的弹窗资源（监听器 + inert）
            if (typeof window.__nomCleanupDialogs === 'function') {
                try {
                    window.__nomCleanupDialogs();
                } catch (err) {
                    console.error('Dialog cleanup error:', err);
                }
            }

            // 2) 兜底：清除所有残留的 inert 标记（模板钩子缺失时也能恢复交互）
            document.querySelectorAll('[data-dialog-inert]').forEach(function(el) {
                el.removeAttribute('inert');
                el.removeAttribute('data-dialog-inert');
            });

            // 3) 弹窗可见态复位（同时清内联 display，避免绕过 is-open 的可见弹窗
            //    在 inert 被解除后形成"弹窗可见但背景可交互"）
            document.querySelectorAll('.dialog').forEach(function(dialog) {
                dialog.classList.remove('is-open');
                dialog.setAttribute('aria-hidden', 'true');
                dialog.style.display = '';
            });

            // 4) 用户菜单收起，显隐与 aria-expanded 同步
            var userMenu = document.querySelector('.user-menu');
            var userToggle = document.getElementById('user-menu-trigger');
            if (userMenu) userMenu.classList.remove('is-open');
            if (userToggle) userToggle.setAttribute('aria-expanded', 'false');

            // 5) 移动端抽屉收起
            var sidebar = document.getElementById('app-sidebar');
            var menuBtn = document.getElementById('mobile-menu-btn');
            var overlay = document.getElementById('mobile-overlay');
            if (sidebar) sidebar.classList.remove('is-open');
            if (menuBtn) menuBtn.setAttribute('aria-expanded', 'false');
            if (overlay) overlay.hidden = true;

            // 6) 页面自带的定时器/观察器（设置页二级导航）必须显式释放，
            //    否则 SPA 切页后仍在后台运行并持有已移除的 DOM 节点。
            if (typeof window.__nomSettingsCleanup === 'function') {
                try {
                    window.__nomSettingsCleanup();
                } catch (err) {
                    console.error('Settings cleanup error:', err);
                }
                window.__nomSettingsCleanup = null;
            }

            // 7) 三维视图资源释放（WebGL context、geometry/material、controls、RAF）
            //    否则 SPA 切页后 WebGL context 泄漏，重复进入会导致 Too many active WebGL contexts。
            if (typeof window.__nomPlant3DCleanup === 'function') {
                try {
                    window.__nomPlant3DCleanup();
                } catch (err) {
                    console.error('Plant3D cleanup error:', err);
                }
                window.__nomPlant3DCleanup = null;
            }

            // 8) 知识库检索页（/knowledge）：释放表单/结果区监听、超时定时器，
            //    并中止在途检索请求，避免切页后回调操作已移除的 DOM。
            if (typeof window.__nomKnowledgeCleanup === 'function') {
                try {
                    window.__nomKnowledgeCleanup();
                } catch (err) {
                    console.error('Knowledge cleanup error:', err);
                }
                window.__nomKnowledgeCleanup = null;
            }
        }

        /**
         * 首次加载：执行当前页面 #page-scripts 模板中的脚本
         */
        _executePageScripts() {
            var template = document.getElementById('page-scripts');
            if (!template) return;
            this._runScripts(template.content.querySelectorAll('script'));
        }

        /**
         * 执行脚本列表（innerHTML 插入的 script 不执行，需手动创建）
         * SPA 模式下脚本在 DOMContentLoaded 之后动态执行，
         * 临时替换 addEventListener 让 DOMContentLoaded 监听器立即执行
         */
        _runScripts(scripts) {
            var origAddEventListener = document.addEventListener.bind(document);
            document.addEventListener = function(type, listener, options) {
                if (type === 'DOMContentLoaded' && document.readyState !== 'loading') {
                    try {
                        listener.call(document, new Event('DOMContentLoaded'));
                    } catch (e) {
                        console.error('Page script init error:', e);
                    }
                } else {
                    origAddEventListener(type, listener, options);
                }
            };

            scripts.forEach(function(oldScript) {
                var newScript = document.createElement('script');
                if (oldScript.src) {
                    newScript.src = oldScript.src;
                } else {
                    // 用 IIFE 包裹：页面脚本的顶层 const/let 若直接进入全局词法
                    // 环境，SPA 再次进入同一页面会抛 "Identifier already
                    // declared"，导致整段脚本不执行（表现为页面加载失败）。
                    newScript.textContent = '(function(){\n' + oldScript.textContent + '\n})();';
                }
                newScript.setAttribute('data-page-script', '');
                document.body.appendChild(newScript);
            });

            // 恢复原始 addEventListener
            document.addEventListener = origAddEventListener;
        }

        navigate(route, hash) {
            window.history.pushState(null, '', route + (hash || ''));
            var self = this;
            this.loadPage(route).then(function() {
                if (hash) self._scrollToHash(hash);
            });
        }

        _scrollToHash(hash) {
            var id = (hash || '').replace(/^#/, '');
            if (!id) return;
            var target = document.getElementById(id);
            if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }

        _updateNavActive(route) {
            document.querySelectorAll('.nav-link').forEach(function(link) {
                var href = link.getAttribute('href');
                if (href === route) {
                    link.classList.add('active');
                } else {
                    link.classList.remove('active');
                }
            });
        }

        _bindEvents() {
            var self = this;

            // 浏览器前进/后退
            window.addEventListener('popstate', function() {
                self.loadPage(window.location.pathname);
            });

            // 拦截导航链接点击（SPA 路由）
            document.addEventListener('click', function(e) {
                var link = e.target.closest('a');
                if (!link) return;

                var href = link.getAttribute('href');
                if (!href) return;

                // 拆分 hash：/settings#personal 需在页面渲染后滚动到对应分组
                var hash = '';
                var hashIndex = href.indexOf('#');
                if (hashIndex >= 0) {
                    hash = href.slice(hashIndex);
                    href = href.slice(0, hashIndex);
                }

                // 只处理相对路径
                if (!href.startsWith('/') || href.startsWith('//')) return;

                // 排除 API、静态资源、新窗口、下载
                if (href.startsWith('/api/') || href.startsWith('/static/')) return;
                if (link.target === '_blank' || link.download) return;

                e.preventDefault();

                // 同页锚点只滚动，不重新加载页面
                if (hash && href === window.location.pathname) {
                    self._scrollToHash(hash);
                    return;
                }

                self.navigate(href, hash);
            });

            // 注销按钮
            var logoutBtn = document.querySelector('.dropdown-logout');
            if (logoutBtn) {
                logoutBtn.addEventListener('click', async function(e) {
                    e.preventDefault();
                    await self.logout();
                });
            }

            // 移动端抽屉导航（≤768px 生效，桌面端元素不显示）
            var menuBtn = document.getElementById('mobile-menu-btn');
            var overlay = document.getElementById('mobile-overlay');
            var sidebar = document.getElementById('app-sidebar');

            function setDrawer(open) {
                if (!sidebar || !menuBtn || !overlay) return;
                sidebar.classList.toggle('is-open', open);
                menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
                overlay.hidden = !open;
            }

            if (menuBtn) {
                menuBtn.addEventListener('click', function() {
                    setDrawer(!sidebar.classList.contains('is-open'));
                });
            }

            if (overlay) {
                overlay.addEventListener('click', function() {
                    setDrawer(false);
                });
            }

            // 用户菜单：button 触发 + aria-expanded 同步，Esc/点击外部关闭
            var userMenu = document.querySelector('.user-menu');
            var userToggle = document.getElementById('user-menu-trigger');

            function setUserMenu(open) {
                if (!userMenu || !userToggle) return;
                userMenu.classList.toggle('is-open', open);
                userToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
            }

            if (userToggle) {
                userToggle.addEventListener('click', function() {
                    setUserMenu(!userMenu.classList.contains('is-open'));
                });
            }

            // 下拉内链接（个人信息/改密码等）点击后立即收起：
            // 仅靠 document 级"点击外部关闭"无法覆盖菜单内部点击（M3）。
            if (userMenu) {
                userMenu.addEventListener('click', function(e) {
                    if (e.target.closest('a[href]')) setUserMenu(false);
                });
            }

            document.addEventListener('click', function(e) {
                if (!userMenu || !userMenu.classList.contains('is-open')) return;
                if (!userMenu.contains(e.target)) setUserMenu(false);
            });

            document.addEventListener('keydown', function(e) {
                if (e.key !== 'Escape') return;
                setDrawer(false);
                if (userMenu && userMenu.classList.contains('is-open')) {
                    setUserMenu(false);
                    if (userToggle) userToggle.focus();
                }
            });

            // 抽屉内点击导航后自动收起（SPA 只替换内容区，抽屉需复位）
            if (sidebar) {
                sidebar.addEventListener('click', function(e) {
                    if (e.target.closest('a[href]')) setDrawer(false);
                });
            }
        }

        async logout() {
            // 提交按钮不命中 a[href] 委托，失败时菜单会保持展开，此处先行收起
            var menu = document.querySelector('.user-menu');
            var toggle = document.getElementById('user-menu-trigger');
            if (menu) menu.classList.remove('is-open');
            if (toggle) toggle.setAttribute('aria-expanded', 'false');

            try {
                var csrfMeta = document.querySelector('meta[name="csrf-token"]');
                var response = await fetch('/api/auth/logout', {
                    method: 'POST',
                    headers: csrfMeta ? { 'X-CSRF-Token': csrfMeta.content } : {},
                    credentials: 'include'
                });
                if (response.ok) {
                    window.location.href = '/login';
                }
            } catch (err) {
                console.error('Logout error:', err);
                if (typeof showToast === 'function') {
                    showToast('注销失败', 'error');
                }
            }
        }
    }

    document.addEventListener('DOMContentLoaded', function() {
        window.app = new App();
        window.app.init();
    });

})();