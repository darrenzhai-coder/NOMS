/** System self-check composed from §6.3 endpoints (F-SYS-04/06). */
import { HttpClient } from '../network/HttpClient';
import { ApiPaths } from '../common/ApiPaths';
import {
  HealthCheckFlag,
  HealthChecks,
  HealthRaw,
  PlatformInfo,
  SelfCheckData,
  SelfCheckItem
} from '../common/types/System';
import { ApiError } from '../network/ApiError';
import { FallbackData, FallbackFlag } from '../common/FallbackData';
import { FallbackPolicy } from '../common/FallbackPolicy';

export class SelfCheckService {
  private static pushCheck(items: SelfCheckItem[], name: string, flag: HealthCheckFlag | undefined): void {
    if (flag === undefined) {
      return;
    }
    items.push({
      name: name,
      status: flag.ok ? 'ok' : 'fail',
      message: flag.detail !== undefined ? flag.detail : (flag.ok ? '通过' : '未通过')
    });
  }

  static async load(): Promise<SelfCheckData> {
    try {
      const health: HealthRaw = await HttpClient.get<HealthRaw>(ApiPaths.HEALTH, []);
      const platform: PlatformInfo = await HttpClient.get<PlatformInfo>(ApiPaths.SYSTEM_PLATFORM, []);
      const checks: HealthChecks = health.checks;
      const items: SelfCheckItem[] = [];
      SelfCheckService.pushCheck(items, '数据库连接', checks.db);
      SelfCheckService.pushCheck(items, '模型加载', checks.models);
      SelfCheckService.pushCheck(items, '静态资源', checks.assets);
      SelfCheckService.pushCheck(items, '磁盘空间', checks.disk_space);
      SelfCheckService.pushCheck(items, '文件系统', checks.fs_type);
      SelfCheckService.pushCheck(items, '版本信息', checks.version);
      return {
        status: health.status,
        checks: items,
        platform: platform,
        catalog: { equipmentCount: 0, warningCount: 0, dataPoints: 0, dataSource: 'live' }
      };
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('self-check');
        return FallbackData.selfCheck();
      }
      throw error;
    }
  }
}