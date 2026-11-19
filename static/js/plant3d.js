/**
 * 厂区三维视图入口（F-DASH-06）
 * 自举、懒加载、进度/取消、单例、生命周期、事件委托。
 * 
 * 修复记录：
 * - 2026-11-09：增加 WebGL 可用性检查、fetch 超时、解析阶段状态提示、
 *   更详细的错误信息、UI 让步（setTimeout 分片避免主线程阻塞）。
 */
(function() {
    'use strict';

    /**
     * 惰性获取 THREE。
     * SPA 的 _runScripts 动态插入脚本且不保证执行顺序（动态 script 默认 async），
     * 因此不能在 IIFE 顶部判定 window.THREE 并直接 return。
     */
    var _three = null;

    function getTHREE() {
        if (_three) return _three;
        var pkg = window.NOM3D;
        if (!pkg || !pkg.THREE) throw new Error('三维渲染库未就绪');
        // 模块命名空间对象不可扩展，浅拷贝后挂 addon
        _three = Object.assign({}, pkg.THREE, {
            GLTFLoader: pkg.GLTFLoader,
            OrbitControls: pkg.OrbitControls
        });
        return _three;
    }

    // === 状态 ===
    var _state = {
        loading: false,
        loaded: false,
        failed: false,
        progress: 0,
        cancelled: false,
        mode: 'normal', // 'normal' | 'wallboard'
        dirty: true, // 脏渲染标记：wallboard 模式下仅交互/动画时绘制
        visible: true // 页面可见性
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

    // 从自身 script 的 ?v= 参数继承版本号，避免浏览器缓存旧 vendor bundle
    var _ver = '';
    try {
        var _m = document.currentScript && document.currentScript.src.match(/[?&]v=([^&]+)/);
        if (_m) _ver = _m[1];
    } catch (e) { /* noop */ }

    var _config = {
        glbUrl: '/static/models/nuclear_plant.glb',
        collisionUrl: '/static/models/collision_proxies.glb',
        vendorUrl: '/static/js/vendor/three/three.bundle.min.js' + (_ver ? '?v=' + _ver : ''),
        fetchTimeoutMs: 30000
    };

    // === DOM 引用（由模板 data-* 注入） ===
    var _container = null;
    var _viewport = null;
    var _statusEl = null;
    var _progressEl = null;
    var _loadBtn = null;
    var _mode = 'normal'; // 'normal' | 'wallboard'

    // === 工具 ===
    function $(selector) {
        return document.querySelector(selector);
    }

    function setStatus(text, role) {
        if (_statusEl) {
            var textEl = _statusEl.querySelector('.plant3d-status-text');
            if (textEl) textEl.textContent = text;
            else _statusEl.textContent = text;
            _statusEl.setAttribute('role', role || 'status');
        }
    }

    function setProgress(pct) {
        _state.progress = pct;
        if (_progressEl) {
            _progressEl.textContent = pct + '%';
            // 更新进度条宽度
            var bar = _progressEl.querySelector('span');
            if (bar) bar.style.width = pct + '%';
        }
    }

    // === WebGL 可用性检查 ===
    function isWebGLAvailable() {
        try {
            var canvas = document.createElement('canvas');
            return !!(window.WebGLRenderingContext && 
                      (canvas.getContext('webgl') || canvas.getContext('experimental-webgl')));
        } catch (e) {
            return false;
        }
    }

    // === 带超时的 fetch ===
    function fetchWithTimeout(url, options, timeoutMs, abortSignal) {
        var controller = new AbortController();
        var timeoutId = setTimeout(function() {
            controller.abort();
        }, timeoutMs);

        // 合并外部 abortSignal
        if (abortSignal) {
            if (abortSignal.aborted) {
                clearTimeout(timeoutId);
                return Promise.reject(new Error('aborted'));
            }
            abortSignal.addEventListener('abort', function() {
                controller.abort();
            });
        }

        return fetch(url, Object.assign({}, options, {
            signal: controller.signal
        })).finally(function() {
            clearTimeout(timeoutId);
        });
    }

    // === 加载 vendor（单例，避免重复实例与 SPA 乱序） ===
    // 由 plant3d.js 独占加载，模板不再写 vendor script：
    // - SPA 每次进入首页都会重新执行模板脚本，模板里也写 vendor 会重复加载；
    // - three.js 多实例会互相覆盖 window.THREE 并报
    //   "Multiple instances of Three.js being imported"。
    var _vendorPromise = null;

    function loadVendor() {
        if (window.NOM3D) return Promise.resolve();
        if (_vendorPromise) return _vendorPromise;

        _vendorPromise = new Promise(function(resolve, reject) {
            var s = document.createElement('script');
            s.src = _config.vendorUrl;
            s.onload = function() {
                if (window.NOM3D && window.NOM3D.THREE) {
                    resolve();
                } else {
                    _vendorPromise = null;
                    reject(new Error('vendor 已加载但未导出 NOM3D'));
                }
            };
            s.onerror = function() {
                _vendorPromise = null;
                reject(new Error('vendor 加载失败'));
            };
            document.head.appendChild(s);
        });
        return _vendorPromise;
    }

    // === 加载 GLB（带超时，无流式以提升兼容性） ===
    function loadGLB(url, abortSignal) {
        return fetchWithTimeout(url, { cache: 'force-cache' }, _config.fetchTimeoutMs, abortSignal)
            .then(function(res) {
                if (!res.ok) throw new Error('HTTP ' + res.status);
                return res.arrayBuffer();
            })
            .then(function(buffer) {
                setProgress(95); // 下载完成，准备解析
                return buffer;
            });
    }

    // === 初始化渲染器（带 WebGL 检查） ===
    function initRenderer() {
        if (!_viewport) return null;

        var THREE = getTHREE();

        if (!isWebGLAvailable()) {
            throw new Error('WebGL 不可用，当前浏览器或环境不支持三维渲染');
        }

        try {
            // 4K 压力：dpr 上限 1.25（wallboard 模式）/ 2（normal 模式）
            var dprLimit = _mode === 'wallboard' ? 1.25 : 2;
            var renderer = new THREE.WebGLRenderer({ 
                antialias: true, 
                alpha: true,
                failIfMajorPerformanceCaveat: true // 性能不足时拒绝
            });
            renderer.setPixelRatio(Math.min(window.devicePixelRatio, dprLimit));
            renderer.outputColorSpace = THREE.SRGBColorSpace;
            renderer.setSize(_viewport.clientWidth, _viewport.clientHeight);
            // wallboard 模式关闭阴影与 FXAA 以提升性能
            if (_mode === 'wallboard') {
                renderer.shadowMap.enabled = false;
            }
            _viewport.appendChild(renderer.domElement);
            return renderer;
        } catch (e) {
            throw new Error('WebGL 初始化失败：' + e.message);
        }
    }

    // === 初始化场景 ===
    function initScene() {
        var THREE = getTHREE();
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
        var THREE = getTHREE();
        var camera = new THREE.PerspectiveCamera(45, 1, 0.5, 3000);
        camera.position.set(20, 15, 30);
        return camera;
    }

    // === 初始化控制器 ===
    function initControls(camera, domElement) {
        var THREE = getTHREE();
        var controls = new THREE.OrbitControls(camera, domElement);
        controls.enableDamping = true;
        controls.dampingFactor = 0.08;
        controls.target.set(0, 0, 0);
        // 相机变化（拖动/缩放/阻尼/预设过渡）时标记脏渲染，保证 wallboard 模式能实时重绘
        controls.addEventListener('change', markDirty);
        controls.update();
        return controls;
    }

    // === 加载主模型（带解析状态提示） ===
    function loadModel(scene, abortSignal) {
        return loadGLB(_config.glbUrl, abortSignal).then(function(buffer) {
            var THREE = getTHREE();
            // 解析前更新状态
            setStatus('正在解析模型...', 'status');
            
            var loader = new THREE.GLTFLoader();
            return new Promise(function(resolve, reject) {
                // 让 UI 有机会更新
                setTimeout(function() {
                    if (abortSignal.aborted) {
                        reject(new Error('aborted'));
                        return;
                    }
                    
                    try {
                        loader.parse(buffer, '/static/models/', function(gltf) {
                            if (!gltf || !gltf.scene) {
                                reject(new Error('模型解析结果无 scene'));
                                return;
                            }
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
        }, function(err) {
            reject(new Error('模型解析失败：' + (err.message || err)));
        });
    } catch (e) {
        reject(new Error('模型解析异常：' + e.message));
    }
}, 50); // 让 UI 更新状态
            });
        });
    }

    // === 状态着色（F-DASH-07）：healthScore → emissive ===
    // 三通道约束：颜色 + 图例 + 文字 必须同时存在
    // 颜色仅映射到材质 emissive（不改变 opacity）
    var _coloringEnabled = true;
    var _equipmentHealthData = {};

    // 健康分 → 颜色映射
    function getStatusColor(healthScore) {
        var THREE = getTHREE();
        if (healthScore == null || isNaN(healthScore)) {
            return new THREE.Color(0x6b7280); // unknown 灰
        }
        if (healthScore >= 80) {
            return new THREE.Color(0x059669); // healthy 绿
        } else if (healthScore >= 60) {
            return new THREE.Color(0xd97706); // degraded 黄
        } else if (healthScore >= 20) {
            return new THREE.Color(0xdc2626); // risk 红
        } else {
            return new THREE.Color(0x991b1b); // fault 深红
        }
    }

    // 设置状态着色开关
    function setStatusColoring(enabled) {
        _coloringEnabled = enabled;
        applyStatusColors();
    }

    // 更新设备健康数据
    function updateEquipmentHealth(equipmentId, healthData) {
        if (healthData && typeof healthData.healthScore === 'number') {
            _equipmentHealthData[equipmentId] = healthData;
            applyStatusColors();
        }
    }

    // 批量更新设备健康数据
    function updateAllEquipmentHealth(dataMap) {
        _equipmentHealthData = {};
        for (var id in dataMap) {
            if (dataMap[id] && typeof dataMap[id].healthScore === 'number') {
                _equipmentHealthData[id] = dataMap[id];
            }
        }
        applyStatusColors();
    }

    // 应用状态着色到模型（F-DASH-07）：modelObjectName → equipmentId → healthScore → emissive
    function applyStatusColors() {
        if (!_resources.scene || !_resources.model) return;

        // 关闭时清除所有 emissive
        if (!_coloringEnabled) {
            _resources.model.traverse(function(child) {
                if (!child.isMesh || !child.material) return;
                var mats = Array.isArray(child.material) ? child.material : [child.material];
                mats.forEach(function(m) { if (m) m.emissive.setHex(0x000000); });
            });
            if (_mode === 'wallboard') _state.dirty = true;
            return;
        }

        // 无映射模块时跳过，避免 ReferenceError
        if (!window.NOMPlant3DMapping) return;

        // equipment_mapping.json 为权威映射：节点名（modelObjectName）→ equipmentId → 健康分
        window.NOMPlant3DMapping.loadIndex().then(function(idx) {
            _resources.model.traverse(function(child) {
                if (!child.isMesh || !child.name || !child.material) return;
                var entry = idx.byObjectName[child.name];
                if (!entry) return;
                var health = _equipmentHealthData[entry.equipmentId];
                if (!health) return;
                var color = getStatusColor(health.healthScore);
                var mats = Array.isArray(child.material) ? child.material : [child.material];
                mats.forEach(function(m) {
                    if (!m) return;
                    m.emissive.copy(color);
                    m.emissiveIntensity = 0.3;
                });
            });
            if (_mode === 'wallboard') _state.dirty = true;
        });
    }

    // === 加载碰撞代理 ===
    function loadCollision(scene, abortSignal) {
        return loadGLB(_config.collisionUrl, abortSignal).then(function(buffer) {
            var THREE = getTHREE();
            setStatus('正在加载碰撞代理...', 'status');
            
            var loader = new THREE.GLTFLoader();
            return new Promise(function(resolve, reject) {
                setTimeout(function() {
                    if (abortSignal.aborted) {
                        reject(new Error('aborted'));
                        return;
                    }
                    
                    try {
                        loader.parse(buffer, '/static/models/', function(gltf) {
                            // 碰撞代理是可选资产：scene 缺失时直接跳过，不阻塞主模型
                            var coll = (gltf && gltf.scene)
                                || (gltf && gltf.scenes && gltf.scenes[0])
                                || null;
                            if (!coll) {
                                console.warn('NOMPlant3D: collision_proxies 无可用 scene，跳过防穿模');
                                resolve();
                                return;
                            }

                            // 先收集再挂载，避免遍历过程中修改场景树
                            var meshes = [];
                            coll.traverse(function(child) {
                                if (child.isMesh) meshes.push(child);
                            });
                            meshes.forEach(function(mesh) {
                                mesh.visible = false;
                                scene.add(mesh);
                                _resources.collisionNodes.push(mesh);
                            });
                            resolve();
                        }, function(err) {
                            reject(new Error('碰撞代理解析失败：' + (err.message || err)));
                        });
                    } catch (e) {
                        reject(new Error('碰撞代理解析异常：' + e.message));
                    }
                }, 50);
            });
        }).catch(function(err) {
            // 碰撞代理加载失败不阻塞
            console.warn('NOMPlant3D: collision_proxies 加载失败，防穿模不可用：', err);
            setStatus('碰撞代理加载失败，防穿模不可用', 'status');
            return Promise.resolve();
        });
    }

    // === 渲染循环 ===
    function startRenderLoop() {
        if (_resources.animationId) return;
        function loop() {
            if (_state.cancelled) return;
            _resources.animationId = requestAnimationFrame(loop);

            // 先更新控制器：拖动/阻尼/缩放会改变相机并触发 change → markDirty
            if (_resources.controls) _resources.controls.update();

            // wallboard 模式：仅在有变化（脏标记）时绘制，静止后停止渲染
            if (_mode === 'wallboard' && !_state.dirty) return;

            if (_resources.renderer && _resources.scene && _resources.camera) {
                _resources.renderer.render(_resources.scene, _resources.camera);
            }
            if (_mode === 'wallboard') _state.dirty = false;
        }
        loop();
    }

    function stopRenderLoop() {
        if (_resources.animationId) {
            cancelAnimationFrame(_resources.animationId);
            _resources.animationId = null;
        }
    }

    // === 标记脏渲染（wallboard 模式） ===
    function markDirty() {
        _state.dirty = true;
    }

    // === 设置相机预设（wallboard 模式） ===
    function setPreset(presetName) {
        if (!_resources.scene || !_resources.camera || !_resources.controls) {
            console.warn('NOMPlant3D: 三维视图未就绪，无法设置预设');
            return false;
        }

        // 从 views.json 加载预设（通过 fetch）
        return fetch('/static/models/views.json', { cache: 'force-cache' })
            .then(function(res) {
                if (!res.ok) throw new Error('HTTP ' + res.status);
                return res.json();
            })
            .then(function(payload) {
                // views.json 结构为 { schemaVersion, model, views: [...] }
                var list = (payload && payload.views) || payload || [];
                var preset = list.find(function(v) {
                    return v.name === presetName || v.id === presetName;
                });
                if (!preset) {
                    console.warn('NOMPlant3D: 预设未找到: ' + presetName);
                    return false;
                }

                var THREE = getTHREE();
                var pos = preset.positionGlb;
                var target = preset.targetGlb;
                var fov = preset.fovDegrees || 45;

                // 平滑过渡到预设位置
                var startPos = _resources.camera.position.clone();
                var startTarget = _resources.controls.target.clone();
                var endPos = new THREE.Vector3(pos[0], pos[1], pos[2]);
                var endTarget = new THREE.Vector3(target[0], target[1], target[2]);

                var startTime = null;
                var duration = 800; // 800ms 平滑过渡

                function animatePreset(timestamp) {
                    if (!startTime) startTime = timestamp;
                    var elapsed = timestamp - startTime;
                    var t = Math.min(elapsed / duration, 1);
                    // ease-out cubic
                    t = 1 - Math.pow(1 - t, 3);

                    _resources.camera.position.lerpVectors(startPos, endPos, t);
                    _resources.controls.target.lerpVectors(startTarget, endTarget, t);
                    _resources.controls.update();

                    // wallboard 模式：标记脏渲染
                    if (_mode === 'wallboard') {
                        _state.dirty = true;
                    }

                    if (t < 1) {
                        requestAnimationFrame(animatePreset);
                    }
                }

                requestAnimationFrame(animatePreset);
                return true;
            })
            .catch(function(err) {
                console.warn('NOMPlant3D: 预设加载失败:', err);
                return false;
            });
    }

    // === 点选指定坐标（wallboard 模式） ===
    function pickAt(clientX, clientY) {
        if (!_resources.scene || !_resources.camera || !_viewport) {
            console.warn('NOMPlant3D: 三维视图未就绪');
            return null;
        }
        ensurePicker();
        var rect = _viewport.getBoundingClientRect();
        if (!rect.width || !rect.height) return null;

        _picker.pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
        _picker.pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
        _picker.raycaster.setFromCamera(_picker.pointer, _resources.camera);

        var meshes = [];
        _resources.scene.traverse(function(obj) {
            if (obj.isMesh && obj.visible) meshes.push(obj);
        });
        var hits = _picker.raycaster.intersectObjects(meshes, false);
        if (!hits.length) return null;

        var node = hits[0].object;
        var guard = 0;
        while (node && node !== _resources.scene && guard < 12) {
            var name = node.name
                || (node.userData && (node.userData.equipment_id || node.userData.equipmentId))
                || '';
            if (name) return name;
            node = node.parent;
            guard++;
        }
        return null;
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
                        // wallboard 模式：resize 后标记脏渲染
                        if (_mode === 'wallboard') _state.dirty = true;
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

    /** 立即按当前视口尺寸校正渲染器与相机（防止初始化时容器尺寸为 0）。 */
    function forceResize() {
        if (!_viewport || !_resources.renderer || !_resources.camera) return;
        var w = _viewport.clientWidth;
        var h = _viewport.clientHeight;
        if (w > 0 && h > 0) {
            _resources.renderer.setSize(w, h);
            _resources.camera.aspect = w / h;
            _resources.camera.updateProjectionMatrix();
        }
    }

    // === 页面可见性暂停（wallboard 模式） ===
    function setupVisibilityPause() {
        document.addEventListener('visibilitychange', function() {
            _state.visible = !document.hidden;
            if (_mode === 'wallboard') {
                if (_state.visible) {
                    _state.dirty = true;
                    startRenderLoop();
                } else {
                    stopRenderLoop();
                }
            }
        });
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
                // wallboard 模式：聚焦动画期间标记脏渲染
                if (_mode === 'wallboard') _state.dirty = true;
            });
        }).catch(function(err) {
            console.error('映射解析失败:', err);
            setStatus('映射解析失败：' + (err.message || err), 'alert');
        });
    }

    // === 模型点选与设备抽屉（P2-1 / M1，只读） ===
    var _picker = {
        raycaster: null,
        pointer: null,
        selectionHelper: null,
        downAt: null,
        domBound: false
    };

    function escapeHtml(text) {
        return String(text == null ? '' : text)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function ensurePicker() {
        if (_picker.raycaster) return;
        var THREE = getTHREE();
        _picker.raycaster = new THREE.Raycaster();
        _picker.pointer = new THREE.Vector2();
    }

    function clearSelection() {
        if (_picker.selectionHelper && _resources.scene) {
            _resources.scene.remove(_picker.selectionHelper);
            if (typeof _picker.selectionHelper.dispose === 'function') {
                _picker.selectionHelper.dispose();
            }
        }
        _picker.selectionHelper = null;
    }

    function highlightObject(object) {
        var THREE = getTHREE();
        clearSelection();
        if (!object || !_resources.scene) return;
        try {
            _picker.selectionHelper = new THREE.BoxHelper(object, 0x1a56db);
            _picker.selectionHelper.material.depthTest = false;
            _resources.scene.add(_picker.selectionHelper);
        } catch (e) {
            // 高亮失败不影响只读浏览
        }
    }

    function closeDrawer() {
        var drawer = _container && _container.querySelector('[data-plant3d-drawer]');
        if (!drawer) return;
        drawer.hidden = true;
        drawer.setAttribute('aria-hidden', 'true');
    }

    function openDrawer(entry) {
        var drawer = _container.querySelector('[data-plant3d-drawer]');
        if (!drawer) return;
        var body = drawer.querySelector('[data-plant3d-drawer-body]');
        if (!body) return;

        var displayName = entry.displayName || entry.deviceCode || entry.equipmentId;
        drawer.hidden = false;
        drawer.setAttribute('aria-hidden', 'false');
        body.innerHTML = '<p class="plant3d-drawer-loading">加载设备信息...</p>';

        var url = '/api/equipment/' + encodeURIComponent(entry.equipmentId);
        fetch(url, { headers: { Accept: 'application/json' }, credentials: 'same-origin' })
            .then(function(res) {
                if (!res.ok) throw new Error('HTTP ' + res.status);
                return res.json();
            })
            .then(function(payload) {
                var data = payload && payload.data ? payload.data : null;
                if (!data) throw new Error('无数据');
                var score = typeof data.healthScore === 'number' ? data.healthScore.toFixed(0) : '—';
                var alerts = typeof data.warningCount === 'number' ? String(data.warningCount) : '—';
                body.innerHTML = [
                    '<h3 class="plant3d-drawer-title">' + escapeHtml(displayName) + '</h3>',
                    '<dl class="plant3d-drawer-meta">',
                    '<dt>设备编号</dt><dd>' + escapeHtml(entry.equipmentId) + '</dd>',
                    '<dt>健康分</dt><dd>' + score + '</dd>',
                    '<dt>活跃预警</dt><dd>' + alerts + '</dd>',
                    '</dl>',
                    '<a class="btn btn-primary btn-block" href="/equipment/' + encodeURIComponent(entry.equipmentId) + '">查看设备 360</a>',
                    '<p class="plant3d-drawer-note">三维视图为只读定位辅助，不提供操作指令。</p>'
                ].join('');
            })
            .catch(function(err) {
                body.innerHTML = '<p class="plant3d-drawer-error">设备信息加载失败：'
                    + escapeHtml(err.message || String(err)) + '</p>';
            });
    }

    function resolveAndSelect(objectName, object) {
        NOMPlant3DMapping.findByObjectName(objectName).then(function(entry) {
            if (!entry) {
                setStatus('该位置未登记设备', 'status');
                return;
            }
            highlightObject(object);
            openDrawer(entry);
            setStatus('已选中 ' + (entry.displayName || entry.deviceCode), 'status');
        }).catch(function() {
            setStatus('设备映射解析失败', 'alert');
        });
    }

    function handlePick(event) {
        if (!_resources.scene || !_resources.camera || !_viewport) return;
        ensurePicker();
        var rect = _viewport.getBoundingClientRect();
        if (!rect.width || !rect.height) return;

        _picker.pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        _picker.pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
        _picker.raycaster.setFromCamera(_picker.pointer, _resources.camera);

        var meshes = [];
        _resources.scene.traverse(function(obj) {
            if (obj.isMesh && obj.visible) meshes.push(obj);
        });
        var hits = _picker.raycaster.intersectObjects(meshes, false);
        if (!hits.length) {
            clearSelection();
            closeDrawer();
            return;
        }

        var node = hits[0].object;
        var guard = 0;
        while (node && node !== _resources.scene && guard < 12) {
            var name = node.name
                || (node.userData && (node.userData.equipment_id || node.userData.equipmentId))
                || '';
            if (name) {
                resolveAndSelect(name, node);
                return;
            }
            node = node.parent;
            guard += 1;
        }
        setStatus('该位置未登记设备', 'status');
    }

    function setupModelPicker() {
        if (!_viewport || _picker.domBound) return;
        _picker.domBound = true;

        _viewport.addEventListener('pointerdown', function(e) {
            _picker.downAt = { x: e.clientX, y: e.clientY, t: Date.now() };
        });

        _viewport.addEventListener('pointerup', function(e) {
            var down = _picker.downAt;
            _picker.downAt = null;
            if (!down) return;
            // 拖拽视角或长按不视为点选
            if (Math.abs(e.clientX - down.x) > 5 || Math.abs(e.clientY - down.y) > 5) return;
            if (Date.now() - down.t > 300) return;
            handlePick(e);
        });

        var closeBtn = _container.querySelector('[data-plant3d-drawer-close]');
        if (closeBtn) {
            closeBtn.addEventListener('click', function() {
                clearSelection();
                closeDrawer();
            });
        }

        _viewport.addEventListener('keydown', function(e) {
            if (e.key === 'Escape') {
                clearSelection();
                closeDrawer();
            }
        });
    }

    // === 设备搜索定位（P2-1 / M4，复用 focusEquipment） ===
    function setupSearch() {
        var input = _container.querySelector('[data-plant3d-search]');
        if (!input) return;
        input.addEventListener('keydown', function(e) {
            if (e.key !== 'Enter') return;
            var query = (input.value || '').trim();
            if (!query) return;
            focusEquipment(query);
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
        if (_statusEl) _statusEl.style.display = '';
        setProgress(0);

        return loadVendor().then(function() {
            if (_state.cancelled) throw new Error('cancelled');

            // 检查 WebGL
            if (!isWebGLAvailable()) {
                throw new Error('WebGL 不可用，当前浏览器或环境不支持三维渲染');
            }

            // 初始化渲染管线
            setStatus('正在初始化渲染器...', 'status');
            _resources.renderer = initRenderer();
            _resources.scene = initScene();
            _resources.camera = initCamera();
            _resources.controls = initControls(_resources.camera, _resources.renderer.domElement);
            _viewport.appendChild(_resources.renderer.domElement);
            setProgress(50);

            // 并行加载模型 + 碰撞代理
            setStatus('正在下载模型数据...', 'status');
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
            forceResize();

            // `.plant3d-status` 是覆盖整个视口的半透明遮罩，
            // 加载完成后必须隐藏，否则会盖住 canvas（表现为"有蒙版、模型看不见"）。
            setTimeout(function() {
                if (_statusEl && _state.loaded) _statusEl.style.display = 'none';
            }, 600);
        }).catch(function(err) {
            if (_state.cancelled) return;
            _state.failed = true;
            _state.loading = false;
            
            var msg = '加载失败';
            if (err.message) {
                if (err.message.indexOf('HTTP') === 0) {
                    msg = '模型文件下载失败：' + err.message;
                } else if (err.message.indexOf('WebGL') === 0) {
                    msg = err.message;
                } else if (err.message.indexOf('解析') === 0) {
                    msg = err.message;
                } else if (err.message === 'aborted') {
                    msg = '加载已取消';
                } else {
                    msg = '加载失败：' + err.message;
                }
            }
            
            console.error('NOMPlant3D load error:', err);
            setStatus(msg, 'alert');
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

        clearSelection();
        closeDrawer();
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

        // 3. 检测模式：wallboard 模式（data-mode="wallboard"）
        _mode = _container.getAttribute('data-mode') || 'normal';
        if (_mode === 'wallboard') {
            // wallboard 模式：全屏铺满、自动加载、无折叠
            _container.setAttribute('data-autoload', 'true');
            if (_loadBtn) _loadBtn.style.display = 'none';
        } else {
            // normal 模式：原有自动加载逻辑
            var autoload = localStorage.getItem('nom.plant3d.autoload');
            if (autoload === '0') {
                _container.setAttribute('data-autoload', 'false');
                if (_loadBtn) _loadBtn.style.display = '';
                setStatus('点击加载按钮查看三维模型', 'status');
            } else {
                _container.setAttribute('data-autoload', 'true');
                if (_loadBtn) _loadBtn.style.display = 'none';
            }
        }

        // 4. 绑定加载按钮
        if (_loadBtn) {
            _loadBtn.addEventListener('click', function() {
                _loadBtn.style.display = 'none';
                _container.setAttribute('data-autoload', 'true');
                load();
            });
        }

        // 5. 事件委托与三维交互（P2-1：模型点选 + 搜索定位）
        setupEquipmentClickHandler();
        setupModelPicker();
        setupSearch();

        // 6. 页面可见性暂停（wallboard 模式）
        setupVisibilityPause();

        // 7. 暴露全局
        window.__nomPlant3D = {
            load: load,
            destroy: destroy,
            focusEquipment: focusEquipment,
            isLoaded: function() { return _state.loaded; },
            setPreset: setPreset,
            pickAt: pickAt,
            markDirty: markDirty,
            getMode: function() { return _mode; },
            // F-DASH-07 状态着色
            setStatusColoring: setStatusColoring,
            updateEquipmentHealth: updateEquipmentHealth,
            updateAllEquipmentHealth: updateAllEquipmentHealth,
            coloringEnabled: _coloringEnabled
        };

        // 8. 注册清理钩子（SPA 切页）
        if (window.__nomPlant3DCleanup) {
            window.__nomPlant3DCleanup();
        }
        window.__nomPlant3DCleanup = function() {
            destroy();
            window.__nomPlant3D = null;
            window.__nomPlant3DCleanup = null;
        };

        // 9. 自动加载（normal 模式按本地设置；wallboard 模式恒为 true）
        if (_container.getAttribute('data-autoload') === 'true') {
            load();
        }
    }

    // DOM ready 后初始化
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();