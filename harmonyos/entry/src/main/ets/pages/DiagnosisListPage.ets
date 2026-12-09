/** Diagnosis history + one-click run entry (HM-DIAG-01). */
import { router } from '@kit.ArkUI';
import { DiagnosisService } from '../services/DiagnosisService';
import { AuthStore } from '../state/AuthStore';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { DiagnosisListItem, VerdictMapper } from '../common/types/Diagnosis';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';
import { ComplianceNotice } from '../components/ComplianceNotice';
import { RouteGuard } from '../security/RouteGuard';

interface DiagnosisListParams {
  equipmentId: string;
}

@Entry
@Component
struct DiagnosisListPage {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State items: DiagnosisListItem[] = [];
  @State equipmentId: string = '';
  @State runMessage: string = '';
  @State running: boolean = false;

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
    const params = router.getParams() as DiagnosisListParams;
    if (params !== undefined && params.equipmentId !== undefined) {
      this.equipmentId = params.equipmentId;
    }
    this.load();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    try {
      const items: DiagnosisListItem[] = await DiagnosisService.list();
      this.items = items;
      this.state = items.length === 0 ? ViewState.EMPTY : ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.errorText = error.code === 404
        ? '后端暂未提供诊断历史列表接口（待确认），可先尝试一键诊断'
        : error.hint();
      this.state = ViewState.ERROR;
    }
  }

  async runDiagnosis(): Promise<void> {
    if (this.equipmentId.length === 0) {
      this.runMessage = '请从设备 360 详情页发起诊断';
      return;
    }
    if (!AuthStore.canExecuteDiagnosis()) {
      this.runMessage = '当前角色无权执行诊断';
      return;
    }
    this.running = true;
    try {
      const result = await DiagnosisService.run(this.equipmentId);
      this.runMessage = `任务已提交：${result.task_id}（状态 ${result.status}）`;
      router.pushUrl({
        url: 'pages/DiagnosisDetailPage',
        params: { id: result.task_id, equipmentId: this.equipmentId }
      });
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.runMessage = error.code === 404
        ? '后端暂未提供一键诊断接口（待确认），H4 联调时接入'
        : error.hint();
    } finally {
      this.running = false;
    }
  }

  @Builder
  runCard() {
    Column({ space: AppSize.GAP_SM }) {
      Text('一键诊断')
        .fontSize(AppSize.FONT_H3)
        .fontWeight(FontWeight.Medium);
      Text(this.equipmentId.length > 0 ? `目标设备：${this.equipmentId}` : '请从设备 360 详情页进入以指定设备')
        .fontSize(AppSize.FONT_SMALL)
        .fontColor(AppColor.TEXT_SECONDARY);
      if (this.runMessage.length > 0) {
        Text(this.runMessage).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.PRIMARY);
      }
      Button(this.running ? '提交中…' : '发起诊断')
        .width('100%')
        .height(AppSize.TOUCH_MIN)
        .backgroundColor(AppColor.PRIMARY)
        .enabled(!this.running && AuthStore.canExecuteDiagnosis())
        .onClick(() => {
          this.runDiagnosis();
        });
      Text('诊断结论为辅助判读，处置按正式规程执行（C-SCOPE-01）。')
        .fontSize(AppSize.FONT_TINY)
        .fontColor(AppColor.TEXT_TERTIARY);
    }
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .width('100%');
  }

  @Builder
  itemRow(item: DiagnosisListItem) {
    Row({ space: AppSize.GAP_SM }) {
      Column({ space: 2 }) {
        Text(item.equipmentName.length > 0 ? item.equipmentName : item.equipmentId)
          .fontSize(AppSize.FONT_BODY)
          .fontWeight(FontWeight.Medium);
        Text(`${item.createdAt} · ${item.ruleVersion}`)
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.TEXT_TERTIARY);
      }
      .layoutWeight(1)
      .alignItems(HorizontalAlign.Start);
      Text(VerdictMapper.label(item.verdict))
        .fontSize(AppSize.FONT_SMALL)
        .fontColor(AppColor.TEXT_SECONDARY);
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .onClick(() => {
      router.pushUrl({
        url: 'pages/DiagnosisDetailPage',
        params: { id: item.id, equipmentId: item.equipmentId }
      });
    });
  }

  build() {
    Column() {
      PageHeader({
        title: '诊断历史',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      Scroll() {
        Column({ space: AppSize.GAP_MD }) {
          this.runCard();
          if (this.state === ViewState.READY) {
            ForEach(this.items, (item: DiagnosisListItem) => {
              this.itemRow(item);
            }, (item: DiagnosisListItem) => item.id);
          } else if (this.state === ViewState.EMPTY) {
            StateView({ state: ViewState.EMPTY, message: '暂无历史诊断' });
          } else {
            StateView({
              state: this.state,
              message: this.errorText,
              onRetry: () => {
                this.load();
              }
            });
          }
          ComplianceNotice({ compact: true });
        }
        .padding(AppSize.PAGE_PADDING)
        .width('100%');
      }
      .layoutWeight(1);
    }
    .width('100%')
    .height('100%')
    .backgroundColor(AppColor.BACKGROUND);
  }
}