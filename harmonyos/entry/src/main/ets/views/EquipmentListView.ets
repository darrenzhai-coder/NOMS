/** Equipment list (HM-EQ-02 entry) with search, filters and scan shortcut. */
import { router } from '@kit.ArkUI';
import { EquipmentService } from '../services/EquipmentService';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { EquipmentQuery, EquipmentSummary } from '../common/types/Equipment';
import { HealthLevelUtil } from '../common/types/Dashboard';
import { CacheStore } from '../storage/CacheStore';
import { StateView } from '../components/StateView';

const CACHE_KEY: string = 'equipment';
const PAGE_SIZE: number = 20;

@Component
export struct EquipmentListView {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State offline: boolean = false;
  @State keyword: string = '';
  @State statusFilter: string = '';
  @State categoryFilter: string = '';
  @State items: EquipmentSummary[] = [];
  @State pageItems: EquipmentSummary[] = [];
  @State page: number = 1;
  @State refreshing: boolean = false;
  @State allItems: EquipmentSummary[] = [];
  @State categories: string[] = [];
  @State cachedAt: number = 0;

  aboutToAppear(): void {
    this.load();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    this.offline = false;
    try {
      const items: EquipmentSummary[] = await EquipmentService.listAll();
      this.allItems = items;
      this.categories = EquipmentService.categories(items);
      this.applyFilter();
      await CacheStore.put(CACHE_KEY, JSON.stringify(items));
      this.state = ViewState.READY;
    } catch (err) {
      const cached = await CacheStore.get(CACHE_KEY);
      if (cached !== null) {
        const items: EquipmentSummary[] = JSON.parse(cached.payload) as EquipmentSummary[];
        this.allItems = items;
        this.categories = EquipmentService.categories(items);
        this.applyFilter();
        this.offline = true;
        this.cachedAt = cached.savedAt;
        this.state = ViewState.READY;
      } else {
        const error: ApiError = err as ApiError;
        this.errorText = error.hint();
        this.state = ViewState.ERROR;
      }
    } finally {
      this.refreshing = false;
    }
  }

  applyFilter(): void {
    const query: EquipmentQuery = {
      keyword: this.keyword,
      status: this.statusFilter,
      category: this.categoryFilter,
      page: 1,
      pageSize: PAGE_SIZE
    };
    const filtered: EquipmentSummary[] = EquipmentService.filter(this.allItems, query);
    this.items = filtered;
    this.page = 1;
    this.pageItems = EquipmentService.page(filtered, this.page, PAGE_SIZE);
    if (filtered.length === 0) {
      this.state = ViewState.EMPTY;
    } else {
      this.state = ViewState.READY;
    }
  }

  private pageCount(): number {
    const count: number = Math.ceil(this.items.length / PAGE_SIZE);
    return count < 1 ? 1 : count;
  }

  private goPage(target: number): void {
    if (target < 1 || target > this.pageCount() || target === this.page) {
      return;
    }
    this.page = target;
    this.pageItems = EquipmentService.page(this.items, this.page, PAGE_SIZE);
  }

  @Builder
  pageBar() {
    Row({ space: AppSize.GAP_SM }) {
      Button('上一页')
        .fontSize(AppSize.FONT_SMALL)
        .height(32)
        .backgroundColor(AppColor.SURFACE)
        .fontColor(AppColor.TEXT_SECONDARY)
        .border({ width: 1, color: AppColor.BORDER })
        .enabled(this.page > 1)
        .opacity(this.page > 1 ? 1 : 0.5)
        .onClick(() => {
          this.goPage(this.page - 1);
        });
      Text(`第 ${this.page} / ${this.pageCount()} 页`)
        .fontSize(AppSize.FONT_SMALL)
        .fontColor(AppColor.TEXT_SECONDARY)
        .layoutWeight(1)
        .textAlign(TextAlign.Center);
      Button('下一页')
        .fontSize(AppSize.FONT_SMALL)
        .height(32)
        .backgroundColor(AppColor.SURFACE)
        .fontColor(AppColor.TEXT_SECONDARY)
        .border({ width: 1, color: AppColor.BORDER })
        .enabled(this.page < this.pageCount())
        .opacity(this.page < this.pageCount() ? 1 : 0.5)
        .onClick(() => {
          this.goPage(this.page + 1);
        });
    }
    .width('100%')
    .alignItems(VerticalAlign.Center);
  }

