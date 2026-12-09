/** Diagnosis contracts and three-state mapping. */
import { ConclusionStatus } from './Common';

export interface DiagnosisContribution {
  metric: string;
  weight: number;
  value: string;
}

export interface DiagnosisDetail {
  id: string;
  equipmentId: string;
  equipmentName: string;
  verdict: string;
  confidence: string;
  evidence: string[];
  recommendation: string;
  ruleVersion: string;
  modelVersion: string;
  dataSource: string;
  createdAt: string;
  status?: string;
  contributions?: DiagnosisContribution[];
  similarCases?: string[];
}

export interface DiagnosisListItem {
  id: string;
  equipmentId: string;
  equipmentName: string;
  verdict: string;
  status: string;
  createdAt: string;
  ruleVersion: string;
}

export interface DiagnosisPage {
  items: DiagnosisListItem[];
  total: number;
}

export interface DiagnosisRunRequest {
  equipment_id: string;
}

export interface DiagnosisRunResult {
  task_id: string;
  status: string;
}

export class VerdictMapper {
  /** Backend verdict -> traceable three-state status. */
  static toStatus(verdict: string): string {
    if (verdict === 'normal' || verdict === 'fault') {
      return ConclusionStatus.CONFIRMED;
    }
    if (verdict === 'degraded') {
      return ConclusionStatus.UNCERTAIN;
    }
    return ConclusionStatus.INSUFFICIENT;
  }

  /** CSS/visual variant, decoupled from the traceable status. */
  static toVariant(verdict: string): string {
    if (verdict === 'fault') {
      return 'fault';
    }
    if (verdict === 'normal') {
      return 'confirmed';
    }
    if (verdict === 'degraded') {
      return 'uncertain';
    }
    return 'insufficient';
  }

  static label(verdict: string): string {
    if (verdict === 'normal') {
      return '明确判定：正常';
    }
    if (verdict === 'fault') {
      return '明确判定：故障';
    }
    if (verdict === 'degraded') {
      return '不确定：存在退化迹象';
    }
    return '数据不足';
  }

  static confidenceLabel(confidence: string): string {
    if (confidence === 'high') {
      return '高 (0.9)';
    }
    if (confidence === 'medium') {
      return '中 (0.6)';
    }
    if (confidence === 'low') {
      return '低 (0.3)';
    }
    return '未给出';
  }
}