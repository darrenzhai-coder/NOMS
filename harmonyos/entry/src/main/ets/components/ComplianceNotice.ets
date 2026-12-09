/** Compliance notice (SEC-HM-11, C-SCOPE-01). Non-dismissible. */
import { AppColor, AppSize } from '../common/Theme';
import { AppConfig } from '../common/AppConfig';

@Component
export struct ComplianceNotice {
  @Prop compact: boolean = false;

  build() {
    Row({ space: 6 }) {
      Text('ⓘ').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.INFO);
      Text(AppConfig.COMPLIANCE_NOTICE)
        .fontSize(this.compact ? AppSize.FONT_TINY : AppSize.FONT_SMALL)
        .fontColor(AppColor.TEXT_SECONDARY)
        .layoutWeight(1)
        .lineHeight(this.compact ? 16 : 20);
    }
    .width('100%')
    .padding(this.compact ? 8 : AppSize.GAP_MD)
    .backgroundColor(AppColor.INFO_BG)
    .borderRadius(8)
    .alignItems(VerticalAlign.Top)
  }
}