/** Knowledge base and assistant contracts. */

export interface KbEntry {
  id: string;
  title: string;
  category: string;
  snippet: string;
  updatedAt: string;
  content?: string;
}

export interface KbSearchRequest {
  keyword: string;
  category?: string;
  page?: number;
  page_size?: number;
}

export interface KbSearchResult {
  items: KbEntry[];
  total: number;
}

export interface ChatRequest {
  question: string;
}

export interface ChatAnswer {
  question: string;
  answer: string;
  references: string[];
  status: string;
}

export class ChatStatusLabel {
  static label(status: string): string {
    if (status === 'answered') {
      return '已作答';
    }
    if (status === 'no_evidence') {
      return '未检索到依据';
    }
    if (status === 'template') {
      return '模板回答（未启用 LLM）';
    }
    return '待确认';
  }
}