/**
 * 厂区三维视图入口（F-DASH-06）
 * 自举、懒加载、进度/取消、单例、生命周期、事件委托。
 */
(function() {
    'use strict';

    var THREE = window.THREE;
    if (!THREE) {
        console.error('NOMPlant3D: THREE 未加载，三维视图不可用');
        return;
    }

    // === 状态 ===
    var _state = {
        loading: false,
        loaded: false,
        failed: false,
        progress: 0,
        cancelled: false
    };

    var _resources = {
        renderer: null,
        scene: null,
        camera: null,
        controls: null,
        model: null,
        collisionNodes: [],
        animationId: null,
        resizeObserver: null,
        abortController: null,
        focusAnimation: null
    };

    var _config = {
        glbUrl: '/static/models/nuclear_plant.glb',
        collisionUrl: '/static/models/collision_proxies.glb',
        vendorUrl: '/static/js/vendor/three/three.bundle.min.js'
    };

    // === DOM 引用（由模板 data-* 注入） ===
    var _container = null;
    var _viewport = null;
    var _statusEl = null;
    var _progressEl = null;
    var _loadBtn = null;

    // === 工具 ===
    function $(selector) {
        return document.querySelector(selector);
    }

    function setStatus(text, role) {
        if (_statusEl) {
            _statusEl.textContent = text;
            _statusEl.setAttribute('role', role || 'status');
        }
    }

    function setProgress(pct) {
        _state.progress = pct;
        if (_progressEl) _progressEl.textContent = pct + '%';
    }

    // === 加载 vendor（串行，避免 _runScripts 的 async 时序问题） ===
    function loadVendor() {
        return new Promise(function(resolve, reject) {
            if (window.THREE) { resolve(); return; }
            var s = document.createElement('script');
            s.src = _config.vendorUrl;
            s.onload = resolve;
            s.onerror = function() { reject(new Error('vendor 加载失败')); };
            document.head.appendChild(s);
        });
    }

    // === 加载 GLB（带进度） ===
    function loadGLB(url, abortSignal) {
        return new Promise(function(resolve, reject) {
            fetch(url, { cache: 'force-cache', signal: abortSignal }).then(function(res) {
                if (!res.ok) throw new Error('HTTP ' + res.status);
                var len = parseInt(res.headers.get('Content-Length') || '0', 10);
                var reader = res.body.getReader();
                var chunks = [];
                var received = 0;

                function read() {
                    reader.read().then(function(result) {
                        if (result.done) {
                            var buffer = new Uint8Array(received);
                            var offset = 0;
                            for (var i = 0; i < chunks.length; i++) {
                                buffer.set(chunks[i], offset);
                                offset += chunks[i].length;
                            }
                            resolve(buffer.buffer);
                            return;
                        }
                        chunks.push(result.value);
                        received += result.value.length;
                        if (len > 0) {
                            var pct = Math.round(received / len * 100);
                            if (pct > _state.progress) setProgress(pct);
                        }
                        if (abortSignal.aborted) {
                            reject(new Error('aborted'));
                            return;
                        }
                        read();
                    }).catch(reject);
                }
                read();
            }).catch(reject);
        });
    }

    // === 初始化渲染器 ===
    function initRenderer() {
        if (!_viewport) return null;
        var renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
        renderer.outputColorSpace = THREE.SRGBColorSpace;
        renderer.setSize(_viewport.clientWidth, _viewport.clientHeight);
        _viewport.appendChild(renderer.domElement);
        return renderer;
    }

    // === 初始化场景 ===
    function initScene() {
        var scene = new THREE.Scene();
        // 背景色（中性灰，与现有 CSS 协调）
        scene.background = new THREE.Color(0xf5f5f5);

        // 光照
        var hemi = new THREE.HemisphereLight(0xffffff, 0x444444, 0.8);
        hemi.position.set(0, 20, 0);
        scene.add(hemi);

        var dir = new THREE.DirectionalLight(0xffffff, 0.6);
        dir.position.set(20, 30, 20);
        scene.add(dir);

        return scene;
    }

    // === 初始化相机 ===
    function initCamera() {
        var camera = new THREE.PerspectiveCamera(45, 1, 0.5, 3000);
        camera.position.set(20, 15, 30);
        return camera;
    }

    // === 初始化控制器 ===
    function initControls(camera, domElement) {
        var controls = new THREE.OrbitControls(camera, domElement);
        controls.enableDamping = true;
        controls.dampingFactor = 0.08;
        controls.target.set(0, 0, 0);
        controls.update();
        return controls;
    }

    // === 加载主模型 ===
    function loadModel(scene, abortSignal) {
        return loadGLB(_config.glbUrl, abortSignal).then(function(buffer) {
            var loader = new THREE.GLTFLoader();
            return new Promise(function(resolve, reject) {
                loader.parse(buffer, '/static/models/', function(gltf) {
                    var model = gltf.scene;
                    scene.add(model);

                    // 收集碰撞代理节点
                    var collisionNodes = [];
                    model.traverse(function(child) {
                        if (child.isMesh && child.name.indexOf('COLLISION') !== -1) {
                            collisionNodes.push(child);
                        }
                        // 也收集 userData 标记的
                        if (child.userData && child.userData.isCollision) {
                            collisionNodes.push(child);
                        }
                    });

                    resolve({ model: model, collisionNodes: collisionNodes });
                }, reject);
            });
        });
    }

    // === 加载碰撞代理 ===
    function loadCollision(scene, abortSignal) {
        return loadGLB(_config.collisionUrl, abortSignal).then(function(buffer) {
            var loader = new THREE.GLTFLoader();
            return new Promise(function(resolve, reject) {
                loader.parse(buffer, '/static/models/', function(gltf) {
                    var coll = gltf.scene;
                    coll.traverse(function(child) {
                        if (child.isMesh) {
                            child.visible = false;
                            scene.add(child);
                            _resources.collisionNodes.push(child);
                        }
                    });
                    resolve();
                }, reject);
            });
        }).catch(function() {
            // 碰撞代理加载失败不阻塞
            console.warn('NOMPlant3D: collision_proxies 加载失败，防穿模不可用');
        });
    }

    // === 渲染循环 ===
    function startRenderLoop() {
        if (_resources.animationId) return;
        function loop() {
            if (_state.cancelled) return;
            _resources.animationId = requestAnimationFrame(loop);
            if (_resources.controls) _resources.controls.update();
            if (_resources.renderer && _resources.scene && _resources.camera) {
                _resources.renderer.render(_resources.scene, _resources.camera);
            }
        }
        loop();
    }

    function stopRenderLoop() {
        if (_resources.animationId) {
            cancelAnimationFrame(_resources.animationId);
            _resources.animationId = null;
        }
    }

    // === 窗口自适应 ===
    function startResizeObserver() {
        if (_resources.resizeObserver) return;
        _resources.resizeObserver = new ResizeObserver(function(entries) {
            for (var e of entries) {
                if (e.target === _viewport && _resources.camera && _resources.renderer) {
                    var w = e.contentRect.width;
                    var h = e.contentRect.height;
                    if (w > 0 && h > 0) {
                        _resources.camera.aspect = w / h;
                        _resources.camera.updateProjectionMatrix();
                        _resources.renderer.setSize(w, h);
                    }
                }
            }
        });
        if (_viewport) _resources.resizeObserver.observe(_viewport);
    }

    function stopResizeObserver() {
        if (_resources.resizeObserver) {
            _resources.resizeObserver.disconnect();
            _resources.resizeObserver = null;
        }
    }

    // === 事件委托：设备名称点击 ===
    function setupEquipmentClickHandler() {
        var list = document.getElementById('top-equipment');
        if (!list) return;
        list.addEventListener('click', function(e) {
            var btn = e.target.closest('[data-equipment-id]');
            if (!btn) return;
            e.preventDefault();
            e.stopPropagation();
            var equipmentId = btn.getAttribute('data-equipment-id');
            if (!equipmentId) return;
            focusEquipment(equipmentId);
        });
    }

    // === 聚焦入口 ===
    function focusEquipment(equipmentId) {
        if (!_resources.scene || !_resources.camera || !_resources.controls || !_resources.renderer) {
            setStatus('三维视图未就绪', 'alert');
            return;
        }

        // 取消进行中的聚焦
        if (_resources.focusAnimation) {
            _resources.focusAnimation.cancel();
            _resources.focusAnimation = null;
        }

        // 解析映射
        NOMPlant3DMapping.resolve(equipmentId).then(function(resolved) {
            if (!resolved.entry) {
                setStatus('该设备未在三维模型中登记，无法定位', 'status');
                return;
            }
            var objName = resolved.entry.modelObjectName;

            // 检测重名
            NOMPlant3DMapping.getDuplicateNames().then(function(dups) {
                if (dups.indexOf(objName) !== -1) {
                    setStatus('模型中存在多个同名节点，定位可能不精确', 'status');
                }

                // 执行聚焦
                _resources.focusAnimation = NOMPlant3DCamera.focusOnEquipment(
                    objName,
                    _resources.scene,
                    _resources.renderer,
                    _resources.camera,
                    _resources.controls,
                    _resources.collisionNodes,
                    function(result) {
                        setStatus(result.message, result.status === 'hit' ? 'status' : 'alert');
                    }
                );
            });
        }).catch(function() {
            setStatus('映射解析失败', 'alert');
        });
    }

    // === 主加载流程 ===
    function load() {
        if (_state.loading || _state.loaded) return Promise.resolve();
        if (_container.getAttribute('data-autoload') === 'false') {
            return Promise.resolve();
        }

        _state.loading = true;
        _state.cancelled = false;
        _resources.abortController = new AbortController();

        setStatus('正在加载三维模型...', 'status');
        setProgress(0);

        return loadVendor().then(function() {
            if (_state.cancelled) throw new Error('cancelled');

            // 初始化渲染管线
            _resources.renderer = initRenderer();
            _resources.scene = initScene();
            _resources.camera = initCamera();
            _resources.controls = initControls(_resources.camera, _resources.renderer.domElement);
            _viewport.appendChild(_resources.renderer.domElement);

            // 并行加载模型 + 碰撞代理
            return Promise.all([
                loadModel(_resources.scene, _resources.abortController.signal),
                loadCollision(_resources.scene, _resources.abortController.signal)
            ]);
        }).then(function(results) {
            if (_state.cancelled) throw new Error('cancelled');

            if (results && results[0]) {
                _resources.model = results[0].model;
                _resources.collisionNodes = _resources.collisionNodes.concat(results[0].collisionNodes || []);
            }

            _state.loaded = true;
            _state.loading = false;
            setProgress(100);
            setStatus('三维模型已就绪', 'status');

            startRenderLoop();
            startResizeObserver();
        }).catch(function(err) {
            if (_state.cancelled) return;
            _state.failed = true;
            _state.loading = false;
            console.error('NOMPlant3D load error:', err);
            setStatus('加载失败，请重试', 'alert');
        });
    }

    // === 销毁 ===
    function destroy() {
        _state.cancelled = true;
        _state.loading = false;
        _state.loaded = false;
        _state.failed = false;

        if (_resources.abortController) {
            _resources.abortController.abort();
            _resources.abortController = null;
        }

        if (_resources.focusAnimation) {
            _resources.focusAnimation.cancel();
            _resources.focusAnimation = null;
        }

        stopRenderLoop();
        stopResizeObserver();

        if (_resources.controls) {
            _resources.controls.dispose();
            _resources.controls = null;
        }

        if (_resources.model) {
            _resources.model.traverse(function(child) {
                if (child.geometry) child.geometry.dispose();
                if (child.material) {
                    if (Array.isArray(child.material)) {
                        child.material.forEach(function(m) { if (m) m.dispose(); });
                    } else {
                        child.material.dispose();
                    }
                }
            });
            _resources.model = null;
        }

        if (_resources.renderer) {
            _resources.renderer.dispose();
            _resources.renderer.forceContextLoss();
            if (_resources.renderer.domElement && _resources.renderer.domElement.parentNode) {
                _resources.renderer.domElement.parentNode.removeChild(_resources.renderer.domElement);
            }
            _resources.renderer = null;
        }

        _resources.scene = null;
        _resources.camera = null;
        _resources.collisionNodes = [];

        if (_progressEl) _progressEl.textContent = '';
    }

    // === 初始化 ===
    function init() {
        // 1. 自检：重复进入同页时先清理
        if (window.__nomPlant3D) {
            window.__nomPlant3D.destroy();
        }

        // 2. 获取 DOM 引用
        _container = document.querySelector('[data-plant3d]');
        if (!_container) return;
        _viewport = _container.querySelector('.plant3d-viewport');
        _statusEl = _container.querySelector('.plant3d-status');
        _progressEl = _container.querySelector('.plant3d-progress');
        _loadBtn = _container.querySelector('.plant3d-load-btn');

        // 3. 自动加载判定
        var autoload = localStorage.getItem('nom.plant3d.autoload');
        if (autoload === '0') {
            _container.setAttribute('data-autoload', 'false');
            if (_loadBtn) _loadBtn.style.display = '';
            setStatus('点击加载按钮查看三维模型', 'status');
        } else {
            _container.setAttribute('data-autoload', 'true');
            if (_loadBtn) _loadBtn.style.display = 'none';
            load();
        }

        // 4. 绑定加载按钮
        if (_loadBtn) {
            _loadBtn.addEventListener('click', function() {
                _loadBtn.style.display = 'none';
                _container.setAttribute('data-autoload', 'true');
                load();
            });
        }

        // 5. 事件委托
        setupEquipmentClickHandler();

        // 6. 暴露全局
        window.__nomPlant3D = {
            load: load,
            destroy: destroy,
            focusEquipment: focusEquipment,
            isLoaded: function() { return _state.loaded; }
        };

        // 7. 注册清理钩子（SPA 切页）
        if (window.__nomPlant3DCleanup) {
            window.__nomPlant3DCleanup();
        }
        window.__nomPlant3DCleanup = function() {
            destroy();
            window.__nomPlant3D = null;
            window.__nomPlant3DCleanup = null;
        };
    }

    // DOM ready 后初始化
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();