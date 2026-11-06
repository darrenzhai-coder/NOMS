/**
 * 运行时工具 - 时区与本地化
 * 提供 UTC 时间转换与数字格式化功能（C-FE-13）
 */

(function() {
    'use strict';

    /**
     * UTC 时间转本地时间格式化字符串
     * @param {string} utcString - UTC 时间字符串（ISO 8601）
     * @param {string} [tz] - 时区（默认使用浏览器时区）
     * @returns {string} 格式化后的本地时间字符串
     */
    function formatDateTime(utcString, tz) {
        if (!utcString) return '-';
        
        try {
            const date = new Date(utcString);
            if (isNaN(date.getTime())) return '-';
            
            const options = {
                year: 'numeric',
                month: '2-digit',
                day: '2-digit',
                hour: '2-digit',
                minute: '2-digit',
                second: '2-digit',
                hour12: false,
                timeZone: tz || Intl.DateTimeFormat().resolvedOptions().timeZone
            };
            
            return new Intl.DateTimeFormat('zh-CN', options).format(date);
        } catch (e) {
            return utcString;
        }
    }

    /**
     * 数字格式化（显式指定，不依赖浏览器 locale）
     * @param {number} value - 数值
     * @param {number} [decimals=0] - 小数位数
     * @param {string} [unit] - 单位后缀
     * @returns {string} 格式化后的字符串
     */
    function formatNumber(value, decimals, unit) {
        if (value === null || value === undefined) return '-';
        
        const dec = decimals || 0;
        let formatted = Number(value).toFixed(dec);
        
        // 添加千分位
        const parts = formatted.split('.');
        parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
        
        formatted = parts.join('.');
        
        if (unit) {
            formatted += ' ' + unit;
        }
        
        return formatted;
    }

    /**
     * 获取当前客户端时区
     * @returns {string} 时区名称（如 "Asia/Shanghai"）
     */
    function getClientTimezone() {
        try {
            return Intl.DateTimeFormat().resolvedOptions().timeZone;
        } catch (e) {
            return 'UTC';
        }
    }

    // 导出到全局
    window.formatDateTime = formatDateTime;
    window.formatNumber = formatNumber;
    window.getClientTimezone = getClientTimezone;

    // 将时区写入 meta 标签（供服务端使用）
    document.addEventListener('DOMContentLoaded', function() {
        var tzMeta = document.querySelector('meta[name="client-tz"]');
        if (tzMeta) {
            tzMeta.content = getClientTimezone();
        }
    });

})();