  statusLabel(): string {
    if (this.statusFilter.length === 0) {
      return '全部状态';
    }
    return this.statusFilter;
  }

  @Builder
  filterBar() {
    Column({ space: AppSize.GAP_SM }) {
      TextInput({ placeholder: '搜索设备名称或编码', text: this.keyword })
        .height(AppSize.TOUCH_MIN)
        .onChange((value: string) => {
          this.keyword = value;
          this.applyFilter();
        });
      Row({ space: AppSize.GAP_SM }) {
        Button(this.statusLabel())
          .fontSize(AppSize.FONT_SMALL)
          .height(32)
          .backgroundColor(AppColor.SURFACE)
          .fontColor(AppColor.TEXT_SECONDARY)
          .border({ width: 1, color: AppColor.BORDER })
          .onClick(() => {
            const options: string[] = ['', '运行中', '维护中', '已退役'];
            const index: number = options.indexOf(this.statusFilter);
            this.statusFilter = options[(index + 1) % options.length];
            this.applyFilter();
          });
        Button(this.categoryFilter.length === 0 ? '全部类别' : this.categoryFilter)
          .fontSize(AppSize.FONT_SMALL)
          .height(32)
          .backgroundColor(AppColor.SURFACE)
          .fontColor(AppColor.TEXT_SECONDARY)
          .border({ width: 1, color: AppColor.BORDER })
          .onClick(() => {
            const options: string[] = [''];
            for (const category of this.categories) {
              options.push(category);
            }
            const index: number = options.indexOf(this.categoryFilter);
            this.categoryFilter = options[(index + 1) % options.length];
            this.applyFilter();
          });
        Button('扫码定位')
          .fontSize(AppSize.FONT_SMALL)
          .height(32)
          .backgroundColor(AppColor.PRIMARY_LIGHT)
          .fontColor(AppColor.PRIMARY)
          .onClick(() => {
            router.pushUrl({ url: 'pages/ScanPage' });
          });
      }
      .width('100%');
      if (this.offline) {
        Text(`离线缓存 · ${CacheStore.ageLabel(this.cachedAt)}`)
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.WARNING)
          .width('100%');
      }
    }
    .width('100%');
  }

  @Builder
  equipmentCard(item: EquipmentSummary) {
    Row({ space: AppSize.GAP_MD }) {
      Column({ space: 4 }) {
        Row({ space: 6 }) {
          Text(item.name).fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
          Text(item.status).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_SECONDARY);
        }
        Text(`${item.code} · ${item.category} · ${item.system}`)
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.TEXT_TERTIARY);
        Text(`预警 ${item.warningCount} 条 · ${item.location}`)
          .fontSize(AppSize.FONT_TINY)
          .fontColor(item.warningCount > 0 ? AppColor.WARNING : AppColor.TEXT_TERTIARY);
      }
      .layoutWeight(1)
      .alignItems(HorizontalAlign.Start);

      Column({ space: 2 }) {
        Text(`${item.healthScore}`)
          .fontSize(22)
          .fontWeight(FontWeight.Bold)
          .fontColor(HealthLevelUtil.color(HealthLevelUtil.fromScore(item.healthScore)));
        Text('健康分').fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
      }
      .alignItems(HorizontalAlign.End);
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .onClick(() => {
      router.pushUrl({ url: 'pages/EquipmentDetailPage', params: { id: item.id } });
    });
  }

  build() {
    Column({ space: AppSize.GAP_MD }) {
      this.filterBar();
      if (this.state === ViewState.READY) {
        Refresh({ refreshing: $$this.refreshing }) {
          List({ space: AppSize.GAP_MD }) {
            ForEach(this.pageItems, (item: EquipmentSummary) => {
              ListItem() {
                this.equipmentCard(item);
              }
            }, (item: EquipmentSummary) => item.id);
          }
          .width('100%')
          .height('100%');
        }
        .layoutWeight(1)
        .width('100%')
        .onRefreshing(() => {
          this.load();
        });
        this.pageBar();
      } else if (this.state === ViewState.EMPTY) {
        StateView({ state: ViewState.EMPTY, message: '没有匹配的设备' });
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