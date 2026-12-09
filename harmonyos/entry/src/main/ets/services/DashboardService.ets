/** Dashboard queries (F-DASH-01/03) with local fallback for contract gaps. */
import { HttpClient } from '../network/HttpClient';
import { ApiPaths } from '../common/ApiPaths';
import {
  AttentionData,
  DashboardOverview,
  HealthDistribution,
  TrendPoint
} from '../common/types/Dashboard';
import { EquipmentSummary } from '../common/types/Equipment';
import { WarningStats } from '../common/types/Warning';
import { ApiError } from '../network/ApiError';
import { FallbackData, FallbackFlag } from '../common/FallbackData';
import { FallbackPolicy } from '../common/FallbackPolicy';

export class DashboardService {
  static async overview(): Promise<DashboardOverview> {
    try {
      return await HttpClient.get<DashboardOverview>(ApiPaths.DASHBOARD_OVERVIEW, []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('dashboard');
        return FallbackData.overview();
      }
      throw error;
    }
  }

  static async attention(): Promise<EquipmentSummary[]> {
    try {
      const data: AttentionData = await HttpClient.get<AttentionData>(ApiPaths.DASHBOARD_ATTENTION, []);
      return data.devices;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('dashboard-attention');
        return FallbackData.attention();
      }
      throw error;
    }
  }

  static async healthDistribution(): Promise<HealthDistribution> {
    try {
      return await HttpClient.get<HealthDistribution>(ApiPaths.HEALTH_DISTRIBUTION, []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('health-distribution');
        return FallbackData.overview().healthDistribution;
      }
      throw error;
    }
  }

  static async healthTrend(): Promise<TrendPoint[]> {
    try {
      return await HttpClient.get<TrendPoint[]>(ApiPaths.HEALTH_TREND, []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('health-trend');
        return FallbackData.overview().trend;
      }
      throw error;
    }
  }

  static async warningStats(): Promise<WarningStats> {
    try {
      return await HttpClient.get<WarningStats>(ApiPaths.WARNING_STATS, []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('warning-stats');
        return FallbackData.warningStats();
      }
      throw error;
    }
  }
}