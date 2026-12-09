/** Four-state container: loading / ready / empty / error (with retry). */
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';

@Component
export struct StateView {
  @Prop state: string = ViewState.LOADING;
  @Prop message: string = '';
  onRetry: () => void = () => {};

  build() {
    if (this.state === ViewState.LOADING) {
      Column({ space: AppSize.GAP_MD }) {
        LoadingProgress().width(40).height(40).color(AppColor.PRIMARY);
        Text('正在加载…').fontSize(AppSize.FONT_BODY).fontColor(AppColor.TEXT_SECONDARY);
      }
      .width('100%')
      .padding(AppSize.PAGE_PADDING * 2)
      .justifyContent(FlexAlign.Center)
    } else if (this.state === ViewState.EMPTY) {
      Column({ space: AppSize.GAP_SM }) {
        Text('—').fontSize(28).fontColor(AppColor.TEXT_TERTIARY);
        Text(this.message.length > 0 ? this.message : '暂无数据')
          .fontSize(AppSize.FONT_BODY)
          .fontColor(AppColor.TEXT_SECONDARY);
      }
      .width('100%')
      .padding(AppSize.PAGE_PADDING * 2)
      .justifyContent(FlexAlign.Center)
    } else if (this.state === ViewState.ERROR) {
      Column({ space: AppSize.GAP_MD }) {
        Text('!').fontSize(28).fontColor(AppColor.DANGER);
        Text(this.message.length > 0 ? this.message : '数据加载失败')
          .fontSize(AppSize.FONT_BODY)
          .fontColor(AppColor.TEXT_SECONDARY)
          .textAlign(TextAlign.Center);
        Button('重新加载')
          .fontSize(AppSize.FONT_BODY)
          .backgroundColor(AppColor.PRIMARY)
          .height(AppSize.TOUCH_MIN)
          .onClick(() => {
            this.onRetry();
          });
      }
      .width('100%')
      .padding(AppSize.PAGE_PADDING * 2)
      .justifyContent(FlexAlign.Center)
    } else if (this.state === ViewState.FORBIDDEN) {
      Column({ space: AppSize.GAP_SM }) {
        Text('🔒').fontSize(28).fontColor(AppColor.NEUTRAL);
        Text(this.message.length > 0 ? this.message : '当前账号无此页面权限')
          .fontSize(AppSize.FONT_BODY)
          .fontColor(AppColor.TEXT_SECONDARY);
      }
      .width('100%')
      .padding(AppSize.PAGE_PADDING * 2)
      .justifyContent(FlexAlign.Center)
    }
  }
}