/** Warning list + handling (HM-WARN-01). */
import { WarningService } from '../services/WarningService';
import { AuthStore } from '../state/AuthStore';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import {
  WarningItem,
  WarningLevelLabel,
  WarningStats,
  WarningStatusLabel
} from '../common/types/Warning';
import { BadgeMapper, StatusBadge } from '../components/StatusBadge';
import { StateView } from '../components/StateView';
import { ComplianceNotice } from '../components/ComplianceNotice';

@Component
export struct WarningListView {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State items: WarningItem[] = [];
  @State allItems: WarningItem[] = [];
  @State levelFilter: string = '';
  @State statusFilter: string = '';
  @State expandedId: string = '';
  @State actionMessage: string = '';
  /** H2-07：展开项的处理备注，成功后清空；失败保留以避免输入丢失。 */
  @State remark: string = '';
  @State stats: WarningStats = { critical: 0, major: 0, minor: 0, info: 0 };

  aboutToAppear(): void {
    this.load();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    try {
      const items: WarningItem[] = await WarningService.list(this.statusFilter, this.levelFilter);
      this.allItems = items;
      this.stats = WarningService.countByLevel(items);
      this.applyFilter();
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.errorText = error.hint();
      this.state = ViewState.ERROR;
    }
  }

  applyFilter(): void {
    let result: WarningItem[] = this.allItems;
    result = WarningService.filterByLevel(result, this.levelFilter);
    result = WarningService.filterByStatus(result, this.statusFilter);
    this.items = result;
    this.state = result.length === 0 ? ViewState.EMPTY : ViewState.READY;
  }

  async act(item: WarningItem, action: string): Promise<void> {
    if (!AuthStore.canHandleWarning()) {
      this.actionMessage = '当前角色为查看者，无权处理预警';
      return;
    }
    const operator: string = AuthStore.username();
    try {
      if (action === 'ack') {
        await WarningService.acknowledge(item.id, operator, this.remark);
        this.actionMessage = '已确认，处理记录已写入后端审计';
      } else if (action === 'resolve') {
        await WarningService.resolve(item.id, operator, this.remark);
        this.actionMessage = '已标记解决，处理记录已写入后端审计';
      }
      this.remark = '';
      await this.load();
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.actionMessage = error.hint();
    }
  }

  @Builder
  filterRow() {
    Column({ space: AppSize.GAP_SM }) {
      Row({ space: AppSize.GAP_SM }) {
        this.filterChip('严重', 'critical');
        this.filterChip('重要', 'major');
        this.filterChip('一般', 'minor');
        this.filterChip('提示', 'info');
      }
      .width('100%');
      Row({ space: AppSize.GAP_SM }) {
        this.statusChip('待处理', 'active');
        this.statusChip('已确认', 'acknowledged');
        this.statusChip('已解决', 'resolved');
      }
      .width('100%');
      if (this.actionMessage.length > 0) {
        Text(this.actionMessage)
          .fontSize(AppSize.FONT_SMALL)
          .fontColor(AppColor.PRIMARY)
          .width('100%');
      }
    }
    .width('100%');
  }

  @Builder
  filterChip(label: string, level: string) {
    Button(`${label} ${level === 'critical' ? this.stats.critical : level === 'major' ? this.stats.major : level === 'minor' ? this.stats.minor : this.stats.info}`)
      .fontSize(AppSize.FONT_TINY)
      .height(30)
      .backgroundColor(this.levelFilter === level ? AppColor.PRIMARY : AppColor.SURFACE)
      .fontColor(this.levelFilter === level ? AppColor.SURFACE : AppColor.TEXT_SECONDARY)
      .border({ width: 1, color: AppColor.BORDER })
      .onClick(() => {
        this.levelFilter = this.levelFilter === level ? '' : level;
        this.load();
      });
  }

  @Builder
  statusChip(label: string, status: string) {
    Button(label)
      .fontSize(AppSize.FONT_TINY)
      .height(30)
      .backgroundColor(this.statusFilter === status ? AppColor.PRIMARY : AppColor.SURFACE)
      .fontColor(this.statusFilter === status ? AppColor.SURFACE : AppColor.TEXT_SECONDARY)
      .border({ width: 1, color: AppColor.BORDER })
      .onClick(() => {
        this.statusFilter = this.statusFilter === status ? '' : status;
        this.load();
      });
  }

