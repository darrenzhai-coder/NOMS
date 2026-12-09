/** Main shell: bottom tabs, session timeout guard and warning polling fallback. */
import { router } from '@kit.ArkUI';
import { common } from '@kit.AbilityKit';
import { AuthStore } from '../state/AuthStore';
import { AppColor, AppSize } from '../common/Theme';
import { DashboardView } from '../views/DashboardView';
import { EquipmentListView } from '../views/EquipmentListView';
import { WarningListView } from '../views/WarningListView';
import { ProfileView } from '../views/ProfileView';
import { WarningService } from '../services/WarningService';
import { LocalNotify } from '../services/NotificationService';
import { NetworkMonitor } from '../services/NetworkMonitor';
import { WarningItem } from '../common/types/Warning';
import { FallbackBanner } from '../components/FallbackBanner';

const POLL_INTERVAL_MS: number = 60000;

@Entry
@Component
struct MainPage {
  @State currentIndex: number = 0;
  @State forcePasswordChange: boolean = false;
  @State banner: string = '';
  private pollTimer: number = -1;
  private lastActiveCount: number = -1;
  private lastCriticalCount: number = -1;
  private tabsController: TabsController = new TabsController();

  aboutToAppear(): void {
    AuthStore.touch();
    if (AuthStore.mustChangePassword()) {
      this.forcePasswordChange = true;
      router.pushUrl({ url: 'pages/ChangePasswordPage', params: { forced: true } });
    }
    const context = getContext(this) as common.UIAbilityContext;
    LocalNotify.requestPermission(context);
    NetworkMonitor.setListener((online: boolean) => {
      this.banner = online ? '' : '网络已断开，正在展示离线缓存数据';
    });
    this.pollTimer = setInterval(() => {
      this.pollWarnings();
    }, POLL_INTERVAL_MS);
    this.pollWarnings();
  }

  aboutToDisappear(): void {
    if (this.pollTimer >= 0) {
      clearInterval(this.pollTimer);
      this.pollTimer = -1;
    }
  }

  onPageShow(): void {
    if (AuthStore.checkForegroundTimeout() || AuthStore.checkBackgroundTimeout()) {
      AuthStore.logoutLocal();
      router.replaceUrl({ url: 'pages/LoginPage' });
      return;
    }
    AuthStore.touch();
  }

  async pollWarnings(): Promise<void> {
    if (!NetworkMonitor.isOnline()) {
      return;
    }
    try {
      const items: WarningItem[] = await WarningService.list('', '');
      let active: number = 0;
      let critical: number = 0;
      for (const item of items) {
        if (item.status === 'active') {
          active += 1;
          if (item.level === 'critical') {
            critical += 1;
          }
        }
      }
      if (active !== this.lastActiveCount || critical !== this.lastCriticalCount) {
        this.lastActiveCount = active;
        this.lastCriticalCount = critical;
        if (critical > 0) {
          await LocalNotify.publishWarningSummary(critical, active);
        }
      }
    } catch (err) {
      // Polling is a fallback; failures must not interrupt the UI.
    }
  }

  @Builder
  tabItem(label: string, index: number) {
    Column({ space: 2 }) {
      Text(index === 0 ? '●' : index === 1 ? '▲' : index === 2 ? '■' : '◆')
        .fontSize(16)
        .fontColor(this.currentIndex === index ? AppColor.PRIMARY : AppColor.TEXT_TERTIARY)
        .height(20)
        .textAlign(TextAlign.Center);
      Text(label)
        .fontSize(AppSize.FONT_TINY)
        .fontColor(this.currentIndex === index ? AppColor.PRIMARY : AppColor.TEXT_TERTIARY)
        .height(14)
        .textAlign(TextAlign.Center);
    }
    .layoutWeight(1)
    .height('100%')
    .justifyContent(FlexAlign.Center)
    .onClick(() => {
      this.currentIndex = index;
      this.tabsController.changeIndex(index);
      AuthStore.touch();
    });
  }

  build() {
    Column() {
      FallbackBanner();
      if (this.banner.length > 0) {
        Text(this.banner)
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.WARNING)
          .width('100%')
          .padding(6)
          .backgroundColor(AppColor.WARNING_BG)
          .textAlign(TextAlign.Center);
      }
      Stack({ alignContent: Alignment.Bottom }) {
        Tabs({ barPosition: BarPosition.End, index: this.currentIndex, controller: this.tabsController }) {
          TabContent() {
            DashboardView()
          }

          TabContent() {
            EquipmentListView()
          }

          TabContent() {
            WarningListView()
          }

          TabContent() {
            ProfileView()
          }
        }
        .barHeight(0)
        .scrollable(false)
        .onChange((index: number) => {
          this.currentIndex = index;
          AuthStore.touch();
        })
        .width('100%')
        .height('100%')
        .padding({ bottom: AppSize.TAB_BAR_HEIGHT });

        Row() {
          this.tabItem('首页', 0);
          this.tabItem('设备', 1);
          this.tabItem('预警', 2);
          this.tabItem('我的', 3);
        }
        .width('100%')
        .height(AppSize.TAB_BAR_HEIGHT)
        .borderRadius(28)
        .backgroundColor('#33FFFFFF')
        .backgroundBlurStyle(BlurStyle.COMPONENT_REGULAR)
        .shadow({ radius: AppSize.FLOAT_SHADOW_RADIUS, color: AppSize.FLOAT_SHADOW_COLOR, offsetY: AppSize.FLOAT_SHADOW_OFFSET_Y });
      }
      .padding({ left: 12, right: 12, bottom: 12 })
      .layoutWeight(1)
      .width('100%');
    }
    .width('100%')
    .height('100%')
    .backgroundColor(AppColor.BACKGROUND);
  }
}