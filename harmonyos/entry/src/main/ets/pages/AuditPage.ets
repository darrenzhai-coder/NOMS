/**
 * Audit log query page (H3-06, GB/T 46129 7.1.3): admin-only, read-only.
 * No local fallback — audit entries are never synthesized on the client.
 */
import { router } from '@kit.ArkUI';
import { AuditService } from '../services/AuditService';
import { AuthStore } from '../state/AuthStore';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { AuditItem, AuditPage as AuditPageData, AuditQuery } from '../common/types/System';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';

const PAGE_SIZE: number = 20;
/** 结果轮换：全部 → 成功 → 拒绝 → 失败（对齐后端 AuditResult）。 */
const RESULT_CYCLE: string[] = ['', 'success', 'denied', 'failure'];
const RESULT_LABELS: string[] = ['全部', '成功', '拒绝', '失败'];
const FORBIDDEN_TEXT: string = '审计日志仅管理员可查看';

@Entry
@Component
struct AuditPage {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State items: AuditItem[] = [];
  @State total: number = 0;
  @State page: number = 1;
  @State pageSize: number = PAGE_SIZE;
  @State actorFilter: string = '';
  @State actionFilter: string = '';
  @State resultFilter: string = '';

  aboutToAppear(): void {
    // 双重防线：本地角色先拦截，后端 403 仍按 FORBIDDEN 处理。
    if (!AuthStore.isAdmin()) {
      this.errorText = FORBIDDEN_TEXT;
      this.state = ViewState.FORBIDDEN;
      return;
    }
    this.load(1);
  }

  async load(targetPage: number): Promise<void> {
    if (!AuthStore.isAdmin()) {
      this.errorText = FORBIDDEN_TEXT;
      this.state = ViewState.FORBIDDEN;
      return;
    }
    this.state = ViewState.LOADING;
    this.page = targetPage < 1 ? 1 : targetPage;
    const query: AuditQuery = {
      page: this.page,
      pageSize: PAGE_SIZE,
      actor: this.actorFilter.trim(),
      action: this.actionFilter.trim(),
      result: this.resultFilter,
      start: '',
      end: ''
    };
    try {
      const data: AuditPageData = await AuditService.query(query);
      this.items = data.items;
      this.total = data.total;
      this.page = data.page > 0 ? data.page : this.page;
      this.pageSize = data.pageSize > 0 ? data.pageSize : PAGE_SIZE;
      this.state = data.items.length === 0 ? ViewState.EMPTY : ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (error.isForbidden()) {
        this.errorText = FORBIDDEN_TEXT;
        this.state = ViewState.FORBIDDEN;
      } else {
        this.errorText = error.hint();
        this.state = ViewState.ERROR;
      }
    }
  }

  private totalPages(): number {
    if (this.total <= 0 || this.pageSize <= 0) {
      return 1;
    }
    return Math.ceil(this.total / this.pageSize);
  }

  private resultLabel(): string {
    const index: number = RESULT_CYCLE.indexOf(this.resultFilter);
    if (index < 0) {
      return RESULT_LABELS[0];
    }
    return RESULT_LABELS[index];
  }

  private resultColor(result: string): string {
    if (result === 'success') {
      return AppColor.SUCCESS;
    }
    if (result === 'denied') {
      return AppColor.WARNING;
    }
    if (result === 'failure' || result === 'failed') {
      return AppColor.DANGER;
    }
    return AppColor.TEXT_SECONDARY;
  }

