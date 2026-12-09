/** Self-check and platform info (HM-SYS-04). Admin sees full detail (Q-10). */
import { router } from '@kit.ArkUI';
import { SelfCheckService } from '../services/SelfCheckService';
import { AuthStore } from '../state/AuthStore';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { SelfCheckData, SelfCheckItem } from '../common/types/System';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';
import { RouteGuard } from '../security/RouteGuard';

@Entry
@Component
struct SelfCheckPage {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State data: SelfCheckData | null = null;

  aboutToAppear(): void {
    if (!RouteGuard.ensureAdmin()) {
      return;
    }
    this.load();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    try {
      const data: SelfCheckData = await SelfCheckService.load();
      this.data = data;
      this.state = ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (error.code === 403) {
        this.errorText = '仅管理员可查看完整自检信息';
        this.state = ViewState.FORBIDDEN;
      } else {
        this.errorText = error.hint();
        this.state = ViewState.ERROR;
      }
    }
  }

  private okCount(): number {
    if (this.data === null) {
      return 0;
    }
    let ok: number = 0;
    for (const item of this.data.checks) {
      if (item.status === 'ok' || item.status === 'pass') {
        ok += 1;
      }
    }
    return ok;
  }

  @Builder
  checkRow(item: SelfCheckItem, showDetail: boolean) {
    Row({ space: AppSize.GAP_SM }) {
      Text(item.status === 'ok' || item.status === 'pass' ? '●' : '◆')
        .fontSize(AppSize.FONT_SMALL)
        .fontColor(item.status === 'ok' || item.status === 'pass' ? AppColor.SUCCESS : AppColor.DANGER);
      Column({ space: 2 }) {
        Text(item.name).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_PRIMARY);
        Text(showDetail ? item.message : '检查项').fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
      }
      .layoutWeight(1)
      .alignItems(HorizontalAlign.Start);
    }
    .width('100%')
    .padding({ top: 6, bottom: 6 })
    .border({ width: { bottom: 1 }, color: AppColor.DIVIDER });
  }

  build() {
    Column() {
      PageHeader({
        title: '系统自检',
        subtitle: this.data !== null ? `总体状态：${this.data.status}` : '',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      if (this.state === ViewState.READY && this.data !== null) {
        Scroll() {
          Column({ space: AppSize.GAP_MD }) {
            Row({ space: AppSize.GAP_MD }) {
              Column({ space: 2 }) {
                Text(`${this.okCount()}/${this.data.checks.length}`)
                  .fontSize(24)
                  .fontWeight(FontWeight.Bold)
                  .fontColor(AppColor.PRIMARY);
                Text('检查项通过').fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
              }
              .layoutWeight(1)
              .alignItems(HorizontalAlign.Start);
              Column({ space: 2 }) {
                Text(AuthStore.isAdmin() ? '完整模式' : '摘要模式')
                  .fontSize(AppSize.FONT_BODY)
                  .fontWeight(FontWeight.Medium);
                Text('按 Q-10 口径裁剪').fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
              }
              .layoutWeight(1)
              .alignItems(HorizontalAlign.Start);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS);

            Column({ space: AppSize.GAP_SM }) {
              Text('自检明细').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
              ForEach(this.data.checks, (item: SelfCheckItem) => {
                this.checkRow(item, AuthStore.isAdmin());
              }, (item: SelfCheckItem) => item.name);
            }
            .width('100%')
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start);

            if (AuthStore.isAdmin()) {
              Column({ space: 4 }) {
                Text('平台信息').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
                Text(`版本：${this.data.platform.version}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
                Text(`操作系统：${this.data.platform.os}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
                Text(`架构：${this.data.platform.arch}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
                Text(`存储：${this.data.platform.storage}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
                Text(`设备 ${this.data.catalog.equipmentCount} 台 · 预警 ${this.data.catalog.warningCount} 条 · 数据点 ${this.data.catalog.dataPoints}`)
                  .fontSize(AppSize.FONT_SMALL)
                  .fontColor(AppColor.TEXT_SECONDARY);
                Text(`数据源：${this.data.catalog.dataSource}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
              }
              .width('100%')
              .padding(AppSize.CARD_PADDING)
              .backgroundColor(AppColor.SURFACE)
              .borderRadius(AppSize.CARD_RADIUS)
              .alignItems(HorizontalAlign.Start);
            }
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