/**
 * 相机聚焦算法（F-DASH-06）
 * 包围盒计算、距离推算、方位保持、800ms 缓动、防穿模。
 */
(function() {
    'use strict';

    var _three = null;

    /** 惰性获取 THREE（SPA 动态插入脚本不保证执行顺序）。 */
    function getTHREE() {
        if (_three) return _three;
        var pkg = window.NOM3D;
        if (!pkg || !pkg.THREE) throw new Error('三维渲染库未就绪');
        _three = Object.assign({}, pkg.THREE, {
            GLTFLoader: pkg.GLTFLoader,
            OrbitControls: pkg.OrbitControls
        });
        return _three;
    }

    // === 配置 ===
    var FOCUS_DURATION_MS = 800;
    var FOV_PADDING = 1.35;
    var MIN_DISTANCE = 2;
    var MAX_DISTANCE = 120;
    var BOX_HELPER_DURATION_MS = 2000;
    var BOX_HELPER_COLOR = 0x4FC3F7; // 中性青色
    var DEFAULT_CAMERA_Y = 1.8;

    // === 缓动函数 ===
    function easeInOutCubic(t) {
        return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    }

    // === 包围盒 ===
    /**
     * 计算节点的世界包围盒（含子网格）。
     * @param {THREE.Object3D} node
     * @returns {{ center: THREE.Vector3, size: THREE.Vector3, radius: number }}
     */
    function computeBoundingBox(node) {
        var THREE = getTHREE();
        node.updateMatrixWorld(true);
        var box = new THREE.Box3().setFromObject(node);
        var size = new THREE.Vector3();
        box.getSize(size);
        var center = new THREE.Vector3();
        box.getCenter(center);

        // 空盒回退
        if (size.x === 0 && size.y === 0 && size.z === 0) {
            size.set(1, 1, 1);
        }

        var radius = Math.max(size.x, size.y, size.z) / 2;
        radius = Math.max(radius, 0.5);

        return { center: center, size: size, radius: radius };
    }

    // === 相机距离 ===
    /**
     * 根据 fov、aspect、包围盒半径推算相机距离。
     * @param {number} radius 包围盒半径
     * @param {number} fovDegrees 相机 fov（度）
     * @param {number} aspect 宽高比
     * @returns {number} 距离（米）
     */
    function computeDistance(radius, fovDegrees, aspect) {
        var vFov = fovDegrees * Math.PI / 180;
        var hFov = 2 * Math.atan(Math.tan(vFov / 2) * aspect);
        var dV = radius / Math.sin(vFov / 2);
        var dH = radius / Math.sin(hFov / 2);
        var d = Math.max(dV, dH) * FOV_PADDING;
        d = Math.max(MIN_DISTANCE, Math.min(MAX_DISTANCE, d));
        return d;
    }

    // === 方位保持 ===
    /**
     * 计算保持当前方位的相机位置。
     * @param {THREE.Vector3} center 目标中心
     * @param {THREE.Vector3} currentPos 当前相机位置
     * @param {THREE.Vector3} currentTarget 当前 controls.target
     * @param {number} distance 推算距离
     * @returns {{ position: THREE.Vector3, valid: boolean }}
     */
    function computePositionKeepBearing(center, currentPos, currentTarget, distance) {
        var THREE = getTHREE();
        var dir = new THREE.Vector3().subVectors(currentPos, currentTarget);
        var len = dir.length();
        if (len < 0.01) {
            // 无效方向：回退默认东南上方
            var fallback = new THREE.Vector3(1, 0.8, 1).normalize().multiplyScalar(distance).add(center);
            return { position: fallback, valid: false };
        }
        dir.normalize();
        var newPos = dir.multiplyScalar(distance).add(center);
        // 防穿模：y 下限
        if (newPos.y < DEFAULT_CAMERA_Y) newPos.y = DEFAULT_CAMERA_Y;
        return { position: newPos, valid: true };
    }

    // === 防穿模（碰撞代理） ===
    /**
     * 用 collision_proxies.glb 的包围盒做点包含检测。
     * @param {THREE.Vector3} camPos 候选相机位置
     * @param {THREE.Object3D[]} collisionNodes 碰撞代理节点数组
     * @param {THREE.Vector3} center 目标中心
     * @param {THREE.Vector3} dir 视线方向
     * @returns {THREE.Vector3} 修正后的相机位置
     */
    function avoidCollision(camPos, collisionNodes, center, dir) {
        if (!collisionNodes || collisionNodes.length === 0) return camPos;

        var THREE = getTHREE();
        var pos = camPos.clone();
        var step = 0.05 * dir.length();
        var maxSteps = 20;

        for (var i = 0; i < maxSteps; i++) {
            var hit = false;
            for (var j = 0; j < collisionNodes.length; j++) {
                var node = collisionNodes[j];
                node.updateMatrixWorld(true);
                var box = new THREE.Box3().setFromObject(node);
                if (box.containsPoint(pos)) {
                    hit = true;
                    break;
                }
            }
            if (!hit) break;
            pos.addScaledVector(dir, -step);
            if (pos.y < DEFAULT_CAMERA_Y) pos.y = DEFAULT_CAMERA_Y;
        }

        // 仍命中则抬高 y
        var stillHit = false;
        for (var j = 0; j < collisionNodes.length; j++) {
            var node = collisionNodes[j];
            node.updateMatrixWorld(true);
            var box = new THREE.Box3().setFromObject(node);
            if (box.containsPoint(pos)) {
                stillHit = true;
                break;
            }
        }
        if (stillHit) {
            pos.y += 2;
        }

        return pos;
    }

    // === 聚焦动画 ===
    /**
     * 执行聚焦动画。
     * @param {THREE.WebGLRenderer} renderer
     * @param {THREE.PerspectiveCamera} camera
     * @param {THREE.OrbitControls} controls
     * @param {THREE.Object3D} targetNode 目标节点
     * @param {THREE.Object3D[]} [collisionNodes] 碰撞代理节点
     * @param {Function} [onDone] 完成回调
     * @returns {{ cancel: Function }}
     */
    function focus(renderer, camera, controls, targetNode, collisionNodes, onDone) {
        var THREE = getTHREE();
        var startTime = null;
        var rafId = null;
        var cancelled = false;

        var startPos = camera.position.clone();
        var startTarget = controls.target.clone();

        var bbox = computeBoundingBox(targetNode);
        var distance = computeDistance(bbox.radius, camera.fov, camera.aspect);
        var bearing = computePositionKeepBearing(bbox.center, camera.position, controls.target, distance);
        var endPos = bearing.position;
        var endTarget = bbox.center.clone();

        // 防穿模
        var dir = new THREE.Vector3().subVectors(endPos, endTarget);
        endPos = avoidCollision(endPos, collisionNodes || [], bbox.center, dir);

        // 临时禁用控制
        controls.enabled = false;

        // 高亮框
        var boxHelper = new THREE.Box3Helper(new THREE.Box3().setFromObject(targetNode), BOX_HELPER_COLOR);
        renderer.scene.add(boxHelper);

        // 2 秒后移除高亮
        setTimeout(function() {
            renderer.scene.remove(boxHelper);
            if (boxHelper.geometry) boxHelper.geometry.dispose();
            if (boxHelper.material) boxHelper.material.dispose();
        }, BOX_HELPER_DURATION_MS);

        function tick(time) {
            if (cancelled) return;
            if (!startTime) startTime = time;
            var elapsed = time - startTime;
            var t = Math.min(1, elapsed / FOCUS_DURATION_MS);
            var eased = easeInOutCubic(t);

            camera.position.lerpVectors(startPos, endPos, eased);
            controls.target.lerpVectors(startTarget, endTarget, eased);
            controls.update();

            if (t < 1) {
                rafId = requestAnimationFrame(tick);
            } else {
                controls.enabled = true;
                if (onDone) onDone();
            }
        }

        rafId = requestAnimationFrame(tick);

        return {
            cancel: function() {
                cancelled = true;
                if (rafId) cancelAnimationFrame(rafId);
                controls.enabled = true;
                if (onDone) onDone();
            }
        };
    }

    // === 解析设备标识并聚焦 ===
    /**
     * @param {string} equipmentId 设备 ID
     * @param {THREE.Scene} scene
     * @param {THREE.WebGLRenderer} renderer
     * @param {THREE.PerspectiveCamera} camera
     * @param {THREE.OrbitControls} controls
     * @param {THREE.Object3D[]} collisionNodes
     * @param {Function} onResult 回调 { status: 'hit'|'duplicate'|'missing'|'notFound', message: string }
     * @returns {{ cancel: Function }|null}
     */
    function focusOnEquipment(equipmentId, scene, renderer, camera, controls, collisionNodes, onResult) {
        // 1. 精确匹配 modelObjectName
        var node = scene.getObjectByName(equipmentId);
        if (!node) {
            // 回退：遍历 userData.equipment_id
            var found = null;
            scene.traverse(function(child) {
                if (found) return;
                if (child.userData && child.userData.equipment_id === equipmentId) {
                    found = child;
                }
            });
            node = found;
        }

        if (!node) {
            if (onResult) onResult({ status: 'missing', message: '该设备在三维模型中未找到对应节点' });
            return null;
        }

        // 2. 检测重名（同名节点取第一个，但提示）
        var siblings = [];
        if (node.parent) {
            siblings = node.parent.children.filter(function(c) { return c.name === node.name; });
        }
        if (siblings.length > 1) {
            if (onResult) onResult({ status: 'duplicate', message: '模型中存在多个同名节点，定位可能不精确' });
        }

        // 3. 执行聚焦
        if (onResult) onResult({ status: 'hit', message: '正在定位...' });
        return focus(renderer, camera, controls, node, collisionNodes, function() {
            if (onResult) onResult({ status: 'hit', message: '已定位' });
        });
    }

    // 暴露到全局
    window.NOMPlant3DCamera = {
        computeBoundingBox: computeBoundingBox,
        computeDistance: computeDistance,
        computePositionKeepBearing: computePositionKeepBearing,
        avoidCollision: avoidCollision,
        focus: focus,
        focusOnEquipment: focusOnEquipment,
        easeInOutCubic: easeInOutCubic,
        CONFIG: {
            FOCUS_DURATION_MS: FOCUS_DURATION_MS,
            FOV_PADDING: FOV_PADDING,
            MIN_DISTANCE: MIN_DISTANCE,
            MAX_DISTANCE: MAX_DISTANCE,
            BOX_HELPER_DURATION_MS: BOX_HELPER_DURATION_MS
        }
    };
})();