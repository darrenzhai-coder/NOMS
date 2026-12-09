/** Warning contracts: list payload uses camelCase, detail uses snake_case. */

export interface WarningItem {
  id: string;
  equipmentId: string;
  equipmentName: string;
  sensorId: string;
  type: string;
  level: string;
  severity: string;
  title: string;
  message: string;
  status: string;
  raisedAt: string;
}

export interface WarningBrief {
  id: string;
  equipmentId: string;
  equipmentName: string;
  level: string;
  title: string;
  description: string;
  raisedAt: string;
  status: string;
  ruleVersion: string;
  dataSource: string;
}

export interface WarningDetail {
  id: string;
  equipment_id: string;
  sensor_id: string;
  type: string;
  severity: string;
  message: string;
  status: string;
  created_at: string;
  acknowledged_at: string;
  acknowledged_by: string;
  feedback: string;
  feedback_at: string;
  feedback_by: string;
}

export interface WarningPage {
  items: WarningItem[];
  total: number;
}

export interface WarningStats {
  critical: number;
  major: number;
  minor: number;
  info: number;
}

export interface WarningActionQuery {
  id: string;
  operator: string;
  feedback?: string;
}

export class WarningStatusLabel {
  static label(status: string): string {
    if (status === 'active') {
      return '待处理';
    }
    if (status === 'acknowledged') {
      return '已确认';
    }
    if (status === 'silenced') {
      return '已静默';
    }
    if (status === 'resolved') {
      return '已解决';
    }
    return '未登记状态';
  }
}

export class WarningLevelLabel {
  static label(level: string): string {
    if (level === 'critical') {
      return '严重';
    }
    if (level === 'major') {
      return '重要';
    }
    if (level === 'minor') {
      return '一般';
    }
    if (level === 'info') {
      return '提示';
    }
    return '未登记等级';
  }
}