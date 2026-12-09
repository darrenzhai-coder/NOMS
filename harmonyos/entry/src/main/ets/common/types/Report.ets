/** Report contracts. */

export interface ReportItem {
  id: string;
  title: string;
  type: string;
  equipmentId: string;
  period: string;
  createdAt: string;
  author: string;
  status: string;
  dataSource: string;
}

export interface ReportDetail extends ReportItem {
  contentHtml: string;
}

export interface ReportPage {
  items: ReportItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface ReportQuery {
  start: string;
  end: string;
  equipmentId: string;
  reportType: string;
}

export class ReportStatusLabel {
  static label(status: string): string {
    if (status === 'ready') {
      return '可查看';
    }
    if (status === 'generating') {
      return '生成中';
    }
    if (status === 'failed') {
      return '生成失败';
    }
    return '未登记状态';
  }
}