  @Builder
  warningCard(item: WarningItem) {
    Column({ space: AppSize.GAP_SM }) {
      Row({ space: AppSize.GAP_SM }) {
        StatusBadge({
          shape: BadgeMapper.forWarningLevel(item.level).shape,
          text: BadgeMapper.forWarningLevel(item.level).text,
          textColor: BadgeMapper.forWarningLevel(item.level).color,
          badgeColor: BadgeMapper.forWarningLevel(item.level).background
        });
        Column({ space: 2 }) {
          Text(item.title).fontSize(AppSize.FONT_BODY).fontWeight(FontWeight.Medium).layoutWeight(1);
          Text(`${item.equipmentName} · ${item.raisedAt}`)
            .fontSize(AppSize.FONT_TINY)
            .fontColor(AppColor.TEXT_TERTIARY);
        }
        .layoutWeight(1)
        .alignItems(HorizontalAlign.Start);
      }
      .width('100%');

      Row({ space: 6 }) {
        Text(WarningStatusLabel.label(item.status))
          .fontSize(AppSize.FONT_TINY)
          .fontColor(item.status === 'resolved' ? AppColor.SUCCESS : AppColor.WARNING);
        Text(`等级：${WarningLevelLabel.label(item.level)}`)
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.TEXT_TERTIARY);
      }
      .width('100%');

      if (this.expandedId === item.id) {
        Column({ space: 6 }) {
          Text(item.message.length > 0 ? item.message : '（无详细描述）')
            .fontSize(AppSize.FONT_SMALL)
            .fontColor(AppColor.TEXT_SECONDARY);
          TextInput({ placeholder: '处理备注（可选，≤500 字）', text: this.remark })
            .maxLength(500)
            .height(40)
            .fontSize(AppSize.FONT_SMALL)
            .borderRadius(AppSize.CARD_RADIUS)
            .onChange((value: string) => {
              this.remark = value;
            });
          Text('备注与处理记录将写入后端审计（SEC-HM-10），移动端不缓存。')
            .fontSize(AppSize.FONT_TINY)
            .fontColor(AppColor.TEXT_TERTIARY);
          Row({ space: AppSize.GAP_SM }) {
            Button('确认预警')
              .fontSize(AppSize.FONT_SMALL)
              .height(34)
              .backgroundColor(AppColor.WARNING_BG)
              .fontColor(AppColor.WARNING)
              .enabled(item.status === 'active')
              .onClick(() => {
                this.act(item, 'ack');
              });
            Button('标记解决')
              .fontSize(AppSize.FONT_SMALL)
              .height(34)
              .backgroundColor(AppColor.SUCCESS_BG)
              .fontColor(AppColor.SUCCESS)
              .enabled(item.status !== 'resolved')
              .onClick(() => {
                this.act(item, 'resolve');
              });
          }
          .width('100%');
        }
        .width('100%')
        // 阻止卡片折叠点击穿透到备注输入与按钮区域。
        .onClick(() => {
        });
      }
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .onClick(() => {
      // 备注不跨预警携带：切换/折叠时清空，避免误提交到另一条预警。
      this.remark = '';
      this.expandedId = this.expandedId === item.id ? '' : item.id;
    });
  }

  build() {
    Column({ space: AppSize.GAP_MD }) {
      Row() {
        Text('预警待办').fontSize(AppSize.FONT_H2).fontWeight(FontWeight.Bold).layoutWeight(1);
        Button('刷新')
          .fontSize(AppSize.FONT_SMALL)
          .height(32)
          .backgroundColor(AppColor.PRIMARY_LIGHT)
          .fontColor(AppColor.PRIMARY)
          .onClick(() => {
            this.load();
          });
      }
      .width('100%');

      this.filterRow();

      if (this.state === ViewState.READY) {
        List({ space: AppSize.GAP_MD }) {
          ForEach(this.items, (item: WarningItem) => {
            ListItem() {
              this.warningCard(item);
            }
          }, (item: WarningItem) => item.id);
        }
        .layoutWeight(1)
        .width('100%');

        ComplianceNotice({ compact: true });
      } else if (this.state === ViewState.EMPTY) {
        StateView({ state: ViewState.EMPTY, message: '当前筛选条件下没有预警' });
      } else {
        StateView({ state: this.state, message: this.errorText, onRetry: () => { this.load(); } });
      }
    }
    .width('100%')
    .height('100%')
    .padding(AppSize.PAGE_PADDING)
    .backgroundColor(AppColor.BACKGROUND);
  }
}