/** Fallback eligibility: only contract gaps / transport failures fall back.
 *  401 (session) and 403 (permission) must never be masked by sample data. */
import { ApiError } from '../network/ApiError';

export class FallbackPolicy {
  static can(error: ApiError): boolean {
    return error.code === 0 || error.code === 404 || error.code === 501 || error.code === 503;
  }
}