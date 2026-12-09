/** Data quality section (H2-04): five-grade ledger plus the ADR-0007 caveat. */
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { QualityRecord } from '../common/types/Equipment';
import { QualityUtil } from '../common/QualityUtil';
import { StateView } from './StateView';

const GRADE_LABEL_WIDTH: number = 56;

@Component
export struct QualitySection {
  @Prop records: QualityRecord[] = [];
  @Prop dataState: string = ViewState.LOADING;
  @Prop message: string = '';
  onRetry: () => void = () => {};

  private rowKey(record: QualityRecord, index: number): string {
    return `${record.sensorId}-${record.observedAt}-${index}`;
  }

  private emptyText(): string {
    if (this.dataState === ViewState.EMPTY) {
      return '暂无质量记录';
    }
    return this.message;
  }

  build() {
    Column({ space: AppSize.GAP_SM }) {
      Text('数据质量').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);

      if (this.dataState === ViewState.READY) {
        ForEach(this.records, (record: QualityRecord, index: number) => {
          Row({ space: AppSize.GAP_SM }) {
            Column({ space: 2 }) {
              Text(record.sensorId)
                .fontSize(AppSize.FONT_SMALL)
                .fontColor(AppColor.TEXT_PRIMARY);
              Text(record.observedAt)
                .fontSize(AppSize.FONT_TINY)
                .fontColor(AppColor.TEXT_TERTIARY);
            }
            .layoutWeight(1)
            .alignItems(HorizontalAlign.Start);

            Text(QualityUtil.label(record.grade))
              .fontSize(AppSize.FONT_SMALL)
              .fontColor(QualityUtil.color(record.grade))
              .width(GRADE_LABEL_WIDTH)
              .textAlign(TextAlign.End);

            Text(record.reasons.length > 0 ? record.reasons : '—')
              .fontSize(AppSize.FONT_TINY)
              .fontColor(AppColor.TEXT_TERTIARY)
              .layoutWeight(1)
              .textAlign(TextAlign.End);
          }
          .width('100%');
        }, (record: QualityRecord, index: number) => this.rowKey(record, index));
      } else {
        StateView({
          state: this.dataState,
          message: this.emptyText(),
          onRetry: () => {
            this.onRetry();
          }
        });
      }

      Text('质量位不参与特征计算（ADR-0007）；bad 数据禁止进入诊断。')
        .fontSize(AppSize.FONT_TINY)
        .fontColor(AppColor.TEXT_TERTIARY);
    }
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .width('100%');
  }
}