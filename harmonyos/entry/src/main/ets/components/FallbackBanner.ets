/** Visible marker for locally backfilled sample data (never silent). */
import { AppColor, AppSize } from '../common/Theme';
import { FallbackFlag } from '../common/FallbackData';

@Component
export struct FallbackBanner {
  build() {
    if (FallbackFlag.active()) {
      Row({ space: 6 }) {
        Text('⚠').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.WARNING);
        Text('本地示例数据（非实时）：后端接口未提供，仅用于界面演示，不得作为运行依据。')
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.WARNING)
          .layoutWeight(1);
      }
      .width('100%')
      .padding(8)
      .backgroundColor(AppColor.WARNING_BG)
      .borderRadius(8)
      .alignItems(VerticalAlign.Top);
    }
  }
}