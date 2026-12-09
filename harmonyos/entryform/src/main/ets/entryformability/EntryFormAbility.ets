/**
 * Desktop card provider (Form Kit V1, API 22).
 * Reads the cached dashboard/equipment snapshots written by the main app so a
 * card never performs an independent network call (SEC-HM-07).
 */
import { FormExtensionAbility, formBindingData, formProvider, formInfo } from '@kit.FormKit';
import { Want } from '@kit.AbilityKit';
import { preferences } from '@kit.ArkData';
import { hilog } from '@kit.PerformanceAnalysisKit';

const DOMAIN: number = 0x1005;
const CACHE_STORE: string = 'nom_cache';

interface CacheEnvelope {
  savedAt: number;
  payload: string;
}

interface HealthDistribution {
  HEALTHY: number;
  DEGRADED: number;
  AT_RISK: number;
  CRITICAL: number;
  FAILED: number;
}

interface EquipmentLite {
  name: string;
  healthScore: number;
  healthLabel: string;
}

export default class EntryFormAbility extends FormExtensionAbility {
  onAddForm(want: Want): formBindingData.FormBindingData {
    const cardName: string = want.parameters !== undefined
      ? String(want.parameters['ohos.extra.param.key.form_name'] || 'attentionCard')
      : 'attentionCard';
    const placeholder: Record<string, Object> = this.placeholder(cardName);
    this.refresh(cardName, want);
    return formBindingData.createFormBindingData(placeholder);
  }

  onUpdateForm(formId: string, wantParams?: Record<string, Object>): void {
    this.refreshById(formId, wantParams);
  }

  private placeholder(cardName: string): Record<string, Object> {
    const data: Record<string, Object> = {};
    if (cardName === 'warningStatsCard') {
      data['title'] = '预警统计';
      data['lines'] = '加载中…';
    } else if (cardName === 'healthDistributionCard') {
      data['title'] = '健康分布';
      data['lines'] = '加载中…';
    } else {
      data['title'] = '今日关注设备';
      data['lines'] = '加载中…';
    }
    return data;
  }

  private async readCache(key: string): Promise<string> {
    try {
      const store = await preferences.getPreferences(this.context, CACHE_STORE);
      const raw: string = await store.get(key, '') as string;
      if (raw.length === 0) {
        return '';
      }
      const envelope: CacheEnvelope = JSON.parse(raw) as CacheEnvelope;
      return envelope.payload;
    } catch (err) {
      return '';
    }
  }

  private async buildCardData(cardName: string): Promise<Record<string, Object>> {
    const data: Record<string, Object> = {};
    if (cardName === 'warningStatsCard') {
      const payload: string = await this.readCache('dashboard');
      let lines: string = '暂无数据';
      if (payload.length > 0) {
        const snapshot = JSON.parse(payload) as Record<string, Object>;
        const stats = snapshot['warningStats'] as Record<string, Object>;
        if (stats !== undefined && stats !== null) {
          lines = `严重 ${stats['critical']}\n重要 ${stats['major']}\n一般 ${stats['minor']}\n提示 ${stats['info']}`;
        }
      }
      data['title'] = '预警统计';
      data['lines'] = lines;
      return data;
    }

    if (cardName === 'healthDistributionCard') {
      const payload: string = await this.readCache('dashboard');
      let lines: string = '暂无数据';
      if (payload.length > 0) {
        const snapshot = JSON.parse(payload) as Record<string, Object>;
        const dist = snapshot['healthDistribution'] as Record<string, Object>;
        if (dist !== undefined && dist !== null) {
          lines = `健康 ${dist['HEALTHY']} · 退化 ${dist['DEGRADED']}\n` +
            `风险 ${dist['AT_RISK']} · 严重 ${dist['CRITICAL']}\n失效 ${dist['FAILED']}`;
        }
      }
      data['title'] = '健康分布';
      data['lines'] = lines;
      return data;
    }

    const payload: string = await this.readCache('equipment');
    let lines: string = '暂无数据';
    if (payload.length > 0) {
      const items: EquipmentLite[] = JSON.parse(payload) as EquipmentLite[];
      const sorted: EquipmentLite[] = items.slice();
      sorted.sort((a: EquipmentLite, b: EquipmentLite) => a.healthScore - b.healthScore);
      const picked: EquipmentLite[] = sorted.slice(0, 3);
      const parts: string[] = [];
      for (const item of picked) {
        parts.push(`${item.name}  ${item.healthScore}分`);
      }
      lines = parts.length > 0 ? parts.join('\n') : '暂无数据';
    }
    data['title'] = '今日关注设备';
    data['lines'] = lines;
    return data;
  }

  private async refresh(cardName: string, want: Want): Promise<void> {
    const formId: string = want.parameters !== undefined
      ? String(want.parameters[formInfo.FormParam.IDENTITY_KEY] || '')
      : '';
    if (formId.length === 0) {
      return;
    }
    const data: Record<string, Object> = await this.buildCardData(cardName);
    try {
      await formProvider.updateForm(formId, formBindingData.createFormBindingData(data));
    } catch (err) {
      hilog.warn(DOMAIN, 'NOM', 'updateForm failed: %{public}s', JSON.stringify(err));
    }
  }

  private async refreshById(formId: string, wantParams?: Record<string, Object>): Promise<void> {
    const cardName: string = wantParams !== undefined
      ? String(wantParams['ohos.extra.param.key.form_name'] || 'attentionCard')
      : 'attentionCard';
    const data: Record<string, Object> = await this.buildCardData(cardName);
    try {
      await formProvider.updateForm(formId, formBindingData.createFormBindingData(data));
    } catch (err) {
      hilog.warn(DOMAIN, 'NOM', 'updateForm failed: %{public}s', JSON.stringify(err));
    }
  }
}