/** KPI tile used on the dashboard. */
import { AppColor, AppSize } from '../common/Theme';

@Component
export struct KpiCard {
  @Prop label: string = '';
  @Prop value: string = '';
  @Prop unit: string = '';
  @Prop tone: string = 'primary';

  private toneColor(): string {
    if (this.tone === 'danger') {
      return AppColor.DANGER;
    }
    if (this.tone === 'warning') {
      return AppColor.WARNING;
    }
    if (this.tone === 'success') {
      return AppColor.SUCCESS;
    }
    return AppColor.PRIMARY;
  }

  build() {
    Column({ space: 4 }) {
      Text(this.label).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
      Row({ space: 2 }) {
        Text(this.value).fontSize(24).fontWeight(FontWeight.Bold).fontColor(this.toneColor());
        if (this.unit.length > 0) {
          Text(this.unit).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
        }
      }
      .alignItems(VerticalAlign.Bottom);
    }
    .layoutWeight(1)
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .shadow({ radius: AppSize.CARD_SHADOW_RADIUS, color: AppSize.CARD_SHADOW_COLOR, offsetY: AppSize.CARD_SHADOW_OFFSET_Y })
    .alignItems(HorizontalAlign.Start)
  }
}