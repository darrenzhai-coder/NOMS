/**
 * Telemetry trend section (H2-04): last 24h samples rendered as lightweight
 * bars. Deliberately Canvas-free so page lifecycle/scroll performance stays
 * predictable; colour follows the quality grade, never the raw value.
 */
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { TelemetryPoint } from '../common/types/Equipment';
import { QualityUtil } from '../common/QualityUtil';
import { StateView } from './StateView';

const MAX_BARS: number = 24;
const BAR_WIDTH: number = 6;
const BAR_GAP: number = 2;
const BAR_MIN_HEIGHT: number = 4;
const BAR_MAX_HEIGHT: number = 64;
const CHART_HEIGHT: number = 68;

@Component
export struct TelemetrySection {
  @Prop points: TelemetryPoint[] = [];
  @Prop dataState: string = ViewState.LOADING;
  @Prop message: string = '';
  @Prop dataSource: string = '';
  onRetry: () => void = () => {};

  private visiblePoints(): TelemetryPoint[] {
    return this.points.slice(0, MAX_BARS);
  }

  private minValue(): number {
    const items: TelemetryPoint[] = this.visiblePoints();
    if (items.length === 0) {
      return 0;
    }
    let min: number = items[0].value;
    for (const item of items) {
      if (item.value < min) {
        min = item.value;
      }
    }
    return min;
  }

  private maxValue(): number {
    const items: TelemetryPoint[] = this.visiblePoints();
    if (items.length === 0) {
      return 0;
    }
    let max: number = items[0].value;
    for (const item of items) {
      if (item.value > max) {
        max = item.value;
      }
    }
    return max;
  }

  /** Normalise into [4, 64] px; a flat series keeps a readable mid height. */
  private barHeight(value: number): number {
    const min: number = this.minValue();
    const max: number = this.maxValue();
    const span: number = max - min;
    if (span <= 0) {
      return Math.round((BAR_MIN_HEIGHT + BAR_MAX_HEIGHT) / 2);
    }
    const ratio: number = (value - min) / span;
    return Math.round(BAR_MIN_HEIGHT + ratio * (BAR_MAX_HEIGHT - BAR_MIN_HEIGHT));
  }

  private barKey(point: TelemetryPoint, index: number): string {
    return `${point.observedAt}-${point.metric}-${index}`;
  }

  private emptyText(): string {
    if (this.dataState === ViewState.EMPTY) {
      return '暂无时序数据';
    }
    return this.message;
  }

  build() {
    Column({ space: AppSize.GAP_SM }) {
      Text('近 24 小时趋势').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);

      if (this.dataState === ViewState.READY) {
        Row({ space: BAR_GAP }) {
          ForEach(this.visiblePoints(), (point: TelemetryPoint, index: number) => {
            Column() {
              Column()
                .width(BAR_WIDTH)
                .height(this.barHeight(point.value))
                .backgroundColor(QualityUtil.color(point.quality))
                .borderRadius(2);
            }
            .justifyContent(FlexAlign.End)
            .alignItems(HorizontalAlign.Center);
          }, (point: TelemetryPoint, index: number) => this.barKey(point, index));
        }
        .height(CHART_HEIGHT)
        .width('100%')
        .alignItems(VerticalAlign.Bottom);

        Text(`数据源：${this.dataSource.length > 0 ? this.dataSource : '—'}`)
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.TEXT_TERTIARY);
        Text('柱高为该指标最近 24h 采样值（归一化）')
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.TEXT_TERTIARY);
      } else {
        StateView({
          state: this.dataState,
          message: this.emptyText(),
          onRetry: () => {
            this.onRetry();
          }
        });
      }
    }
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .width('100%');
  }
}