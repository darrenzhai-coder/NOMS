/** Equipment 360 detail (HM-EQ-02). */
import { router } from '@kit.ArkUI';
import { EquipmentService } from '../services/EquipmentService';
import { AuthStore } from '../state/AuthStore';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { EquipmentDetail, QualityRecord, SensorInfo, TelemetryPoint } from '../common/types/Equipment';
import { HealthLevelUtil } from '../common/types/Dashboard';
import { VerdictMapper } from '../common/types/Diagnosis';
import { WarningBrief, WarningLevelLabel } from '../common/types/Warning';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';
import { TelemetrySection } from '../components/TelemetrySection';
import { QualitySection } from '../components/QualitySection';
import { ComplianceNotice } from '../components/ComplianceNotice';
import { RouteGuard } from '../security/RouteGuard';

interface EquipmentParams {
  id: string;
}

@Entry
@Component
struct EquipmentDetailPage {
  @State recordId: string = '';
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State detail: EquipmentDetail | null = null;
  @State telemetry: TelemetryPoint[] = [];
  @State telemetryState: string = ViewState.LOADING;
  @State telemetryMessage: string = '';
  @State quality: QualityRecord[] = [];
  @State qualityState: string = ViewState.LOADING;
  @State qualityMessage: string = '';

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
    const params = router.getParams() as EquipmentParams;
    if (params !== undefined && params.id !== undefined) {
      this.recordId = params.id;
    }
    this.load();
    this.loadTelemetry();
    this.loadQuality();
  }

  /** Same 24h window for both telemetry and quality (H2-04). */
  private windowFromIso(): string {
    return new Date(Date.now() - 24 * 3600 * 1000).toISOString();
  }

  private windowToIso(): string {
    return new Date().toISOString();
  }

  async loadTelemetry(): Promise<void> {
    this.telemetryState = ViewState.LOADING;
    this.telemetryMessage = '';
    try {
      const points: TelemetryPoint[] = await EquipmentService.telemetry(
        this.recordId, this.windowFromIso(), this.windowToIso(), []);
      this.telemetry = points;
      this.telemetryState = points.length === 0 ? ViewState.EMPTY : ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.telemetryMessage = error.hint();
      this.telemetryState = ViewState.ERROR;
    }
  }

  async loadQuality(): Promise<void> {
    this.qualityState = ViewState.LOADING;
    this.qualityMessage = '';
    try {
      const records: QualityRecord[] = await EquipmentService.quality(
        this.recordId, this.windowFromIso(), this.windowToIso());
      this.quality = records;
      this.qualityState = records.length === 0 ? ViewState.EMPTY : ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.qualityMessage = error.hint();
      this.qualityState = ViewState.ERROR;
    }
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    try {
      const detail: EquipmentDetail = await EquipmentService.detail(this.recordId);
      this.detail = detail;
      this.state = ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.errorText = error.code === 404 ? '设备不存在或已软删除' : error.hint();
      this.state = error.code === 404 ? ViewState.EMPTY : ViewState.ERROR;
    }
  }

  @Builder
  basicCard(detail: EquipmentDetail) {
    Column({ space: AppSize.GAP_SM }) {
      Row({ space: AppSize.GAP_SM }) {
        Column({ space: 2 }) {
          Text(detail.name).fontSize(AppSize.FONT_H2).fontWeight(FontWeight.Bold);
          Text(`${detail.code} · ${detail.category}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
        }
        .layoutWeight(1)
        .alignItems(HorizontalAlign.Start);
        Column({ space: 2 }) {
          Text(`${detail.healthScore}`)
            .fontSize(28)
            .fontWeight(FontWeight.Bold)
            .fontColor(HealthLevelUtil.color(HealthLevelUtil.fromScore(detail.healthScore)));
          Text(HealthLevelUtil.label(HealthLevelUtil.fromScore(detail.healthScore)))
            .fontSize(AppSize.FONT_SMALL)
            .fontColor(HealthLevelUtil.color(HealthLevelUtil.fromScore(detail.healthScore)));
        }
      }
      .width('100%');

      this.infoRow('所属系统', detail.system);
      this.infoRow('安装位置', detail.location);
      this.infoRow('运行状态', detail.status);
      this.infoRow('预警数量', `${detail.warningCount} 条`);
      this.infoRow('数据源', detail.dataSource);
      this.infoRow('最近活跃', detail.lastActiveAt);
    }
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .width('100%');
  }

  @Builder
  infoRow(label: string, value: string) {
    Row() {
      Text(label).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY).width(88);
      Text(value.length > 0 ? value : '—')
        .fontSize(AppSize.FONT_SMALL)
        .fontColor(AppColor.TEXT_PRIMARY)
        .layoutWeight(1);
    }
    .width('100%');
  }

  @Builder
  diagnosisCard(detail: EquipmentDetail) {
    Column({ space: AppSize.GAP_SM }) {
      Row() {
        Text('最近诊断结论').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium).layoutWeight(1);
        Text(VerdictMapper.label(detail.diagnosis.verdict))
          .fontSize(AppSize.FONT_SMALL)
          .fontColor(AppColor.TEXT_SECONDARY);
      }
      .width('100%');
      Text(detail.diagnosis.evidence.length > 0 ? detail.diagnosis.evidence : '—')
        .fontSize(AppSize.FONT_SMALL)
        .fontColor(AppColor.TEXT_SECONDARY);
      Text(`规则版本 ${detail.diagnosis.ruleVersion} · 数据源 ${detail.diagnosis.dataSource}`)
        .fontSize(AppSize.FONT_TINY)
        .fontColor(AppColor.TEXT_TERTIARY);
      Row({ space: AppSize.GAP_SM }) {
        Button('查看诊断详情')
          .fontSize(AppSize.FONT_SMALL)
          .height(36)
          .backgroundColor(AppColor.PRIMARY_LIGHT)
          .fontColor(AppColor.PRIMARY)
          .onClick(() => {
            router.pushUrl({
              url: 'pages/DiagnosisDetailPage',
              params: { id: detail.diagnosis.ruleVersion, equipmentId: detail.id }
            });
          });
        if (AuthStore.canExecuteDiagnosis()) {
          Button('发起一键诊断')
            .fontSize(AppSize.FONT_SMALL)
            .height(36)
            .backgroundColor(AppColor.PRIMARY)
            .onClick(() => {
              router.pushUrl({ url: 'pages/DiagnosisListPage', params: { equipmentId: detail.id } });
            });
        }
      }
      .width('100%');
    }
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .width('100%');
  }

  @Builder
  sensorCard(detail: EquipmentDetail) {
    Column({ space: AppSize.GAP_SM }) {
      Text('测点数据摘要').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
      if (detail.sensors.length === 0) {
        Text('无测点数据').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
      }
      ForEach(detail.sensors, (sensor: SensorInfo) => {
        Row() {
          Text(sensor.name).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY).layoutWeight(1);
          Text(`${sensor.value} ${sensor.unit}`)
            .fontSize(AppSize.FONT_SMALL)
            .fontWeight(FontWeight.Medium)
            .fontColor(sensor.status === 'warning' ? AppColor.WARNING : AppColor.TEXT_PRIMARY);
          Text(`  限值 ${sensor.limit}`).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
        }
        .width('100%');
      }, (sensor: SensorInfo) => sensor.name);
    }
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .width('100%');
  }

  @Builder
  rulCard(detail: EquipmentDetail) {
    Column({ space: AppSize.GAP_SM }) {
      Text('剩余寿命（RUL）').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
      if (detail.rul.estimable && detail.rul.remainingDays !== null) {
        Text(`剩余约 ${detail.rul.remainingDays} 天（置信度 ${detail.rul.confidence}）`)
          .fontSize(AppSize.FONT_SMALL)
          .fontColor(AppColor.TEXT_PRIMARY);
      } else {
        Text('不可估计：缺少 run-to-failure 数据，不宣称精度')
          .fontSize(AppSize.FONT_SMALL)
          .fontColor(AppColor.TEXT_SECONDARY);
      }
      Text(`模型版本 ${detail.rul.modelVersion}`)
        .fontSize(AppSize.FONT_TINY)
        .fontColor(AppColor.TEXT_TERTIARY);
    }
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .width('100%');
  }

  @Builder
  warningCard(detail: EquipmentDetail) {
    Column({ space: AppSize.GAP_SM }) {
      Text('最新预警').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
      if (detail.warnings.length === 0) {
        Text('无预警').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
      }
      ForEach(detail.warnings, (warning: WarningBrief) => {
        Row({ space: AppSize.GAP_SM }) {
          Text(WarningLevelLabel.label(warning.level))
            .fontSize(AppSize.FONT_TINY)
            .fontColor(warning.level === 'critical' ? AppColor.DANGER : AppColor.WARNING);
          Text(warning.title).fontSize(AppSize.FONT_SMALL).layoutWeight(1);
          Text(warning.status).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
        }
        .width('100%');
        Text(warning.raisedAt).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
      }, (warning: WarningBrief) => warning.id);
    }
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .width('100%');
  }

  build() {
    Column() {
      PageHeader({
        title: '设备 360',
        subtitle: this.recordId,
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      if (this.state === ViewState.READY && this.detail !== null) {
        Scroll() {
          Column({ space: AppSize.GAP_MD }) {
            this.basicCard(this.detail);
            this.diagnosisCard(this.detail);
            this.sensorCard(this.detail);
            TelemetrySection({
              points: this.telemetry,
              dataState: this.telemetryState,
              message: this.telemetryMessage,
              dataSource: this.detail.dataSource,
              onRetry: () => {
                this.loadTelemetry();
              }
            });
            QualitySection({
              records: this.quality,
              dataState: this.qualityState,
              message: this.qualityMessage,
              onRetry: () => {
                this.loadQuality();
              }
            });
            this.rulCard(this.detail);
            this.warningCard(this.detail);
            ComplianceNotice({});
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