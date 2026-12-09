/** Standard page header with optional back navigation and fallback marker. */
import { AppColor, AppSize } from '../common/Theme';
import { FallbackBanner } from './FallbackBanner';

@Component
export struct PageHeader {
  @Prop title: string = '';
  @Prop subtitle: string = '';
  @Prop showBack: boolean = false;
  onBack: () => void = () => {};
  onAction: () => void = () => {};
  @Prop actionLabel: string = '';

  build() {
    Column() {
      Row({ space: AppSize.GAP_MD }) {
        if (this.showBack) {
          Text('‹')
            .fontSize(30)
            .fontColor(AppColor.TEXT_PRIMARY)
            .width(AppSize.TOUCH_MIN)
            .height(AppSize.TOUCH_MIN)
            .textAlign(TextAlign.Center)
            .onClick(() => {
              this.onBack();
            });
        }
        Column({ space: 2 }) {
          Text(this.title).fontSize(AppSize.FONT_H2).fontWeight(FontWeight.Bold).fontColor(AppColor.TEXT_PRIMARY);
          if (this.subtitle.length > 0) {
            Text(this.subtitle).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
          }
        }
        .layoutWeight(1)
        .alignItems(HorizontalAlign.Start);

        if (this.actionLabel.length > 0) {
          Button(this.actionLabel)
            .fontSize(AppSize.FONT_SMALL)
            .height(32)
            .backgroundColor(AppColor.PRIMARY_LIGHT)
            .fontColor(AppColor.PRIMARY)
            .onClick(() => {
              this.onAction();
            });
        }
      }
      .width('100%')
      .height(AppSize.HEADER_HEIGHT)
      .padding({ left: AppSize.PAGE_PADDING, right: AppSize.PAGE_PADDING });

      FallbackBanner();
    }
    .width('100%')
    .backgroundColor(AppColor.SURFACE)
    .border({ width: { bottom: 1 }, color: AppColor.DIVIDER })
    .shadow({ radius: AppSize.CARD_SHADOW_RADIUS, color: AppSize.CARD_SHADOW_COLOR, offsetY: AppSize.CARD_SHADOW_OFFSET_Y });
  }
}