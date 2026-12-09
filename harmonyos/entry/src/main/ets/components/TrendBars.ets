/** Lightweight trend bars (Canvas-free, keeps list scrolling smooth). */
import { AppColor, AppSize } from '../common/Theme';
import { TrendPoint } from '../common/types/Dashboard';

@Component
export struct TrendBars {
  @Prop points: TrendPoint[] = [];

  private maxHealth(): number {
    let max: number = 1;
    for (const point of this.points) {
      if (point.avgHealth > max) {
        max = point.avgHealth;
      }
    }
    return max;
  }

  private barColor(value: number): string {
    if (value >= 80) {
      return AppColor.HEALTH_HEALTHY;
    }
    if (value >= 60) {
      return AppColor.HEALTH_DEGRADED;
    }
    return AppColor.DANGER;
  }

  build() {
    Column({ space: 6 }) {
      Row({ space: 6 }) {
        ForEach(this.points, (point: TrendPoint) => {
          Column({ space: 4 }) {
            Column()
              .width(14)
              .height(Math.max(4, Math.round(point.avgHealth / this.maxHealth() * 72)))
              .backgroundColor(this.barColor(point.avgHealth))
              .borderRadius(3);
            Text(point.date.length >= 5 ? point.date.substring(5) : point.date)
              .fontSize(AppSize.FONT_TINY)
              .fontColor(AppColor.TEXT_TERTIARY);
          }
          .layoutWeight(1)
          .justifyContent(FlexAlign.End)
          .alignItems(HorizontalAlign.Center);
        }, (point: TrendPoint) => point.date);
      }
      .height(94)
      .alignItems(VerticalAlign.Bottom)
      .width('100%');

      Text('柱高为日均健康分（满量程 = 当前最高值）')
        .fontSize(AppSize.FONT_TINY)
        .fontColor(AppColor.TEXT_TERTIARY);
    }
    .width('100%');
  }
}