  @Builder
  filterPanel() {
    Column({ space: AppSize.GAP_SM }) {
      TextInput({ placeholder: '操作人（actor）', text: this.actorFilter })
        .height(40)
        .fontSize(AppSize.FONT_SMALL)
        .borderRadius(AppSize.CARD_RADIUS)
        .onChange((value: string) => {
          this.actorFilter = value;
        });
      TextInput({ placeholder: '动作（action），如 login', text: this.actionFilter })
        .height(40)
        .fontSize(AppSize.FONT_SMALL)
        .borderRadius(AppSize.CARD_RADIUS)
        .onChange((value: string) => {
          this.actionFilter = value;
        });
      Row({ space: AppSize.GAP_SM }) {
        Button(`结果：${this.resultLabel()}`)
          .fontSize(AppSize.FONT_SMALL)
          .height(34)
          .layoutWeight(1)
          .backgroundColor(this.resultFilter.length > 0 ? AppColor.PRIMARY_LIGHT : AppColor.SURFACE_ALT)
          .fontColor(this.resultFilter.length > 0 ? AppColor.PRIMARY : AppColor.TEXT_SECONDARY)
          .border({ width: 1, color: AppColor.BORDER })
          .onClick(() => {
            const index: number = RESULT_CYCLE.indexOf(this.resultFilter);
            const next: number = index < 0 ? 0 : (index + 1) % RESULT_CYCLE.length;
            this.resultFilter = RESULT_CYCLE[next];
            this.load(1);
          });
        Button('查询')
          .fontSize(AppSize.FONT_SMALL)
          .height(34)
          .backgroundColor(AppColor.PRIMARY)
          .fontColor(AppColor.SURFACE)
          .onClick(() => {
            this.load(1);
          });
        Button('重置')
          .fontSize(AppSize.FONT_SMALL)
          .height(34)
          .backgroundColor(AppColor.SURFACE_ALT)
          .fontColor(AppColor.TEXT_SECONDARY)
          .border({ width: 1, color: AppColor.BORDER })
          .onClick(() => {
            this.actorFilter = '';
            this.actionFilter = '';
            this.resultFilter = '';
            this.load(1);
          });
      }
      .width('100%');
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS);
  }

  @Builder
  auditRow(item: AuditItem) {
    Column({ space: 4 }) {
      Row({ space: 6 }) {
        Text(item.ts)
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.TEXT_TERTIARY)
          .layoutWeight(1);
        Text(item.result)
          .fontSize(AppSize.FONT_TINY)
          .fontColor(this.resultColor(item.result));
      }
      .width('100%');

      Row({ space: 6 }) {
        Text(item.actor).fontSize(AppSize.FONT_BODY).fontWeight(FontWeight.Medium);
        Text(`（${item.role}）`).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
      }
      .width('100%');

      Text(item.action).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_PRIMARY);
      Text(`${item.targetType} / ${item.targetId}`)
        .fontSize(AppSize.FONT_TINY)
        .fontColor(AppColor.TEXT_TERTIARY);
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .alignItems(HorizontalAlign.Start);
  }

  @Builder
  pager() {
    Row({ space: AppSize.GAP_SM }) {
      Button('上一页')
        .fontSize(AppSize.FONT_SMALL)
        .height(34)
        .backgroundColor(AppColor.SURFACE)
        .fontColor(this.page > 1 ? AppColor.PRIMARY : AppColor.TEXT_TERTIARY)
        .border({ width: 1, color: AppColor.BORDER })
        .enabled(this.page > 1)
        .onClick(() => {
          this.load(this.page - 1);
        });
      Text(`第 ${this.page} / ${this.totalPages()} 页 · 共 ${this.total} 条`)
        .fontSize(AppSize.FONT_TINY)
        .fontColor(AppColor.TEXT_SECONDARY)
        .layoutWeight(1)
        .textAlign(TextAlign.Center);
      Button('下一页')
        .fontSize(AppSize.FONT_SMALL)
        .height(34)
        .backgroundColor(AppColor.SURFACE)
        .fontColor(this.page < this.totalPages() ? AppColor.PRIMARY : AppColor.TEXT_TERTIARY)
        .border({ width: 1, color: AppColor.BORDER })
        .enabled(this.page < this.totalPages())
        .onClick(() => {
          this.load(this.page + 1);
        });
    }
    .width('100%');
  }

  build() {
    Column() {
      PageHeader({
        title: '审计日志',
        subtitle: '不可篡改 · 仅管理员',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      if (this.state === ViewState.FORBIDDEN) {
        StateView({ state: ViewState.FORBIDDEN, message: this.errorText })
          .layoutWeight(1);
      } else {
        Column({ space: AppSize.GAP_MD }) {
          this.filterPanel();
          if (this.state === ViewState.READY) {
            List({ space: AppSize.GAP_SM }) {
              ForEach(this.items, (item: AuditItem, index: number) => {
                ListItem() {
                  this.auditRow(item);
                }
              }, (item: AuditItem, index: number) => `${item.ts}|${item.actor}|${item.action}|${index}`);
            }
            .layoutWeight(1)
            .width('100%');

            this.pager();
          } else {
            StateView({
              state: this.state,
              message: this.errorText,
              onRetry: () => {
                this.load(this.page);
              }
            })
              .layoutWeight(1);
          }
        }
        .padding(AppSize.PAGE_PADDING)
        .layoutWeight(1)
        .width('100%');
      }
    }
    .width('100%')
    .height('100%')
    .backgroundColor(AppColor.BACKGROUND);
  }
}