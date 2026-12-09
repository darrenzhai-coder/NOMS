/**
 * Local notification fallback (H3-09 / SEC-HM-05).
 * Push channel is gated by Q-HM-01 (new F + ADR + red-line sign-off), so this
 * release polls in-app and raises local notifications carrying only level and
 * count — never equipment names or fault details.
 */
import { notificationManager } from '@kit.NotificationKit';
import { common } from '@kit.AbilityKit';
import { hilog } from '@kit.PerformanceAnalysisKit';

const DOMAIN: number = 0x1003;
const WARNING_NOTIFICATION_ID: number = 1001;

export class LocalNotify {
  private static enabled: boolean = false;

  static async requestPermission(context: common.UIAbilityContext): Promise<boolean> {
    try {
      const granted: boolean = await notificationManager.isNotificationEnabled();
      if (!granted) {
        await notificationManager.requestEnableNotification(context);
      }
      LocalNotify.enabled = true;
      return true;
    } catch (err) {
      hilog.warn(DOMAIN, 'NOM', 'notification permission denied: %{public}s', JSON.stringify(err));
      LocalNotify.enabled = false;
      return false;
    }
  }

  static isEnabled(): boolean {
    return LocalNotify.enabled;
  }

  /** Publish a desensitised warning summary (level + count only). */
  static async publishWarningSummary(critical: number, active: number): Promise<void> {
    if (!LocalNotify.enabled) {
      return;
    }
    try {
      const request: notificationManager.NotificationRequest = {
        id: WARNING_NOTIFICATION_ID,
        content: {
          notificationContentType: notificationManager.ContentType.NOTIFICATION_CONTENT_BASIC_TEXT,
          normal: {
            title: 'NOM 预警提醒',
            text: `严重 ${critical} 条 · 未处理 ${active} 条`,
            additionalText: '打开应用查看详情'
          }
        }
      };
      await notificationManager.publish(request);
    } catch (err) {
      hilog.warn(DOMAIN, 'NOM', 'publish notification failed: %{public}s', JSON.stringify(err));
    }
  }

  static async cancel(): Promise<void> {
    try {
      await notificationManager.cancel(WARNING_NOTIFICATION_ID);
    } catch (err) {
      // Notification may not exist; cancellation is best-effort.
    }
  }
}