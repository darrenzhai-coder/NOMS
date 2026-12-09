/** Diagnosis detail with three-state conclusion (HM-DIAG-01). */
import { router } from '@kit.ArkUI';
import { DiagnosisService } from '../services/DiagnosisService';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { DiagnosisContribution, DiagnosisDetail, VerdictMapper } from '../common/types/Diagnosis';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';
import { ComplianceNotice } from '../components/ComplianceNotice';
import { RouteGuard } from '../security/RouteGuard';

interface DiagnosisParams {
  id: string;
  equipmentId: string;
}

@Entry
@Component
struct DiagnosisDetailPage {
  @State recordId: string = '';
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State detail: DiagnosisDetail | null = null;

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
    const params = router.getParams() as DiagnosisParams;
    if (params !== undefined && params.id !== undefined) {
      this.recordId = params.id;
    }
    this.load();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    try {
      const detail: DiagnosisDetail = await DiagnosisService.detail(this.recordId);
      this.detail = detail;
      this.state = ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.errorText = error.hint();
      this.state = ViewState.ERROR;
    }
  }

  /** Optional fields are normalized to empty arrays so the UI never renders undefined. */
  private contributions(): DiagnosisContribution[] {
    if (this.detail !== null && this.detail.contributions !== undefined) {
      return this.detail.contributions;
    }
    return [];
  }

  private similarCases(): string[] {
    if (this.detail !== null && this.detail.similarCases !== undefined) {
      return this.detail.similarCases;
    }
    return [];
  }

  private statusColor(verdict: string): string {
    const status: string = VerdictMapper.toStatus(verdict);
    if (status === 'confirmed') {
      return AppColor.SUCCESS;
    }
    if (status === 'uncertain') {
      return AppColor.WARNING;
    }
    return AppColor.NEUTRAL;
  }

  private statusBackground(verdict: string): string {
    const status: string = VerdictMapper.toStatus(verdict);
    if (status === 'confirmed') {
      return AppColor.SUCCESS_BG;
    }
    if (status === 'uncertain') {
      return AppColor.WARNING_BG;
    }
    return AppColor.NEUTRAL_BG;
  }

  build() {
    Column() {
      PageHeader({
        title: '诊断结论',
        subtitle: this.recordId,
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      if (this.state === ViewState.READY && this.detail !== null) {
        Scroll() {
          Column({ space: AppSize.GAP_MD }) {
            Column({ space: 6 }) {
              Text(VerdictMapper.label(this.detail.verdict))
                .fontSize(AppSize.FONT_H2)
                .fontWeight(FontWeight.Bold)
                .fontColor(this.statusColor(this.detail.verdict));
              Text(`三态：${VerdictMapper.toStatus(this.detail.verdict)} · 置信度 ${VerdictMapper.confidenceLabel(this.detail.confidence)}`)
                .fontSize(AppSize.FONT_SMALL)
                .fontColor(AppColor.TEXT_SECONDARY);
              Text(`设备：${this.detail.equipmentName}（${this.detail.equipmentId}）`)
                .fontSize(AppSize.FONT_SMALL)
                .fontColor(AppColor.TEXT_SECONDARY);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(this.statusBackground(this.detail.verdict))
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            Column({ space: AppSize.GAP_SM }) {
              Text('判据链路').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              if (this.detail.evidence.length === 0) {
                Text('未返回判据').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
              }
              ForEach(this.detail.evidence, (item: string, index: number) => {
                Row({ space: AppSize.GAP_SM }) {
                  Text(`${index + 1}`)
                    .width(18)
                    .fontSize(AppSize.FONT_TINY)
                    .fontColor(AppColor.SURFACE)
                    .backgroundColor(AppColor.PRIMARY)
                    .borderRadius(9)
                    .textAlign(TextAlign.Center);
                  Text(item).fontSize(AppSize.FONT_SMALL).layoutWeight(1);
                }
                .width('100%');
              }, (item: string, index: number) => `${index}`);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            Column({ space: AppSize.GAP_SM }) {
              Text('指标贡献度').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              if (this.contributions().length === 0) {
                Text('后端未返回贡献度').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
              }
              ForEach(this.contributions(), (item: DiagnosisContribution, index: number) => {
                Column({ space: 4 }) {
                  Row() {
                    Text(item.metric)
                      .fontSize(AppSize.FONT_SMALL)
                      .fontColor(AppColor.TEXT_SECONDARY)
                      .layoutWeight(1);
                    Text(`${item.weight}%`)
                      .fontSize(AppSize.FONT_SMALL)
                      .fontWeight(FontWeight.Medium)
                      .fontColor(AppColor.TEXT_PRIMARY);
                  }
                  .width('100%');
                  Row() {
                    Row()
                      .width(`${item.weight}%`)
                      .height(8)
                      .backgroundColor(AppColor.PRIMARY)
                      .borderRadius(4);
                  }
                  .width('100%')
                  .height(8)
                  .backgroundColor(AppColor.SURFACE_ALT)
                  .borderRadius(4);
                  Text(item.value).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
                }
                .width('100%')
                .alignItems(HorizontalAlign.Start);
              }, (item: DiagnosisContribution, index: number) => `${item.metric}-${index}`);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            Column({ space: AppSize.GAP_SM }) {
              Text('相似历史案例').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              if (this.similarCases().length === 0) {
                Text('暂无相似案例').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
              }
              ForEach(this.similarCases(), (item: string, index: number) => {
                Row({ space: AppSize.GAP_SM }) {
                  Text(`${index + 1}`)
                    .width(18)
                    .fontSize(AppSize.FONT_TINY)
                    .fontColor(AppColor.PRIMARY)
                    .backgroundColor(AppColor.PRIMARY_LIGHT)
                    .borderRadius(9)
                    .textAlign(TextAlign.Center);
                  Text(item).fontSize(AppSize.FONT_SMALL).layoutWeight(1);
                }
                .width('100%')
                .alignItems(VerticalAlign.Top);
              }, (item: string, index: number) => `${index}`);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            Column({ space: AppSize.GAP_SM }) {
              Text('建议处置').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              Text(this.detail.recommendation.length > 0 ? this.detail.recommendation : '—')
                .fontSize(AppSize.FONT_SMALL)
                .fontColor(AppColor.TEXT_SECONDARY);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            Column({ space: 4 }) {
              Text('可追溯信息（SEC-HM-12）').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              Text(`规则版本：${this.detail.ruleVersion}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
              Text(`模型版本：${this.detail.modelVersion}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
              Text(`数据源：${this.detail.dataSource}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
              Text(`生成时间：${this.detail.createdAt}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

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