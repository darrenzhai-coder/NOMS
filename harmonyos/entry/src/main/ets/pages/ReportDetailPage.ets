/** Report detail: renders server HTML as plain text (no local export, HC-04). */
import { router } from '@kit.ArkUI';
import { ReportService } from '../services/ReportService';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { ReportDetail } from '../common/types/Report';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';
import { ComplianceNotice } from '../components/ComplianceNotice';
import { RouteGuard } from '../security/RouteGuard';

interface ReportParams {
  id: string;
}

@Entry
@Component
struct ReportDetailPage {
  @State recordId: string = '';
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State detail: ReportDetail | null = null;

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
    const params = router.getParams() as ReportParams;
    if (params !== undefined && params.id !== undefined) {
      this.recordId = params.id;
    }
    this.load();
  }

  private stripHtml(html: string): string {
    let text: string = html;
    text = text.replace(/<br\s*\/?>/gi, '\n');
    text = text.replace(/<\/(p|div|h1|h2|h3|li|tr)>/gi, '\n');
    text = text.replace(/<[^>]+>/g, '');
    text = text.replace(/&nbsp;/g, ' ');
    text = text.replace(/&lt;/g, '<');
    text = text.replace(/&gt;/g, '>');
    text = text.replace(/&amp;/g, '&');
    return text.trim();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    try {
      const detail: ReportDetail = await ReportService.detail(this.recordId);
      this.detail = detail;
      this.state = ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.errorText = error.hint();
      this.state = ViewState.ERROR;
    }
  }

  build() {
    Column() {
      PageHeader({
        title: '报告详情',
        subtitle: this.detail !== null ? this.detail.title : this.recordId,
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      if (this.state === ViewState.READY && this.detail !== null) {
        Scroll() {
          Column({ space: AppSize.GAP_MD }) {
            Text(`${this.detail.type} · ${this.detail.period} · ${this.detail.createdAt}`)
              .fontSize(AppSize.FONT_SMALL)
              .fontColor(AppColor.TEXT_TERTIARY)
              .width('100%');
            Text(this.stripHtml(this.detail.contentHtml))
              .fontSize(AppSize.FONT_BODY)
              .lineHeight(24)
              .fontColor(AppColor.TEXT_PRIMARY)
              .width('100%');
            ComplianceNotice({});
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