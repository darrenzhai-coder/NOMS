/** Knowledge base and assistant queries with local fallback (F-KB-01/02). */
import { HttpClient } from '../network/HttpClient';
import { ApiPaths } from '../common/ApiPaths';
import {
  ChatAnswer,
  ChatRequest,
  KbEntry,
  KbSearchRequest,
  KbSearchResult
} from '../common/types/Kb';
import { ApiError } from '../network/ApiError';
import { FallbackData, FallbackFlag } from '../common/FallbackData';
import { FallbackPolicy } from '../common/FallbackPolicy';

export class KbService {
  static async search(keyword: string, category: string): Promise<KbEntry[]> {
    const body: KbSearchRequest = { keyword: keyword };
    if (category.length > 0) {
      body.category = category;
    }
    try {
      const result: KbSearchResult = await HttpClient.post<KbSearchResult>(
        ApiPaths.KB_SEARCH,
        JSON.stringify(body),
        []
      );
      return result.items;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('kb-search');
        const all: KbEntry[] = FallbackData.kbEntries();
        const needle: string = keyword.trim();
        if (needle.length === 0) {
          return all;
        }
        const matched: KbEntry[] = [];
        for (const entry of all) {
          if (`${entry.title}${entry.snippet}`.indexOf(needle) >= 0) {
            matched.push(entry);
          }
        }
        return matched;
      }
      throw error;
    }
  }

  static async entries(category: string): Promise<KbEntry[]> {
    const query: string[] = [];
    if (category.length > 0) {
      query.push(`category=${encodeURIComponent(category)}`);
    }
    try {
      return await HttpClient.get<KbEntry[]>(ApiPaths.KB_ENTRIES, query);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('kb-entries');
        return FallbackData.kbEntries();
      }
      throw error;
    }
  }

  static async chat(question: string): Promise<ChatAnswer> {
    const body: ChatRequest = { question: question };
    try {
      return await HttpClient.post<ChatAnswer>(ApiPaths.CHAT, JSON.stringify(body), []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('chat');
        return {
          question: question,
          answer: '本地示例回答：请先核对测点质量位，再按《主泵振动异常处置规程》执行。该内容为本地兜底数据，未接入后端问答。',
          references: ['kb-001 主泵振动异常处置规程（本地示例）'],
          status: 'template'
        };
      }
      throw error;
    }
  }
}