/** Report list (HM-REP view-only, Q-HM-04 = no generation on mobile). */
import { router } from '@kit.ArkUI';
import { ReportService } from '../services/ReportService';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { ReportItem, ReportQuery, ReportStatusLabel } from '../common/types/Report';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';
import { RouteGuard } from '../security/RouteGuard';

@Entry
@Component
struct ReportsPage {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State items: ReportItem[] = [];

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
    this.load();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    const query: ReportQuery = { start: '', end: '', equipmentId: '', reportType: '' };
    try {
      const items: ReportItem[] = await ReportService.list(query);
      this.items = items;
      this.state = items.length === 0 ? ViewState.EMPTY : ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.errorText = error.hint();
      this.state = ViewState.ERROR;
    }
  }

  @Builder
  reportRow(item: ReportItem) {
    Row({ space: AppSize.GAP_SM }) {
      Column({ space: 2 }) {
        Text(item.title).fontSize(AppSize.FONT_BODY).fontWeight(FontWeight.Medium);
        Text(`${item.type} · ${item.period}`).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
        Text(`${item.createdAt} · ${item.author}`).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
      }
      .layoutWeight(1)
      .alignItems(HorizontalAlign.Start);
      Column({ space: 2 }) {
        Text(ReportStatusLabel.label(item.status)).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_SECONDARY);
        Text(item.dataSource).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
      }
      .alignItems(HorizontalAlign.End);
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .onClick(() => {
      router.pushUrl({ url: 'pages/ReportDetailPage', params: { id: item.id } });
    });
  }

  build() {
    Column() {
      PageHeader({
        title: '运维报告',
        subtitle: '仅在线查看 · 移动端不生成/不导出',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      Column({ space: AppSize.GAP_MD }) {
        if (this.state === ViewState.READY) {
          List({ space: AppSize.GAP_SM }) {
            ForEach(this.items, (item: ReportItem) => {
              ListItem() {
                this.reportRow(item);
              }
            }, (item: ReportItem) => item.id);
          }
          .layoutWeight(1)
          .width('100%');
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
      .padding(AppSize.PAGE_PADDING)
      .layoutWeight(1)
      .width('100%');
    }
    .width('100%')
    .height('100%')
    .backgroundColor(AppColor.BACKGROUND);
  }
}