/** Settings service (read-only) with local fallback for missing contracts. */
import { HttpClient } from '../network/HttpClient';
import { ApiPaths } from '../common/ApiPaths';
import { SettingsData } from '../common/types/System';
import { ApiError } from '../network/ApiError';
import { FallbackData, FallbackFlag } from '../common/FallbackData';
import { FallbackPolicy } from '../common/FallbackPolicy';

export class SettingsService {
  static async load(): Promise<SettingsData> {
    try {
      return await HttpClient.get<SettingsData>(ApiPaths.SETTINGS, []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('settings');
        return FallbackData.settings();
      }
      throw error;
    }
  }
}