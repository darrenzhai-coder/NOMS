/** Quick-look entry (atomic-service style): warnings, equipment, health summary. */
import { router } from '@kit.ArkUI';
import { WarningService } from '../services/WarningService';
import { EquipmentService } from '../services/EquipmentService';
import { DashboardService } from '../services/DashboardService';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { WarningItem, WarningLevelLabel } from '../common/types/Warning';
import { EquipmentSummary } from '../common/types/Equipment';
import { DashboardOverview, HealthLevelUtil } from '../common/types/Dashboard';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';
import { RouteGuard } from '../security/RouteGuard';

@Entry
@Component
struct AtomicEntryPage {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State warnings: WarningItem[] = [];
  @State devices: EquipmentSummary[] = [];
  @State overview: DashboardOverview | null = null;

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
    this.load();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    try {
      const warnings: WarningItem[] = await WarningService.list('', '');
      const devices: EquipmentSummary[] = await EquipmentService.listAll();
      const overview: DashboardOverview = await DashboardService.overview();
      this.warnings = warnings.slice(0, 3);
      this.devices = EquipmentService.healthRanking(devices).slice(0, 3);
      this.overview = overview;
      this.state = ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.errorText = error.hint();
      this.state = ViewState.ERROR;
    }
  }

  build() {
    Column() {
      PageHeader({
        title: '速查入口',
        subtitle: '原子化服务形态：免安装轻量视图',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      if (this.state === ViewState.READY) {
        Scroll() {
          Column({ space: AppSize.GAP_MD }) {
            Column({ space: AppSize.GAP_SM }) {
              Text('预警速查').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              if (this.warnings.length === 0) {
                Text('暂无预警').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
              }
              ForEach(this.warnings, (item: WarningItem) => {
                Row({ space: AppSize.GAP_SM }) {
                  Text(WarningLevelLabel.label(item.level))
                    .fontSize(AppSize.FONT_TINY)
                    .fontColor(item.level === 'critical' ? AppColor.DANGER : AppColor.WARNING);
                  Text(item.title).fontSize(AppSize.FONT_SMALL).layoutWeight(1);
                  Text(item.status).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
                }
                .width('100%');
              }, (item: WarningItem) => item.id);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            Column({ space: AppSize.GAP_SM }) {
              Text('设备状态速查').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              ForEach(this.devices, (device: EquipmentSummary) => {
                Row({ space: AppSize.GAP_SM }) {
                  Text(device.name).fontSize(AppSize.FONT_SMALL).layoutWeight(1);
                  Text(`${device.healthScore}`)
                    .fontSize(AppSize.FONT_BODY)
                    .fontWeight(FontWeight.Bold)
                    .fontColor(HealthLevelUtil.color(HealthLevelUtil.fromScore(device.healthScore)));
                }
                .width('100%')
                .onClick(() => {
                  router.pushUrl({ url: 'pages/EquipmentDetailPage', params: { id: device.id } });
                });
              }, (device: EquipmentSummary) => device.id);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            if (this.overview !== null) {
              Column({ space: 4 }) {
                Text('健康态势概览').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
                Text(`设备 ${this.overview.totalEquipment} 台 · 平均健康 ${this.overview.avgHealth.toFixed(1)}`)
                  .fontSize(AppSize.FONT_SMALL)
                  .fontColor(AppColor.TEXT_SECONDARY);
                Text(`未处理预警 ${this.overview.totalWarnings} 条`)
                  .fontSize(AppSize.FONT_SMALL)
                  .fontColor(AppColor.TEXT_SECONDARY);
              }
              .width('100%')
              .padding(AppSize.CARD_PADDING)
              .backgroundColor(AppColor.SURFACE)
              .borderRadius(AppSize.CARD_RADIUS)
              .alignItems(HorizontalAlign.Start);
            }
          }
          .padding(AppSize.PAGE_PADDING)
          .width('100%');
        }
        .layoutWeight(1);
      } else {
        StateView({
          state: this.state,
          message: this.errorText,
          onRetry: () => {
            this.load();
          }
        })
          .layoutWeight(1);
      }
    }
    .width('100%')
    .height('100%')
    .backgroundColor(AppColor.BACKGROUND);
  }
}