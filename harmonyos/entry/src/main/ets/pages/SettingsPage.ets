/** Settings (read-only on mobile, H3-05): thresholds, retention, data sources. */
import { router } from '@kit.ArkUI';
import { SettingsService } from '../services/SettingsService';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { DataSourceInfo, SettingsData } from '../common/types/System';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';
import { RouteGuard } from '../security/RouteGuard';

@Entry
@Component
struct SettingsPage {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State data: SettingsData | null = null;

  aboutToAppear(): void {
    if (!RouteGuard.ensureAdmin()) {
      return;
    }
    this.load();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    try {
      const data: SettingsData = await SettingsService.load();
      this.data = data;
      this.state = ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (error.code === 403) {
        this.errorText = '仅管理员可查看平台设置';
        this.state = ViewState.FORBIDDEN;
      } else {
        this.errorText = error.hint();
        this.state = ViewState.ERROR;
      }
    }
  }

  @Builder
  kvRow(label: string, value: string) {
    Row() {
      Text(label).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY).layoutWeight(1);
      Text(value).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_PRIMARY);
    }
    .width('100%')
    .padding({ top: 6, bottom: 6 })
    .border({ width: { bottom: 1 }, color: AppColor.DIVIDER });
  }

  build() {
    Column() {
      PageHeader({
        title: '平台设置（只读）',
        subtitle: '阈值/规则参数来自后端 YAML 配置',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      if (this.state === ViewState.READY && this.data !== null) {
        Scroll() {
          Column({ space: AppSize.GAP_MD }) {
            Column({ space: 2 }) {
              Text('诊断与阈值').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              this.kvRow('高置信度阈值', `${this.data.thresholds.confidenceHigh}`);
              this.kvRow('低置信度阈值', `${this.data.thresholds.confidenceLow}`);
              this.kvRow('最小有效测点', `${this.data.thresholds.minValidSensors}`);
              this.kvRow('健康权重（异常/故障/寿命/RUL）',
                `${this.data.thresholds.healthWeights.anomaly}/${this.data.thresholds.healthWeights.faultProb}/${this.data.thresholds.healthWeights.lifeConsumed}/${this.data.thresholds.healthWeights.rulLow}`);
              this.kvRow('质量突变率上限', `${this.data.thresholds.qualityJumpRateLimit}`);
              this.kvRow('质量平台阈值（点）', `${this.data.thresholds.qualityFlatlinePoints}`);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            Column({ space: 2 }) {
              Text('数据保留').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              this.kvRow('时序保留（天）', `${this.data.retention.timeSeriesDays}`);
              this.kvRow('结构化数据（天）', `${this.data.retention.structuredDays}`);
              this.kvRow('非结构化数据（天）', `${this.data.retention.unstructuredDays}`);
              this.kvRow('审计保留（天）', `${this.data.retention.auditDays}`);
              this.kvRow('换料周期（天）', `${this.data.retention.refuelingCycleDays}`);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            Column({ space: AppSize.GAP_SM }) {
              Text('数据源').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              ForEach(this.data.dataSources, (source: DataSourceInfo) => {
                Column({ space: 2 }) {
                  Text(`${source.name}（${source.type}）`).fontSize(AppSize.FONT_SMALL).fontWeight(FontWeight.Medium);
                  Text(`${source.endpoint} · 轮询 ${source.pollIntervalMs}ms · 质量回退 ${source.qualityFallback}`)
                    .fontSize(AppSize.FONT_TINY)
                    .fontColor(AppColor.TEXT_TERTIARY);
                }
                .width('100%')
                .alignItems(HorizontalAlign.Start);
              }, (source: DataSourceInfo) => source.name);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            Text('移动端为只读视图：修改阈值/规则/数据源请使用 PC 端（F-SYS-01 / Q-HM-04）。')
              .fontSize(AppSize.FONT_TINY)
              .fontColor(AppColor.TEXT_TERTIARY);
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