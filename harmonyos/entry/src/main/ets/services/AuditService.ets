/**
 * Audit log query (H3-06, GB/T 46129 7.1.3 / 7.5.6, SEC-HM-10).
 * GET /api/audit is read-only and admin-only on the backend. There is no
 * local fallback on purpose: audit evidence must never be fabricated.
 */
import { HttpClient } from '../network/HttpClient';
import { ApiPaths } from '../common/ApiPaths';
import { AuditPage, AuditQuery } from '../common/types/System';

export class AuditService {
  static async query(query: AuditQuery): Promise<AuditPage> {
    const parts: string[] = [];
    parts.push(`page=${query.page}`);
    parts.push(`pageSize=${query.pageSize}`);
    if (query.actor.length > 0) {
      parts.push(`actor=${encodeURIComponent(query.actor)}`);
    }
    if (query.action.length > 0) {
      parts.push(`action=${encodeURIComponent(query.action)}`);
    }
    if (query.result.length > 0) {
      parts.push(`result=${encodeURIComponent(query.result)}`);
    }
    if (query.start.length > 0) {
      parts.push(`start=${encodeURIComponent(query.start)}`);
    }
    if (query.end.length > 0) {
      parts.push(`end=${encodeURIComponent(query.end)}`);
    }
    return HttpClient.get<AuditPage>(ApiPaths.AUDIT, parts);
  }
}