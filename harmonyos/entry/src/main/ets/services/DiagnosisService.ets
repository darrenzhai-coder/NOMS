/** Diagnosis queries (F-DIAG-01/02) on the §6.3 contract. */
import { HttpClient } from '../network/HttpClient';
import { ApiPaths } from '../common/ApiPaths';
import {
  DiagnosisDetail,
  DiagnosisListItem,
  DiagnosisPage,
  DiagnosisRunRequest,
  DiagnosisRunResult
} from '../common/types/Diagnosis';
import { ApiError } from '../network/ApiError';
import { FallbackData, FallbackFlag } from '../common/FallbackData';
import { FallbackPolicy } from '../common/FallbackPolicy';

export class DiagnosisService {
  static async detail(diagnosisId: string): Promise<DiagnosisDetail> {
    try {
      return await HttpClient.get<DiagnosisDetail>(ApiPaths.withId('/api/diagnosis/{id}', diagnosisId), []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('diagnosis-detail');
        return FallbackData.diagnosis(diagnosisId);
      }
      throw error;
    }
  }

  static async list(): Promise<DiagnosisListItem[]> {
    try {
      const page: DiagnosisPage = await HttpClient.get<DiagnosisPage>(ApiPaths.DIAGNOSIS, []);
      return page.items;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('diagnosis-list');
        return FallbackData.diagnoses();
      }
      throw error;
    }
  }

  /** Write action: never faked. A missing endpoint surfaces an explicit error. */
  static async run(equipmentId: string): Promise<DiagnosisRunResult> {
    const request: DiagnosisRunRequest = { equipment_id: equipmentId };
    return HttpClient.post<DiagnosisRunResult>(ApiPaths.DIAGNOSIS_RUN, JSON.stringify(request), []);
  }
}