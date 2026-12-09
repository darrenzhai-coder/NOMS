/** Dashboard contracts. */
import { EquipmentSummary } from './Equipment';

export interface HealthDistribution {
  HEALTHY: number;
  DEGRADED: number;
  AT_RISK: number;
  CRITICAL: number;
  FAILED: number;
}

export interface TrendPoint {
  date: string;
  avgHealth: number;
  anomalyCount: number;
}

export interface DashboardOverview {
  healthDistribution: HealthDistribution;
  trend: TrendPoint[];
  totalEquipment: number;
  runningEquipment: number;
  totalWarnings: number;
  avgHealth: number;
}

export interface AttentionData {
  devices: EquipmentSummary[];
}

export interface HealthBucket {
  level: string;
  count: number;
}

export class HealthDistributionUtil {
  static toBuckets(dist: HealthDistribution): HealthBucket[] {
    const buckets: HealthBucket[] = [];
    buckets.push({ level: 'HEALTHY', count: dist.HEALTHY });
    buckets.push({ level: 'DEGRADED', count: dist.DEGRADED });
    buckets.push({ level: 'AT_RISK', count: dist.AT_RISK });
    buckets.push({ level: 'CRITICAL', count: dist.CRITICAL });
    buckets.push({ level: 'FAILED', count: dist.FAILED });
    return buckets;
  }

  static total(dist: HealthDistribution): number {
    return dist.HEALTHY + dist.DEGRADED + dist.AT_RISK + dist.CRITICAL + dist.FAILED;
  }
}

export class HealthLevelUtil {
  static label(level: string): string {
    if (level === 'HEALTHY') {
      return '健康';
    }
    if (level === 'DEGRADED') {
      return '退化';
    }
    if (level === 'AT_RISK') {
      return '风险';
    }
    if (level === 'CRITICAL') {
      return '严重';
    }
    if (level === 'FAILED') {
      return '失效';
    }
    return '未登记状态';
  }

  /** Score -> level using the backend thresholds (80/60/40/20). */
  static fromScore(score: number): string {
    if (score >= 80) {
      return 'HEALTHY';
    }
    if (score >= 60) {
      return 'DEGRADED';
    }
    if (score >= 40) {
      return 'AT_RISK';
    }
    if (score >= 20) {
      return 'CRITICAL';
    }
    return 'FAILED';
  }

  static color(level: string): string {
    if (level === 'HEALTHY') {
      return '#059669';
    }
    if (level === 'DEGRADED') {
      return '#D97706';
    }
    if (level === 'AT_RISK') {
      return '#DC2626';
    }
    if (level === 'CRITICAL') {
      return '#B91C1C';
    }
    if (level === 'FAILED') {
      return '#991B1B';
    }
    return '#6B7280';
  }
}