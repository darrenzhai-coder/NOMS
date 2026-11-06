/**
 * 设备360页面逻辑 - F-EQ-02/03, F-HEAL, F-RUL
 */
(function() {
    'use strict';

    /**
     * @typedef {{id:string,system_id:string,code:string,name:string,model:string|null,category:string,rated_power:number|null,design_life_hours:number|null,status:string,commissioned_at:string|null,health_score:number}} Equipment
     * @typedef {{id:string,equipment_id:string,component_id:string|null,metric:string,unit:string,range_min:number,range_max:number,sampling_interval_seconds:number,status:string}} Sensor
     * @typedef {{equipment_id:string,sensor_id:string,metric:string,t_seconds:number,value:number,is_anomalous:boolean,fault_mode_code:string|null,degradation:number|null}} DataPoint
     * @typedef {{score:number,level:string,trend:number,trend_direction:string,confidence:number,evidence:string[],model_version:string,rule_version:string}} HealthScore
     * @typedef {{point_estimate:number|null,lower_bound:number|null,upper_bound:number|null,status:string,confidence:number,degradation:number|null,method:string}} RulEstimate
     * @typedef {{sensor_id:string,observed_at:string,grade:string,issues:string[],reasons:string[]}} QualityCheckResult
     */

    var HL = {'HEALTHY':'#059669','DEGRADED':'#d97706','AT_RISK':'#ea580c','CRITICAL':'#dc2626','FAILED':'#7f1d1d'};
    var RL = {'ESTIMATED':'可估计','UNCERTAIN':'不确定','INSUFFICIENT':'数据不足'};
    var GL = {'GOOD':'#059669','DEGRADED':'#d97706','BAD':'#dc2626'};
    var GT = {'GOOD':'良好','DEGRADED':'退化','BAD':'异常'};

    class EquipmentDetailPage {
        constructor(apiClient, container, equipmentId) {
            this.api = apiClient;
            this.container = container || document.body;
            this.equipmentId = equipmentId;
            this.charts = new Map();
        }

        async init() {
            var sc = this.container.querySelector('#detail-state');
            if (sc) sc.dataset.state = 'loading';
            try {
                var eq = await this.loadBasic();
                if (!eq) return;
                this.renderBasic(eq);
                var r = await Promise.allSettled([
                    this.loadTelemetry(), this.loadHealth(), this.loadRul(),
                    this.loadQuality(), this.loadSensors()
                ]);
                if (r[0].status === 'fulfilled' && r[0].value) this.renderTelemetryChart(r[0].value);
                if (r[1].status === 'fulfilled' && r[1].value) this.renderHealthCard(r[1].value);
                if (r[2].status === 'fulfilled' && r[2].value) this.renderRulCard(r[2].value);
                if (r[3].status === 'fulfilled' && r[3].value) this.renderQuality(r[3].value);
                if (r[4].status === 'fulfilled' && r[4].value) this.renderSensors(r[4].value);
                if (sc) sc.dataset.state = 'loaded';
            } catch (err) {
                console.error('Init error:', err);
                this.showErrorState(err);
            }
        }

        async loadBasic() {
            try {
                return /** @type {Equipment} */ (await this.api.get('/api/equipment/' + this.equipmentId));
            } catch (err) {
                console.error('Load basic error:', err);
                if (err.code === 404) this.showEmptyState();
                else if (err.code === 403) this.showForbiddenState();
                else this.showErrorState(err);
                return null;
            }
        }

        async loadTelemetry(from, to, metrics) {
            try {
                var p = {};
                if (from) p.from = from;
                if (to) p.to = to;
                if (metrics && metrics.length) p.metrics = metrics.join(',');
                return /** @type {DataPoint[]} */ (await this.api.get('/api/equipment/' + this.equipmentId + '/telemetry', p) || []);
            } catch (err) { console.error('Load telemetry error:', err); return []; }
        }

        async loadHealth() {
            try { return /** @type {HealthScore} */ (await this.api.get('/api/equipment/' + this.equipmentId + '/health')); }
            catch (err) { console.error('Load health error:', err); return null; }
        }

        async loadRul() {
            try { return /** @type {RulEstimate} */ (await this.api.get('/api/equipment/' + this.equipmentId + '/rul')); }
            catch (err) { console.error('Load RUL error:', err); return null; }
        }

        async loadQuality() {
            try { return /** @type {QualityCheckResult[]} */ (await this.api.get('/api/equipment/' + this.equipmentId + '/quality') || []); }
            catch (err) { console.error('Load quality error:', err); return []; }
        }

        async loadSensors() {
            try { return /** @type {Sensor[]} */ (await this.api.get('/api/equipment/' + this.equipmentId + '/sensors') || []); }
            catch (err) { console.error('Load sensors error:', err); return []; }
        }

        renderBasic(eq) {
            var c = this.container.querySelector('#basic-info');
            if (!c || !eq) return;
            document.getElementById('equipment-name').textContent = this._e(eq.name);
            c.innerHTML =
                '<div class="info-item"><span class="info-label">设备编码</span><span class="info-value">' + this._e(eq.code) + '</span></div>' +
                '<div class="info-item"><span class="info-label">分类</span><span class="info-value">' + this._e(eq.category) + '</span></div>' +
                '<div class="info-item"><span class="info-label">状态</span><span class="info-value">' + this._e(eq.status) + '</span></div>' +
                '<div class="info-item"><span class="info-label">额定功率</span><span class="info-value">' + (eq.rated_power != null ? this._e(eq.rated_power) + ' kW' : '-') + '</span></div>' +
                '<div class="info-item"><span class="info-label">设计寿命</span><span class="info-value">' + (eq.design_life_hours != null ? this._e(eq.design_life_hours) + ' 小时' : '-') + '</span></div>' +
                '<div class="info-item"><span class="info-label">投运时间</span><span class="info-value">' + this._e(formatDateTime(eq.commissioned_at)) + '</span></div>';
        }

        renderTelemetryChart(points) {
            var cv = this.container.querySelector('#time-series-chart');
            if (!cv) return;
            if (!points || !points.length) {
                var ctx = cv.getContext('2d');
                ctx.clearRect(0, 0, cv.width, cv.height);
                ctx.fillStyle = '#f3f4f6'; ctx.fillRect(0, 0, cv.width, cv.height);
                ctx.fillStyle = '#6b7280'; ctx.font = '14px sans-serif'; ctx.textAlign = 'center';
                ctx.fillText('暂无时序数据', cv.width / 2, cv.height / 2);
                return;
            }
            var data = points.map(function(p) {
                return { label: formatDateTime(new Date(p.t_seconds * 1000).toISOString()), value: p.value };
            });
            var chart = createChart('time-series-chart', 'line', data, { title: '时序曲线', scales: { y: { beginAtZero: true } } });
            if (chart) this.charts.set('telemetry', chart);
        }

        renderHealthCard(score) {
            var c = this.container.querySelector('#health-card');
            if (!c || !score) return;
            var el = score.evidence || [];
            createConclusionCard(c, {
                status: score.confidence >= 0.7 ? 'confirmed' : score.confidence >= 0.4 ? 'uncertain' : 'insufficient',
                confidence: score.confidence,
                evidence: el.map(function(e, i) { return { source: '判据 ' + (i + 1), value: e, contribution: 1 / Math.max(el.length, 1) }; }),
                suggestions: score.score < 60 ? ['建议进行设备检修', '关注退化趋势'] : ['运行正常'],
                similarCases: [],
                actions: [{ label: '查看诊断详情', url: '/diagnosis/' + this.equipmentId }]
            });
        }

        renderRulCard(estimate) {
            var sec = this._ensureSection('rul-section', '剩余寿命预测', 'health-card');
            if (!sec || !estimate) return;
            var c = sec.querySelector('#rul-card');
            if (!c) { c = document.createElement('div'); c.id = 'rul-card'; c.className = 'card'; sec.appendChild(c); }
            var sl = RL[estimate.status] || estimate.status;
            var sc = estimate.status === 'INSUFFICIENT' ? '#6b7280' : HL[estimate.status] || '#1a56db';
            var h = '<div style="display:flex;align-items:center;gap:0.75rem;margin-bottom:0.75rem">' +
                '<span style="color:' + sc + ';font-weight:600">' + sl + '</span>' +
                '<span style="color:#6b7280;font-size:0.875rem">置信度: ' + (estimate.confidence * 100).toFixed(1) + '%</span></div>';
            if (estimate.point_estimate != null) {
                h += '<div style="font-size:1.5rem;font-weight:600;margin:0.5rem 0">' +
                    Math.round(estimate.point_estimate).toLocaleString() +
                    ' <span style="font-size:0.875rem;font-weight:400;color:#6b7280">小时</span></div>';
                if (estimate.lower_bound != null && estimate.upper_bound != null) {
                    h += '<div style="color:#6b7280;font-size:0.875rem">置信区间: ' +
                        Math.round(estimate.lower_bound).toLocaleString() + ' ~ ' +
                        Math.round(estimate.upper_bound).toLocaleString() + ' 小时</div>';
                }
            } else { h += '<div style="color:#6b7280">不可估计</div>'; }
            if (estimate.degradation != null) {
                h += '<div style="margin-top:0.5rem;color:#6b7280;font-size:0.875rem">退化程度: ' + (estimate.degradation * 100).toFixed(1) + '%</div>';
            }
            if (estimate.method) { h += '<div style="color:#6b7280;font-size:0.875rem">预测方法: ' + this._e(estimate.method) + '</div>'; }
            c.innerHTML = h;
        }

        renderQuality(results) {
            var c = this.container.querySelector('#data-quality');
            if (!c) return;
            if (!results || !results.length) { c.innerHTML = '<div class="empty-state"><p>暂无质量数据</p></div>'; return; }
            var h = '<div class="table-container"><table><thead><tr><th>测点ID</th><th>检测时间</th><th>等级</th><th>问题</th><th>原因</th></tr></thead><tbody>';
            for (var i = 0; i < results.length; i++) {
                var r = results[i];
                var gc = GL[r.grade] || '#6b7280';
                var gt = GT[r.grade] || r.grade;
                var issues = (r.issues || []).map(this._e.bind(this)).join(', ') || '-';
                var reasons = (r.reasons || []).map(this._e.bind(this)).join('；') || '-';
                h += '<tr><td>' + this._e(r.sensor_id) + '</td><td>' + this._e(formatDateTime(r.observed_at)) + '</td>' +
                    '<td><span class="status-badge" style="background-color:' + gc + '20;color:' + gc + '">' + gt + '</span></td>' +
                    '<td>' + issues + '</td><td>' + reasons + '</td></tr>';
            }
            h += '</tbody></table></div>';
            c.innerHTML = h;
        }

        renderSensors(sensors) {
            var sec = this._ensureSection('sensors-section', '测点管理', 'data-quality');
            if (!sec || !sensors) return;
            var c = sec.querySelector('#sensors-table');
            if (!c) { c = document.createElement('div'); c.id = 'sensors-table'; sec.appendChild(c); }
            if (!sensors.length) { c.innerHTML = '<div class="empty-state"><p>暂无测点数据</p></div>'; return; }
            var h = '<div class="table-container"><table><thead><tr><th>测点ID</th><th>量测</th><th>单位</th><th>量程</th><th>采样间隔</th><th>状态</th></tr></thead><tbody>';
            for (var i = 0; i < sensors.length; i++) {
                var s = sensors[i];
                var sl = { 'ACTIVE': '在线', 'INACTIVE': '离线', 'MAINTENANCE': '维护' }[s.status] || s.status;
                var sc = s.status === 'ACTIVE' ? 'status-active' : 'status-maintenance';
                h += '<tr><td>' + this._e(s.id) + '</td><td>' + this._e(s.metric) + '</td><td>' + this._e(s.unit) + '</td>' +
                    '<td>' + s.range_min + ' ~ ' + s.range_max + '</td><td>' + s.sampling_interval_seconds + ' 秒</td>' +
                    '<td><span class="status-badge ' + sc + '">' + sl + '</span></td></tr>';
            }
            h += '</tbody></table></div>';
            c.innerHTML = h;
        }

        showEmptyState() {
            var sc = this.container.querySelector('#detail-state');
            if (sc) sc.dataset.state = 'empty';
        }

        showErrorState(error) {
            var sc = this.container.querySelector('#detail-state');
            if (sc) sc.dataset.state = 'error';
            var ed = this.container.querySelector('.state-error');
            if (ed) { ed.innerHTML = '<p>加载失败: ' + this._e(error.message) + '</p><button class="btn" onclick="location.reload()">重试</button>'; }
        }

        showForbiddenState() {
            var sc = this.container.querySelector('#detail-state');
            if (sc) sc.dataset.state = 'forbidden';
        }

        _ensureSection(id, title, afterId) {
            var sec = this.container.querySelector('#' + id);
            if (sec) return sec;
            sec = document.createElement('section');
            sec.className = 'section';
            sec.id = id;
            sec.innerHTML = '<h2 class="section-title">' + this._e(title) + '</h2>';
            var ref = this.container.querySelector('#' + afterId);
            if (ref) {
                var ps = ref.closest('section');
                if (ps && ps.parentNode) { ps.parentNode.insertBefore(sec, ps.nextSibling); }
                else { var d = this.container.querySelector('.equipment-detail'); if (d) d.appendChild(sec); }
            } else {
                var d = this.container.querySelector('.equipment-detail');
                if (d) d.appendChild(sec);
            }
            return sec;
        }

        _e(str) { if (str == null) return ''; var d = document.createElement('div'); d.textContent = str; return d.innerHTML; }
    }

    window.EquipmentDetailPage = EquipmentDetailPage;
})();