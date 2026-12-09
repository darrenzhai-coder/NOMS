/** Equipment queries (F-EQ-02 / F-HEAL-01) on the §6.3 contract. */
import { HttpClient } from '../network/HttpClient';
import { ApiPaths } from '../common/ApiPaths';
import {
  EquipmentDetail,
  EquipmentPage,
  EquipmentQuery,
  EquipmentSummary,
  HealthScore,
  QualityRecord,
  TelemetryPoint
} from '../common/types/Equipment';
import { HealthLevel } from '../common/types/Common';
import { HealthLevelUtil } from '../common/types/Dashboard';
import { ApiError } from '../network/ApiError';
import { FallbackData, FallbackFlag } from '../common/FallbackData';
import { FallbackPolicy } from '../common/FallbackPolicy';

export class EquipmentService {
  static async listAll(): Promise<EquipmentSummary[]> {
    try {
      const page: EquipmentPage = await HttpClient.get<EquipmentPage>(ApiPaths.EQUIPMENT, []);
      return page.items;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('equipment');
        return FallbackData.equipment();
      }
      throw error;
    }
  }

  static async detail(equipmentId: string): Promise<EquipmentDetail> {
    try {
      return await HttpClient.get<EquipmentDetail>(ApiPaths.withId('/api/equipment/{id}', equipmentId), []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        const fallback: EquipmentDetail | null = FallbackData.equipmentDetail(equipmentId);
        if (fallback !== null) {
          FallbackFlag.mark('equipment-detail');
          return fallback;
        }
      }
      throw error;
    }
  }

  static filter(items: EquipmentSummary[], query: EquipmentQuery): EquipmentSummary[] {
    const keyword: string = query.keyword.trim().toLowerCase();
    const result: EquipmentSummary[] = [];
    for (const item of items) {
      if (keyword.length > 0) {
        const haystack: string = `${item.name} ${item.code}`.toLowerCase();
        if (haystack.indexOf(keyword) < 0) {
          continue;
        }
      }
      if (query.status.length > 0 && item.status !== query.status) {
        continue;
      }
      if (query.category.length > 0 && item.category !== query.category) {
        continue;
      }
      result.push(item);
    }
    return result;
  }

  static page(items: EquipmentSummary[], page: number, pageSize: number): EquipmentSummary[] {
    const start: number = (page - 1) * pageSize;
    return items.slice(start, start + pageSize);
  }

  static healthRanking(items: EquipmentSummary[]): EquipmentSummary[] {
    const sorted: EquipmentSummary[] = items.slice();
    sorted.sort((a: EquipmentSummary, b: EquipmentSummary) => a.healthScore - b.healthScore);
    return sorted;
  }

  /** §6.3 endpoint; when missing, derive from equipment 360 and mark fallback. */
  static async health(equipmentId: string): Promise<HealthScore> {
    try {
      return await HttpClient.get<HealthScore>(ApiPaths.withId(ApiPaths.EQUIPMENT_HEALTH, equipmentId), []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('equipment-health');
        return FallbackData.health(equipmentId);
      }
      throw error;
    }
  }

  static async telemetry(
    equipmentId: string,
    fromIso: string,
    toIso: string,
    metrics: string[]
  ): Promise<TelemetryPoint[]> {
    const query: string[] = [
      `from=${encodeURIComponent(fromIso)}`,
      `to=${encodeURIComponent(toIso)}`
    ];
    if (metrics.length > 0) {
      query.push(`metrics=${encodeURIComponent(metrics.join(','))}`);
    }
    try {
      return await HttpClient.get<TelemetryPoint[]>(
        ApiPaths.withId(ApiPaths.EQUIPMENT_TELEMETRY, equipmentId),
        query
      );
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('telemetry');
        return FallbackData.telemetry();
      }
      throw error;
    }
  }

  static async quality(
    equipmentId: string,
    fromIso: string,
    toIso: string
  ): Promise<QualityRecord[]> {
    const query: string[] = [
      `from=${encodeURIComponent(fromIso)}`,
      `to=${encodeURIComponent(toIso)}`
    ];
    try {
      return await HttpClient.get<QualityRecord[]>(
        ApiPaths.withId(ApiPaths.EQUIPMENT_QUALITY, equipmentId),
        query
      );
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('quality');
        return FallbackData.quality();
      }
      throw error;
    }
  }

  static categories(items: EquipmentSummary[]): string[] {
    const categories: string[] = [];
    for (const item of items) {
      if (item.category.length > 0 && categories.indexOf(item.category) < 0) {
        categories.push(item.category);
      }
    }
    return categories;
  }

  static levelOf(item: EquipmentSummary): string {
    if (item.healthLabel.length > 0) {
      return item.healthLabel;
    }
    return HealthLevelUtil.fromScore(item.healthScore);
  }
}