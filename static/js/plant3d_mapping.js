/**
 * 设备/模型映射索引（F-DASH-06）
 * 解析 equipment_mapping.json + device_alias_mapping.json，
 * 建立 deviceCode → equipmentId → modelObjectName 三级索引，
 * 检测 modelObjectName 重复。
 */
(function() {
    'use strict';

    /** @typedef {{ deviceCode: string, equipmentId: string, modelObjectName: string, displayName: string }} MappingEntry */

    /** 单例索引 */
    var _index = null;
    var _loadingPromise = null;

    /**
     * 加载并构建索引。返回 Promise<Index>，重复调用复用同一 Promise。
     * @returns {Promise<Index>}
     */
    function loadIndex() {
        if (_index) return Promise.resolve(_index);
        if (_loadingPromise) return _loadingPromise;

        _loadingPromise = Promise.all([
            fetch('/static/models/equipment_mapping.json', { cache: 'force-cache' }),
            fetch('/static/models/device_alias_mapping.json', { cache: 'force-cache' })
        ]).then(function(responses) {
            if (!responses[0].ok) throw new Error('equipment_mapping.json 加载失败');
            return Promise.all([responses[0].json(), responses[1].json()]);
        }).then(function(data) {
            var mapping = data[0];
            var alias = data[1];
            var byDeviceCode = {};
            var byEquipmentId = {};
            var byObjectName = {};
            var duplicates = [];
            var seenObjectNames = {};

            // 1. 首页关注设备（最高优先级）
            if (alias.homepageFocus && Array.isArray(alias.homepageFocus)) {
                alias.homepageFocus.forEach(function(entry) {
                    var code = entry.deviceCode || '';
                    var eqId = entry.equipmentId || '';
                    var objName = entry.modelObjectName || '';
                    if (!code || !eqId || !objName) return;
                    byDeviceCode[code] = { deviceCode: code, equipmentId: eqId, modelObjectName: objName, displayName: entry.displayName || code };
                    byEquipmentId[eqId] = { deviceCode: code, equipmentId: eqId, modelObjectName: objName, displayName: entry.displayName || code };
                    if (seenObjectNames[objName]) {
                        duplicates.push(objName);
                    }
                    seenObjectNames[objName] = true;
                    byObjectName[objName] = { deviceCode: code, equipmentId: eqId, modelObjectName: objName, displayName: entry.displayName || code };
                });
            }

            // 2. 常用 drill-down 别名
            if (alias.aliases && Array.isArray(alias.aliases)) {
                alias.aliases.forEach(function(entry) {
                    var code = entry.deviceCode || '';
                    var eqId = entry.equipmentId || '';
                    var objName = entry.modelObjectName || '';
                    if (!code || !eqId || !objName) return;
                    if (byDeviceCode[code]) return; // 首页已登记，不覆盖
                    byDeviceCode[code] = { deviceCode: code, equipmentId: eqId, modelObjectName: objName, displayName: entry.displayName || code };
                    byEquipmentId[eqId] = { deviceCode: code, equipmentId: eqId, modelObjectName: objName, displayName: entry.displayName || code };
                    if (seenObjectNames[objName]) {
                        if (duplicates.indexOf(objName) === -1) duplicates.push(objName);
                    }
                    seenObjectNames[objName] = true;
                });
            }

            // 3. 全量 equipment_mapping（兜底，仅当别名未登记时）
            if (mapping.equipment && Array.isArray(mapping.equipment)) {
                mapping.equipment.forEach(function(entry) {
                    var eqId = entry.equipmentId || '';
                    var objName = entry.modelObjectName || '';
                    if (!eqId || !objName) return;
                    if (byEquipmentId[eqId]) return; // 别名已登记
                    byEquipmentId[eqId] = { deviceCode: eqId, equipmentId: eqId, modelObjectName: objName, displayName: entry.equipmentName || eqId };
                    if (seenObjectNames[objName]) {
                        if (duplicates.indexOf(objName) === -1) duplicates.push(objName);
                    }
                    seenObjectNames[objName] = true;
                });
            }

            _index = {
                byDeviceCode: byDeviceCode,
                byEquipmentId: byEquipmentId,
                byObjectName: byObjectName,
                duplicates: duplicates,
                totalEquipment: Object.keys(byEquipmentId).length,
                totalAliases: Object.keys(byDeviceCode).length
            };
            return _index;
        }).catch(function(err) {
            _loadingPromise = null;
            throw err;
        });

        return _loadingPromise;
    }

    /**
     * 按设备码（如 RCP-001）查找。
     * @param {string} deviceCode
     * @returns {Promise<MappingEntry|null>}
     */
    function findByDeviceCode(deviceCode) {
        return loadIndex().then(function(idx) {
            return idx.byDeviceCode[deviceCode] || null;
        });
    }

    /**
     * 按 equipmentId（如 NIS-REB-005）查找。
     * @param {string} equipmentId
     * @returns {Promise<MappingEntry|null>}
     */
    function findByEquipmentId(equipmentId) {
        return loadIndex().then(function(idx) {
            return idx.byEquipmentId[equipmentId] || null;
        });
    }

    /**
     * 按 modelObjectName（如 React_Coolant_Pump_001）查找。
     * @param {string} objectName
     * @returns {Promise<MappingEntry|null>}
     */
    function findByObjectName(objectName) {
        return loadIndex().then(function(idx) {
            return idx.byObjectName[objectName] || null;
        });
    }

    /**
     * 检查对象名是否重复。
     * @returns {Promise<string[]>}
     */
    function getDuplicateNames() {
        return loadIndex().then(function(idx) {
            return idx.duplicates;
        });
    }

    /**
     * 解析设备标识：优先按 deviceCode，回退按 equipmentId。
     * @param {string} id 设备码或 equipmentId
     * @returns {Promise<{ entry: MappingEntry|null, kind: 'deviceCode'|'equipmentId'|'notFound' }>}
     */
    function resolve(id) {
        return loadIndex().then(function(idx) {
            if (idx.byDeviceCode[id]) {
                return { entry: idx.byDeviceCode[id], kind: 'deviceCode' };
            }
            if (idx.byEquipmentId[id]) {
                return { entry: idx.byEquipmentId[id], kind: 'equipmentId' };
            }
            return { entry: null, kind: 'notFound' };
        });
    }

    // 暴露到全局
    window.NOMPlant3DMapping = {
        loadIndex: loadIndex,
        findByDeviceCode: findByDeviceCode,
        findByEquipmentId: findByEquipmentId,
        findByObjectName: findByObjectName,
        getDuplicateNames: getDuplicateNames,
        resolve: resolve
    };
})();